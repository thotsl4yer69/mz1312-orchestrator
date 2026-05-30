"""Debug skill — pull logs from local + remote sources for a service.

Triggers: debug, logs, why is, broken, failing, error.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DebugSkill:
    name: str = "debug"
    description: str = "Collect recent logs and health for a service across nodes."
    triggers: list[str] = field(default_factory=lambda: [
        "debug", "logs", "why is", "broken", "failing", "error", "down",
    ])

    async def run(self, intent: str, *, ctx: Any, tools: dict[str, Any]) -> dict[str, Any]:
        service = self._parse_service(intent, ctx)
        target = self._parse_target(intent, ctx)
        results: list[dict[str, Any]] = []

        log_cmd = f"journalctl -u {service} -n 200 --no-pager 2>/dev/null || tail -n 200 /var/log/{service}.log 2>/dev/null"
        health_cmd = ctx.config.get("nodes", {}).get(target or "", {}).get(
            "health_cmd", "curl -fsS http://127.0.0.1:8000/health"
        )

        if target:
            results.append({"step": "remote.health",
                            "result": await tools["ssh"].run(node=target, command=health_cmd, ctx=ctx)})
            results.append({"step": "remote.logs",
                            "result": await tools["ssh"].run(node=target, command=log_cmd, ctx=ctx)})
            results.append({"step": "remote.status",
                            "result": await tools["ssh"].run(
                                node=target, command=f"systemctl status {service} --no-pager -n 30", ctx=ctx,
                            )})
        else:
            results.append({"step": "local.logs",
                            "result": await tools["bash"].run(command=log_cmd, ctx=ctx)})
            results.append({"step": "local.status",
                            "result": await tools["bash"].run(
                                command=f"systemctl status {service} --no-pager -n 30", ctx=ctx,
                            )})

        diagnosis = self._diagnose(results)
        return {"ok": True, "service": service, "target": target,
                "diagnosis": diagnosis, "results": results}

    @staticmethod
    def _parse_service(intent: str, ctx: Any) -> str:
        services = ctx.config.get("services", []) or ["drifter"]
        for token in intent.lower().split():
            if token in services:
                return token
        return services[0]

    @staticmethod
    def _parse_target(intent: str, ctx: Any) -> str | None:
        nodes = ctx.config.get("nodes", {}) or {}
        for token in intent.lower().split():
            if token in nodes:
                return token
        return None

    @staticmethod
    def _diagnose(results: list[dict[str, Any]]) -> dict[str, Any]:
        signals: list[str] = []
        for r in results:
            text = (r["result"].get("stdout", "") + r["result"].get("stderr", "")).lower()
            if "traceback" in text or "panic" in text:
                signals.append("uncaught_exception")
            if "permission denied" in text:
                signals.append("permissions")
            if "connection refused" in text:
                signals.append("upstream_down")
            if "out of memory" in text or "oom" in text:
                signals.append("oom")
            if "no such file" in text:
                signals.append("missing_path")
            if "timed out" in text or "timeout" in text:
                signals.append("timeout")
        return {"signals": sorted(set(signals)) or ["no_obvious_failure"]}


SKILL = DebugSkill()
