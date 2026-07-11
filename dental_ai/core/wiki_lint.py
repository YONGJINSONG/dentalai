"""
dental_ai/core/wiki_lint.py
=============================
Wiki quality checks: broken links, orphans, frontmatter, etc.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dental_ai.core.rag_config import project_root, wiki_dir
from dental_ai.core.rag_store import list_corpus_pdfs
from dental_ai.core.wiki_schema import (
    WikiPage,
    is_system_wiki_file,
    list_wiki_pages,
    resolve_wikilink,
)


@dataclass
class LintIssue:
    rule: str
    severity: str
    path: str
    message: str
    suggestion: str = ""


def _pdf_source_set() -> set[str]:
    names: set[str] = set()
    for p in list_corpus_pdfs():
        names.add(p.name)
        try:
            names.add(str(p.relative_to(project_root())))
        except ValueError:
            pass
    return names


def lint_wiki() -> list[LintIssue]:
    issues: list[LintIssue] = []
    pages = list_wiki_pages(include_system=True)
    pdf_names = _pdf_source_set()
    index_path = wiki_dir() / "index.md"
    index_text = index_path.read_text(encoding="utf-8") if index_path.exists() else ""

    in_degree: dict[str, int] = {p.rel_path: 0 for p in pages}

    for page in pages:
        if not page.has_frontmatter and not is_system_wiki_file(page.path):
            issues.append(LintIssue(
                rule="missing_frontmatter",
                severity="warning",
                path=page.rel_path,
                message="YAML frontmatter가 없습니다.",
                suggestion="schema.md 형식의 frontmatter를 추가하세요.",
            ))

        for link in page.wikilinks:
            target = resolve_wikilink(link, pages)
            if target:
                in_degree[target.rel_path] = in_degree.get(target.rel_path, 0) + 1
            else:
                issues.append(LintIssue(
                    rule="broken_link",
                    severity="error",
                    path=page.rel_path,
                    message=f"깨진 wikilink: [[{link}]]",
                    suggestion="대상 페이지를 생성하거나 링크를 수정하세요.",
                ))

        for src in page.sources:
            src_name = Path(src).name
            if src_name and src_name not in pdf_names and src not in pdf_names:
                issues.append(LintIssue(
                    rule="stale_source",
                    severity="warning",
                    path=page.rel_path,
                    message=f"원본 PDF를 찾을 수 없음: {src}",
                    suggestion="sources/ 폴더에 PDF를 추가하거나 frontmatter를 수정하세요.",
                ))

        if (
            not is_system_wiki_file(page.path)
            and page.path.stem not in index_text
            and page.title not in index_text
        ):
            issues.append(LintIssue(
                rule="index_drift",
                severity="info",
                path=page.rel_path,
                message="index.md에 목록되지 않은 페이지입니다.",
                suggestion="index.md에 [[링크]]를 추가하거나 ingest를 실행하세요.",
            ))

    for page in pages:
        if is_system_wiki_file(page.path):
            continue
        if in_degree.get(page.rel_path, 0) == 0:
            issues.append(LintIssue(
                rule="orphan",
                severity="warning",
                path=page.rel_path,
                message="다른 페이지에서 링크되지 않은 고립 페이지입니다.",
                suggestion="관련 페이지에 [[wikilink]]를 추가하세요.",
            ))

    return issues


def lint_summary() -> dict[str, Any]:
    issues = lint_wiki()
    by_rule: dict[str, int] = {}
    for i in issues:
        by_rule[i.rule] = by_rule.get(i.rule, 0) + 1
    return {
        "issue_count": len(issues),
        "by_rule": by_rule,
        "issues": [
            {
                "rule": i.rule,
                "severity": i.severity,
                "path": i.path,
                "message": i.message,
                "suggestion": i.suggestion,
            }
            for i in issues
        ],
    }
