"""SSH tool — runs commands on remote nodes.

Prefers `paramiko` when available; falls back to the system `ssh` binary
so the tool still works in a minimal install.
"""
from __future__ import annotations

import asyncio
import shlex
from dataclasses import dataclass
from typing import Any

try:
    import paramiko  # type: ignore
    _HAS_PARAMIKO = True
except ImportError:  # pragma: no cover - optional dep
    _HAS_PARAMIKO = False


@dataclass
class SshTool:
    name: str = "ssh"
    description: str = "Execute a command on a remote node defined in config.nodes."

    async def run(
        self,
        node: str,
        command: str,
        *,
        config_nodes: dict[str, dict[str, Any]] | None = None,
        timeout: float = 60.0,
        ctx: Any = None,
    ) -> dict[str, Any]:
        nodes = config_nodes
        if nodes is None and ctx is not None:
            nodes = ctx.config.get("nodes", {})
        nodes = nodes or {}
        if node not in nodes:
            return {"ok": False, "error": f"unknown node: {node}"}
        spec = nodes[node]
        host = spec["host"]
        user = spec.get("user", "pi")
        port = int(spec.get("port", 22))
        key = spec.get("key")

        if _HAS_PARAMIKO and key:
            return await self._run_paramiko(host, user, port, key, command, timeout, ctx)
        return await self._run_cli(host, user, port, key, command, timeout, ctx)

    async def _run_paramiko(self, host, user, port, key, command, timeout, ctx):
        def _do():
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            client.connect(host, port=port, username=user, key_filename=key, timeout=timeout)
            try:
                _, stdout, stderr = client.exec_command(command, timeout=timeout)
                out = stdout.read().decode("utf-8", errors="replace")
                err = stderr.read().decode("utf-8", errors="replace")
                exit_code = stdout.channel.recv_exit_status()
                return out, err, exit_code
            finally:
                client.close()

        loop = asyncio.get_event_loop()
        try:
            out, err, exit_code = await loop.run_in_executor(None, _do)
        except Exception as exc:
            return {"ok": False, "error": str(exc), "node": host}
        if ctx is not None:
            ctx.record("ssh", {"node": host, "exit": exit_code})
        return {"ok": exit_code == 0, "exit": exit_code, "stdout": out, "stderr": err, "node": host}

    async def _run_cli(self, host, user, port, key, command, timeout, ctx):
        argv = ["ssh", "-o", "StrictHostKeyChecking=accept-new", "-p", str(port)]
        if key:
            argv += ["-i", key]
        argv += [f"{user}@{host}", command]
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return {"ok": False, "error": "timeout", "node": host}
        if ctx is not None:
            ctx.record("ssh", {"node": host, "exit": proc.returncode})
        return {
            "ok": proc.returncode == 0,
            "exit": proc.returncode,
            "stdout": stdout.decode("utf-8", errors="replace"),
            "stderr": stderr.decode("utf-8", errors="replace"),
            "node": host,
            "command": shlex.join(argv[-1:]),
        }


TOOL = SshTool()
