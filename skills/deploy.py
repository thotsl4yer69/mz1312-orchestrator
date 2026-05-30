"""Deploy skill — push code, restart services, verify health.

Triggers on intents containing: deploy, ship, release, push, restart.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DeploySkill:
    name: str = "deploy"
    description: str = "Build → push → remote restart → health check."
    triggers: list[str] = field(default_factory=lambda: [
        "deploy", "ship", "release", "push", "restart", "rollout",
    ])

    async def run(
        self,
        intent: str,
        *,
        ctx: Any,
        tools: dict[str, Any],
    ) -> dict[str, Any]:
        target = self._parse_target(intent, ctx)
        if target is None:
            return {"ok": False, "error": "no target node parsed from intent", "intent": intent}

        node_cfg = ctx.config.get("nodes", {}).get(target)
        if node_cfg is None:
            return {"ok": False, "error": f"unknown node: {target}"}

        repo = ctx.config.get("repos", {}).get(node_cfg.get("repo", "drifter"), {})
        results: list[dict[str, Any]] = []

        if local_path := repo.get("local"):
            results.append({"step": "git.commit_push",
                            "result": await tools["git"].commit_push(
                                repo=local_path,
                                message=f"chore: deploy → {target}",
                                branch=repo.get("branch", "main"),
                                ctx=ctx,
                            )})

        results.append({"step": "ssh.pull",
                        "result": await tools["ssh"].run(
                            node=target,
                            command=f"cd {repo.get('remote', '~/drifter')} && git pull --ff-only",
                            ctx=ctx,
                        )})

        results.append({"step": "ssh.restart",
                        "result": await tools["ssh"].run(
                            node=target,
                            command=node_cfg.get("restart_cmd", "sudo systemctl restart drifter"),
                            ctx=ctx,
                        )})

        results.append({"step": "ssh.health",
                        "result": await tools["ssh"].run(
                            node=target,
                            command=node_cfg.get("health_cmd", "curl -fsS http://127.0.0.1:8000/health"),
                            ctx=ctx,
                        )})

        all_ok = all(r["result"].get("ok", False) for r in results)
        if all_ok and ctx.config.get("notify_on_deploy"):
            await tools["mqtt"].run(
                action="publish",
                host=node_cfg["host"],
                topic="drifter/say",
                payload={"text": f"deploy to {target} complete"},
                ctx=ctx,
            )

        return {"ok": all_ok, "target": target, "results": results}

    @staticmethod
    def _parse_target(intent: str, ctx: Any) -> str | None:
        words = intent.lower().split()
        nodes = ctx.config.get("nodes", {}) or {}
        for w in words:
            if w in nodes:
                return w
        for w in words:
            if w.replace("-", "_") in nodes:
                return w.replace("-", "_")
        if "to" in words:
            idx = words.index("to")
            if idx + 1 < len(words):
                cand = words[idx + 1].strip(".,!?")
                if cand in nodes:
                    return cand
        return ctx.config.get("default_node")


SKILL = DeploySkill()
