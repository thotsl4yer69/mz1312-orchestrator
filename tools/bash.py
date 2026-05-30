"""Bash tool — runs local shell commands with timeout + capture."""
from __future__ import annotations

import asyncio
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class BashTool:
    name: str = "bash"
    description: str = "Run a local shell command and return stdout/stderr/exit."

    async def run(
        self,
        command: str,
        *,
        cwd: str | Path | None = None,
        env: dict[str, str] | None = None,
        timeout: float = 120.0,
        shell: bool = True,
        ctx: Any = None,
    ) -> dict[str, Any]:
        if shell:
            proc = await asyncio.create_subprocess_shell(
                command,
                cwd=str(cwd) if cwd else None,
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        else:
            argv = shlex.split(command)
            proc = await asyncio.create_subprocess_exec(
                *argv,
                cwd=str(cwd) if cwd else None,
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return {"ok": False, "error": "timeout", "command": command, "timeout": timeout}

        result = {
            "ok": proc.returncode == 0,
            "exit": proc.returncode,
            "stdout": stdout.decode("utf-8", errors="replace"),
            "stderr": stderr.decode("utf-8", errors="replace"),
            "command": command,
        }
        if ctx is not None:
            ctx.record("bash", {"cmd": command, "exit": proc.returncode})
        return result


TOOL = BashTool()
