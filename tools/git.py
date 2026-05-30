"""Git tool — wraps common git operations for repos in the ecosystem."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class GitTool:
    name: str = "git"
    description: str = "Run git commands against a local repo path."

    async def _run(self, args: list[str], cwd: Path) -> dict[str, Any]:
        proc = await asyncio.create_subprocess_exec(
            "git", *args,
            cwd=str(cwd),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        return {
            "ok": proc.returncode == 0,
            "exit": proc.returncode,
            "stdout": stdout.decode("utf-8", errors="replace").strip(),
            "stderr": stderr.decode("utf-8", errors="replace").strip(),
            "args": args,
        }

    async def status(self, repo: str | Path, *, ctx: Any = None) -> dict[str, Any]:
        out = await self._run(["status", "--porcelain", "-b"], Path(repo))
        if ctx is not None:
            ctx.record("git.status", {"repo": str(repo)})
        return out

    async def pull(self, repo: str | Path, *, branch: str | None = None, ctx: Any = None) -> dict[str, Any]:
        args = ["pull", "--ff-only"]
        if branch:
            args += ["origin", branch]
        out = await self._run(args, Path(repo))
        if ctx is not None:
            ctx.record("git.pull", {"repo": str(repo), "exit": out["exit"]})
        return out

    async def commit_push(
        self,
        repo: str | Path,
        message: str,
        *,
        files: list[str] | None = None,
        branch: str | None = None,
        ctx: Any = None,
    ) -> dict[str, Any]:
        repo_path = Path(repo)
        results = []
        if files:
            results.append(await self._run(["add", "--", *files], repo_path))
        else:
            results.append(await self._run(["add", "-A"], repo_path))
        results.append(await self._run(["commit", "-m", message], repo_path))
        push_args = ["push"]
        if branch:
            push_args += ["origin", branch]
        results.append(await self._run(push_args, repo_path))
        ok = all(r["ok"] for r in results)
        if ctx is not None:
            ctx.record("git.commit_push", {"repo": str(repo), "ok": ok})
        return {"ok": ok, "steps": results}

    async def checkout(self, repo: str | Path, branch: str, *, create: bool = False, ctx: Any = None) -> dict[str, Any]:
        args = ["checkout"]
        if create:
            args.append("-b")
        args.append(branch)
        out = await self._run(args, Path(repo))
        if ctx is not None:
            ctx.record("git.checkout", {"repo": str(repo), "branch": branch})
        return out

    async def run(self, action: str, **kw: Any) -> dict[str, Any]:
        if action == "status":
            return await self.status(**kw)
        if action == "pull":
            return await self.pull(**kw)
        if action == "commit_push":
            return await self.commit_push(**kw)
        if action == "checkout":
            return await self.checkout(**kw)
        return {"ok": False, "error": f"unknown git action: {action}"}


TOOL = GitTool()
