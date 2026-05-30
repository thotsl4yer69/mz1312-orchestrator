"""Review skill — run lint, tests, and security checks on a repo."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ReviewSkill:
    name: str = "review"
    description: str = "Run repo lint, tests, audit, summarize verdict."
    triggers: list[str] = field(default_factory=lambda: [
        "review", "audit", "lint", "check", "test", "verify",
    ])

    async def run(self, intent: str, *, ctx: Any, tools: dict[str, Any]) -> dict[str, Any]:
        repo_path = self._parse_repo(intent, ctx)
        if repo_path is None:
            return {"ok": False, "error": "no repo parsed from intent", "intent": intent}

        commands = self._commands_for(repo_path)
        results: list[dict[str, Any]] = []
        for label, cmd in commands:
            r = await tools["bash"].run(command=cmd, cwd=repo_path, timeout=600, ctx=ctx)
            results.append({"step": label, "command": cmd, "result": {
                "ok": r["ok"], "exit": r.get("exit"),
                "stderr_tail": r.get("stderr", "")[-500:],
                "stdout_tail": r.get("stdout", "")[-500:],
            }})

        verdict = "pass" if all(r["result"]["ok"] for r in results) else "fail"
        return {"ok": verdict == "pass", "repo": str(repo_path), "verdict": verdict, "steps": results}

    @staticmethod
    def _parse_repo(intent: str, ctx: Any) -> Path | None:
        repos = ctx.config.get("repos", {}) or {}
        for token in intent.lower().split():
            if token in repos and (local := repos[token].get("local")):
                return Path(local)
        # Fallback: pwd if it looks like a repo
        cwd = ctx.cwd
        if (cwd / ".git").exists():
            return cwd
        return None

    @staticmethod
    def _commands_for(repo: Path) -> list[tuple[str, str]]:
        if (repo / "Cargo.toml").exists():
            return [
                ("cargo fmt --check", "cargo fmt --all -- --check"),
                ("clippy", "cargo clippy --workspace --all-targets -- -D warnings"),
                ("test", "cargo test --workspace"),
            ]
        if (repo / "pyproject.toml").exists():
            return [
                ("ruff", "ruff check ."),
                ("pytest", "pytest -q"),
                ("mypy", "mypy . || true"),
            ]
        if (repo / "package.json").exists():
            return [
                ("lint", "npm run lint --if-present"),
                ("test", "npm test --if-present"),
                ("audit", "npm audit --omit=dev || true"),
            ]
        return [("git status", "git status")]


SKILL = ReviewSkill()
