"""Workflow tool — runs a declarative list of steps against the tool registry.

Workflow shape (loaded from config.yaml):

    steps:
      - tool: bash
        args:
          command: cargo build --workspace
          cwd: /home/me/openfang
      - tool: ssh
        args:
          node: garage-pi
          command: systemctl restart drifter
      - tool: mqtt
        args:
          action: publish
          host: garage-pi.local
          topic: drifter/say
          payload:
            text: "deploy complete"

Each step's result is captured. The workflow short-circuits on the first
failing step unless `continue_on_error: true` is set.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any


@dataclass
class WorkflowTool:
    name: str = "workflow"
    description: str = "Execute a sequence of tool steps from a declarative spec."

    async def run(
        self,
        spec: dict[str, Any] | list[dict[str, Any]],
        *,
        ctx: Any = None,
        tools: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        tools = tools or {}
        steps = spec.get("steps", []) if isinstance(spec, dict) else spec
        results: list[dict[str, Any]] = []
        parallel = bool(isinstance(spec, dict) and spec.get("parallel"))

        async def _exec(step: dict[str, Any]) -> dict[str, Any]:
            tool_name = step["tool"]
            args = dict(step.get("args", {}))
            args.setdefault("ctx", ctx)
            tool = tools.get(tool_name)
            if tool is None:
                return {"ok": False, "error": f"unknown tool: {tool_name}", "step": step}
            try:
                action = args.pop("action", None)
                if action and hasattr(tool, action):
                    result = await getattr(tool, action)(**args)
                else:
                    result = await tool.run(**args)
            except Exception as exc:
                result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            return {"step": step, "result": result}

        if parallel:
            results = list(await asyncio.gather(*(_exec(s) for s in steps)))
        else:
            for step in steps:
                out = await _exec(step)
                results.append(out)
                ok = out["result"].get("ok", False)
                if not ok and not step.get("continue_on_error"):
                    return {"ok": False, "results": results, "failed_at": len(results) - 1}

        all_ok = all(r["result"].get("ok", False) for r in results)
        return {"ok": all_ok, "results": results, "count": len(results)}


TOOL = WorkflowTool()
