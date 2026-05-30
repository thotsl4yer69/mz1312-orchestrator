"""MZ1312 Orchestrator — top-level agent for the MZ1312 ecosystem.

Coordinates tools and skills across the Drifter, Oracle, Unorthodoxed,
and Sentient Core projects. Talks to remote nodes over SSH and MQTT,
manages git operations, runs workflows, and dispatches skills.

Entry point:

    python orchestrator.py run "deploy drifter to garage-pi"
    python orchestrator.py shell           # interactive REPL
    python orchestrator.py task <name>     # run a named workflow
"""
from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import logging
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger("mz1312")


@dataclass
class Context:
    """Per-invocation orchestrator context. Passed to every tool and skill."""
    config: dict[str, Any]
    cwd: Path
    started_at: float = field(default_factory=time.time)
    state: dict[str, Any] = field(default_factory=dict)
    audit: list[dict[str, Any]] = field(default_factory=list)

    def record(self, kind: str, payload: dict[str, Any]) -> None:
        self.audit.append({"t": time.time(), "kind": kind, **payload})

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.config
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node


class Orchestrator:
    """Loads config + tool/skill registries and dispatches work."""

    def __init__(self, config_path: Path) -> None:
        self.config_path = config_path
        self.config = self._load_config(config_path)
        self.tools: dict[str, Any] = {}
        self.skills: dict[str, Any] = {}
        self._load_registry()

    @staticmethod
    def _load_config(path: Path) -> dict[str, Any]:
        if not path.exists():
            LOG.warning("config %s not found — using defaults", path)
            return {"nodes": {}, "skills": {}, "tools": {}}
        with path.open("r", encoding="utf-8") as fp:
            return yaml.safe_load(fp) or {}

    def _load_registry(self) -> None:
        for name in ("bash", "ssh", "mqtt", "git", "workflow"):
            mod = importlib.import_module(f"tools.{name}")
            self.tools[name] = getattr(mod, "TOOL")
        for name in ("deploy", "review", "research", "debug"):
            mod = importlib.import_module(f"skills.{name}")
            self.skills[name] = getattr(mod, "SKILL")
        LOG.info("loaded %d tools, %d skills", len(self.tools), len(self.skills))

    async def dispatch(self, intent: str, ctx: Context | None = None) -> dict[str, Any]:
        """Parse a free-form intent and route to a skill."""
        ctx = ctx or self.new_context()
        skill_name = self._route(intent)
        skill = self.skills.get(skill_name)
        if skill is None:
            return {"ok": False, "error": f"no skill matched intent: {intent!r}"}
        LOG.info("dispatch intent=%r → skill=%s", intent, skill_name)
        ctx.record("dispatch", {"intent": intent, "skill": skill_name})
        result = await skill.run(intent=intent, ctx=ctx, tools=self.tools)
        ctx.record("result", {"skill": skill_name, "ok": result.get("ok", False)})
        return result

    def _route(self, intent: str) -> str:
        words = intent.lower()
        for name, skill in self.skills.items():
            triggers: list[str] = getattr(skill, "triggers", [])
            if any(t in words for t in triggers):
                return name
        return self.config.get("default_skill", "research")

    def new_context(self) -> Context:
        return Context(config=self.config, cwd=Path.cwd())

    async def shell(self) -> None:
        print("MZ1312 Orchestrator · type 'quit' to exit, 'help' for skills")
        loop = asyncio.get_event_loop()
        while True:
            try:
                line = await loop.run_in_executor(None, sys.stdin.readline)
            except (KeyboardInterrupt, EOFError):
                break
            line = (line or "").strip()
            if not line:
                continue
            if line in ("quit", "exit"):
                break
            if line == "help":
                print(f"skills: {', '.join(self.skills)}")
                print(f"tools:  {', '.join(self.tools)}")
                continue
            try:
                out = await self.dispatch(line)
                print(json.dumps(out, indent=2, default=str))
            except Exception as exc:  # pragma: no cover - shell-only
                print(f"error: {exc}")

    async def task(self, name: str) -> dict[str, Any]:
        workflows = self.config.get("workflows", {})
        if name not in workflows:
            return {"ok": False, "error": f"unknown workflow: {name}"}
        ctx = self.new_context()
        return await self.tools["workflow"].run(workflows[name], ctx=ctx, tools=self.tools)


def main() -> int:
    parser = argparse.ArgumentParser(prog="mz1312", description="MZ1312 Orchestrator")
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument("--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="dispatch a free-form intent")
    run_p.add_argument("intent", nargs="+")

    sub.add_parser("shell", help="interactive REPL")

    task_p = sub.add_parser("task", help="run a named workflow from config")
    task_p.add_argument("name")

    sub.add_parser("status", help="show orchestrator status")

    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-5s %(name)s · %(message)s",
        datefmt="%H:%M:%S",
    )

    orch = Orchestrator(args.config)

    if args.command == "run":
        result = asyncio.run(orch.dispatch(" ".join(args.intent)))
        print(json.dumps(result, indent=2, default=str))
    elif args.command == "shell":
        asyncio.run(orch.shell())
    elif args.command == "task":
        result = asyncio.run(orch.task(args.name))
        print(json.dumps(result, indent=2, default=str))
    elif args.command == "status":
        print(json.dumps({
            "config": str(orch.config_path),
            "tools": list(orch.tools),
            "skills": list(orch.skills),
            "nodes": list(orch.config.get("nodes", {})),
            "workflows": list(orch.config.get("workflows", {})),
        }, indent=2))

    return 0


if __name__ == "__main__":
    sys.exit(main())
