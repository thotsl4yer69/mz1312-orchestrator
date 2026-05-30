"""Research skill — gather context from local docs and git history.

Operates entirely on local filesystem so it works offline. The intent
becomes a keyword filter against README/AGENTS/CLAUDE files and recent
commits across configured repos.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


_DOC_FILES = ("README.md", "AGENTS.md", "CLAUDE.md", "ARCHITECTURE.md", "ROADMAP.md")
_TOKEN = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{2,}")


@dataclass
class ResearchSkill:
    name: str = "research"
    description: str = "Scan local repos for context relevant to an intent."
    triggers: list[str] = field(default_factory=lambda: [
        "research", "find", "search", "lookup", "how does", "where is", "what",
    ])

    async def run(self, intent: str, *, ctx: Any, tools: dict[str, Any]) -> dict[str, Any]:
        keywords = self._extract_keywords(intent)
        if not keywords:
            return {"ok": False, "error": "no keywords extracted", "intent": intent}

        repos = ctx.config.get("repos", {}) or {}
        hits: list[dict[str, Any]] = []
        for repo_name, repo_cfg in repos.items():
            local = repo_cfg.get("local")
            if not local:
                continue
            path = Path(local)
            if not path.exists():
                continue
            hits.extend(self._scan_docs(repo_name, path, keywords))
            git_hits = await self._scan_git_log(repo_name, path, keywords, tools, ctx)
            hits.extend(git_hits)

        hits.sort(key=lambda h: h["score"], reverse=True)
        return {"ok": True, "keywords": keywords, "hits": hits[:30]}

    @staticmethod
    def _extract_keywords(intent: str) -> list[str]:
        stop = {"the", "and", "for", "into", "from", "with", "where", "what", "how",
                "does", "this", "that", "research", "find", "search", "lookup"}
        toks = [t.lower() for t in _TOKEN.findall(intent)]
        return [t for t in toks if t not in stop and len(t) >= 3][:6]

    @staticmethod
    def _scan_docs(repo: str, root: Path, keywords: list[str]) -> list[dict[str, Any]]:
        hits: list[dict[str, Any]] = []
        for doc_name in _DOC_FILES:
            doc = root / doc_name
            if not doc.exists():
                continue
            try:
                lines = doc.read_text("utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for i, line in enumerate(lines):
                lower = line.lower()
                score = sum(1 for kw in keywords if kw in lower)
                if score:
                    hits.append({
                        "repo": repo, "file": doc.name,
                        "line": i + 1, "text": line.strip()[:200],
                        "score": score,
                    })
        return hits

    @staticmethod
    async def _scan_git_log(
        repo: str, root: Path, keywords: list[str],
        tools: dict[str, Any], ctx: Any,
    ) -> list[dict[str, Any]]:
        joined = "\\|".join(re.escape(k) for k in keywords)
        cmd = f'git log -i --grep="{joined}" --pretty=format:"%h|%ad|%s" --date=short -n 20'
        result = await tools["bash"].run(command=cmd, cwd=root, timeout=30, ctx=ctx)
        if not result.get("ok"):
            return []
        hits: list[dict[str, Any]] = []
        for line in result["stdout"].splitlines():
            parts = line.split("|", 2)
            if len(parts) != 3:
                continue
            sha, date, subject = parts
            score = sum(1 for kw in keywords if kw in subject.lower())
            hits.append({
                "repo": repo, "file": "git-log",
                "line": 0, "text": f"[{date} {sha}] {subject}",
                "score": max(score, 1),
            })
        return hits


SKILL = ResearchSkill()
