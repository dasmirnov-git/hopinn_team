#!/usr/bin/env python3
"""Read-only structural lint for one local LLM Wiki root.

Exit codes: 0 = clean, 1 = findings, 2 = invalid input or unreadable root.
The script performs only checks that can be established from local files.  An
agent must still review semantic contradictions, staleness, and purpose drift.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple, Union


REQUIRED_FILES = ("purpose.md", "SCHEMA.md", "index.md", "log.md")
REQUIRED_DIRS = ("raw", "entities", "concepts", "comparisons", "queries")
PAGE_DIRS = ("entities", "concepts", "comparisons", "queries")
REQUIRED_FRONTMATTER = ("title", "created", "updated", "type", "tags", "sources")
RAW_REQUIRED_FRONTMATTER = ("source_path", "source_url", "ingested", "sha256")
EXPECTED_TYPES = {
    "entities": "entity",
    "concepts": "concept",
    "comparisons": "comparison",
    "queries": "query",
}
PURPOSE_HEADINGS = ("goal", "key questions", "scope", "working thesis", "success criteria")
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")


class LintFatal(Exception):
    """Fatal CLI or filesystem error."""


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    path: str
    message: str


def add(
    findings: List[Finding], severity: str, code: str, path: Union[Path, str], message: str
) -> None:
    findings.append(Finding(severity, code, str(path), message))


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise LintFatal(f"not valid UTF-8: {path}: {exc}") from exc
    except OSError as exc:
        raise LintFatal(f"cannot read {path}: {exc}") from exc


def valid_iso_date(value: Any) -> bool:
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError as exc:
        raise LintFatal(f"cannot hash {path}: {exc}") from exc
    return digest.hexdigest()


def safe_files(root: Path, base: Path, findings: List[Finding]) -> List[Path]:
    """List regular files without following internal symlinks."""
    result: List[Path] = []
    if base.is_symlink():
        add(findings, "error", "internal-symlink", base.relative_to(root), "wiki directories must not be symlinks")
        return result
    if not base.is_dir():
        return result
    for current_raw, dirnames, filenames in os.walk(str(base), followlinks=False):
        current = Path(current_raw)
        kept_dirs: List[str] = []
        for dirname in dirnames:
            if dirname.startswith("."):
                continue
            candidate = current / dirname
            if candidate.is_symlink():
                add(
                    findings,
                    "error",
                    "internal-symlink",
                    candidate.relative_to(root),
                    "internal directory symlinks are forbidden to preserve wiki isolation",
                )
            else:
                kept_dirs.append(dirname)
        dirnames[:] = kept_dirs
        for filename in filenames:
            if filename.startswith("."):
                continue
            candidate = current / filename
            if candidate.is_symlink():
                add(
                    findings,
                    "error",
                    "internal-symlink",
                    candidate.relative_to(root),
                    "internal file symlinks are forbidden to preserve wiki isolation",
                )
                continue
            if candidate.is_file():
                result.append(candidate)
    return sorted(result)


def is_kebab_stem(value: str) -> bool:
    parts = value.split("-")
    return bool(parts) and value == value.casefold() and all(part and part.isalnum() for part in parts)


def safe_source_path(root: Path, value: str) -> Optional[Path]:
    relative = Path(value)
    if relative.is_absolute() or not relative.parts or relative.parts[0] != "raw" or ".." in relative.parts:
        return None
    raw_root = root / "raw"
    candidate = root / relative
    try:
        raw_real = raw_root.resolve(strict=False)
        candidate_real = candidate.resolve(strict=False)
        if os.path.commonpath([str(candidate_real), str(raw_real)]) != str(raw_real):
            return None
    except (OSError, ValueError):
        return None
    return candidate


def _unquote(value: str) -> str:
    value = value.strip()
    if value.startswith('"') or value.endswith('"'):
        if len(value) < 2 or not (value.startswith('"') and value.endswith('"')):
            raise ValueError("unterminated double-quoted string")
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid double-quoted string: {exc.msg}") from exc
        if not isinstance(decoded, str):
            raise ValueError("quoted value must decode to a string")
        return decoded
    if value.startswith("'") or value.endswith("'"):
        if len(value) < 2 or not (value.startswith("'") and value.endswith("'")):
            raise ValueError("unterminated single-quoted string")
        return value[1:-1].replace("''", "'")
    return value


def _split_flow_list(body: str) -> List[str]:
    values: List[str] = []
    current: List[str] = []
    quote: Optional[str] = None
    escaped = False
    for char in body:
        if escaped:
            current.append(char)
            escaped = False
            continue
        if quote == '"' and char == "\\":
            current.append(char)
            escaped = True
            continue
        if quote:
            current.append(char)
            if char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
            current.append(char)
            continue
        if char == ",":
            item = "".join(current).strip()
            if item:
                values.append(_unquote(item))
            current = []
            continue
        current.append(char)
    item = "".join(current).strip()
    if item:
        values.append(_unquote(item))
    if quote is not None or escaped:
        raise ValueError("unterminated quoted string in flow list")
    return values


def parse_frontmatter(text: str) -> Tuple[Optional[Dict[str, Any]], str, Optional[str]]:
    """Return mapping, body, error. Support the subset used by the wiki spec."""
    normalized = text.replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        return None, normalized, "missing opening frontmatter delimiter"
    end = normalized.find("\n---\n", 4)
    if end < 0:
        return None, normalized, "missing closing frontmatter delimiter"
    header = normalized[4:end]
    body = normalized[end + 5 :]
    data: Dict[str, Any] = {}
    active_list: Optional[str] = None
    for line_no, raw in enumerate(header.splitlines(), 2):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw.startswith("  - ") and active_list:
            try:
                data[active_list].append(_unquote(raw[4:].strip()))
            except ValueError as exc:
                return None, body, f"invalid frontmatter value at line {line_no}: {exc}"
            continue
        active_list = None
        if raw.startswith(" ") or ":" not in raw:
            return None, body, f"unsupported frontmatter syntax at line {line_no}"
        key, raw_value = raw.split(":", 1)
        key = key.strip()
        value = raw_value.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", key):
            return None, body, f"invalid frontmatter key {key!r} at line {line_no}"
        if key in data:
            return None, body, f"duplicate frontmatter key {key!r}"
        try:
            if value.startswith("[") and value.endswith("]"):
                data[key] = _split_flow_list(value[1:-1].strip())
            elif value == "":
                data[key] = []
                active_list = key
            elif value.casefold() in ("true", "false"):
                data[key] = value.casefold() == "true"
            else:
                data[key] = _unquote(value)
        except ValueError as exc:
            return None, body, f"invalid frontmatter value at line {line_no}: {exc}"
    return data, body, None


def _section_content(markdown: str, target: str) -> Optional[str]:
    lines = markdown.replace("\r\n", "\n").splitlines()
    start = None
    level = None
    for index, line in enumerate(lines):
        match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if match and match.group(2).strip().casefold() == target.casefold():
            start = index + 1
            level = len(match.group(1))
            break
    if start is None or level is None:
        return None
    end = len(lines)
    for index in range(start, len(lines)):
        match = re.match(r"^(#{1,6})\s+", lines[index])
        if match and len(match.group(1)) <= level:
            end = index
            break
    return "\n".join(lines[start:end]).strip()


def _meaningful(text: str) -> bool:
    stripped = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    stripped = re.sub(r"^#{1,6}\s+.*$", "", stripped, flags=re.M)
    stripped = re.sub(r"\[[^\]]*(replace|primary|secondary|included|explicit|observable|person)[^\]]*\]", "", stripped, flags=re.I)
    stripped = re.sub(r"^[-*]\s*$", "", stripped, flags=re.M)
    stripped = stripped.replace("TBD", "").strip()
    return bool(stripped)


def lint_purpose(root: Path, findings: List[Finding]) -> None:
    path = root / "purpose.md"
    if not path.is_file() or path.is_symlink():
        return
    text = read_text(path)
    for heading in PURPOSE_HEADINGS:
        content = _section_content(text, heading)
        if content is None:
            add(findings, "error", "purpose-heading-missing", path, f"missing required section: {heading}")
        elif not _meaningful(content):
            add(findings, "error", "purpose-section-empty", path, f"section has no completed content: {heading}")
    scope = _section_content(text, "scope") or ""
    for heading in ("in scope", "out of scope"):
        content = _section_content(scope, heading)
        if content is None:
            add(findings, "error", "purpose-scope-boundary-missing", path, f"missing subsection: {heading}")
        elif not _meaningful(content):
            add(findings, "error", "purpose-scope-boundary-empty", path, f"subsection has no completed content: {heading}")


def extract_taxonomy(schema: str) -> Set[str]:
    section = _section_content(schema, "tag taxonomy")
    if section is None:
        return set()
    tags: Set[str] = set()
    for raw in section.splitlines():
        match = re.match(r"^\s*[-*]\s+(.+?)\s*$", raw)
        if not match:
            continue
        value = match.group(1).strip()
        if value.startswith("[") or "replace" in value.casefold():
            continue
        value = value.split("—", 1)[0].split(":", 1)[0].strip().strip("`")
        for candidate in re.split(r"\s*,\s*", value):
            if re.fullmatch(r"[\w-]+", candidate, re.UNICODE):
                tags.add(candidate.casefold())
    return tags


def normalize_target(value: str) -> str:
    target = value.split("|", 1)[0].split("#", 1)[0].strip().replace("\\", "/")
    if target.endswith(".md"):
        target = target[:-3]
    while target.startswith("./"):
        target = target[2:]
    return target.casefold()


def unsafe_wikilink_target(value: str) -> bool:
    target = value.split("|", 1)[0].split("#", 1)[0].strip().replace("\\", "/")
    if not target:
        return False
    parts = target.split("/")
    return target.startswith("/") or ".." in parts or "://" in target


def page_aliases(root: Path, path: Path, title: Optional[str]) -> Set[str]:
    rel = path.relative_to(root).as_posix()[:-3]
    aliases = {rel.casefold(), path.stem.casefold()}
    if title:
        aliases.add(title.strip().casefold())
    return aliases


def lint_pages(root: Path, findings: List[Finding], taxonomy: Set[str]) -> Tuple[List[Path], Dict[Path, Set[str]], Dict[str, Set[Path]]]:
    pages: List[Path] = []
    outbound: Dict[Path, Set[str]] = {}
    alias_map: Dict[str, Set[Path]] = {}

    for directory in PAGE_DIRS:
        base = root / directory
        if not base.is_dir() or base.is_symlink():
            continue
        for path in (item for item in safe_files(root, base, findings) if item.suffix.casefold() == ".md"):
            pages.append(path)
            text = read_text(path)
            frontmatter, body, error = parse_frontmatter(text)
            rel = path.relative_to(root)
            if not is_kebab_stem(path.stem):
                add(findings, "warning", "filename-not-kebab-case", rel, "page filename must be lowercase kebab-case")
            if error or frontmatter is None:
                add(findings, "error", "frontmatter-invalid", rel, error or "invalid frontmatter")
                frontmatter = {}
                body = text
            missing = [field for field in REQUIRED_FRONTMATTER if field not in frontmatter]
            if missing:
                add(findings, "error", "frontmatter-fields-missing", rel, f"missing: {', '.join(missing)}")
            title_value = frontmatter.get("title")
            if title_value is not None and (not isinstance(title_value, str) or not title_value.strip()):
                add(findings, "error", "title-invalid", rel, "title must be a non-empty string")
            expected_type = EXPECTED_TYPES[directory]
            if frontmatter.get("type") not in (None, expected_type):
                add(
                    findings,
                    "error",
                    "page-type-mismatch",
                    rel,
                    f"directory {directory}/ requires type {expected_type!r}",
                )
            for field in ("created", "updated"):
                value = frontmatter.get(field)
                if value is not None and not valid_iso_date(value):
                    add(findings, "error", "date-invalid", rel, f"{field} must be a real date using YYYY-MM-DD")
            if valid_iso_date(frontmatter.get("created")) and valid_iso_date(frontmatter.get("updated")):
                if frontmatter["updated"] < frontmatter["created"]:
                    add(findings, "error", "date-order-invalid", rel, "updated must not precede created")
            for field in ("tags", "sources"):
                value = frontmatter.get(field)
                if value is not None and not isinstance(value, list):
                    add(findings, "error", "frontmatter-list-invalid", rel, f"{field} must be a list")
                elif isinstance(value, list) and any(not isinstance(item, str) or not item.strip() for item in value):
                    add(findings, "error", "frontmatter-list-invalid", rel, f"{field} must contain non-empty strings")
            tags = frontmatter.get("tags", [])
            if isinstance(tags, list) and taxonomy:
                unknown = sorted(str(tag) for tag in tags if str(tag).casefold() not in taxonomy)
                if unknown:
                    add(findings, "warning", "tag-not-in-taxonomy", rel, f"unapproved tags: {', '.join(unknown)}")
            sources = frontmatter.get("sources", [])
            if isinstance(sources, list):
                for source in sources:
                    if not isinstance(source, str) or not source.strip():
                        continue
                    source_text = str(source)
                    source_path = safe_source_path(root, source_text)
                    if source_path is None:
                        add(
                            findings,
                            "error",
                            "source-outside-raw",
                            rel,
                            f"source must be a relative path inside raw/: {source_text}",
                        )
                        continue
                    if source_path.is_symlink():
                        add(findings, "error", "source-symlink", rel, f"source must not be a symlink: {source_text}")
                    elif not source_path.is_file():
                        add(findings, "warning", "source-missing", rel, f"source path does not exist: {source_text}")
            confidence = frontmatter.get("confidence")
            if confidence is not None and confidence not in ("high", "medium", "low"):
                add(findings, "warning", "confidence-invalid", rel, "confidence must be high, medium, or low")
            contested = frontmatter.get("contested")
            if contested is not None and not isinstance(contested, bool):
                add(findings, "warning", "contested-invalid", rel, "contested must be true or false")
            if frontmatter.get("confidence") == "low":
                add(findings, "warning", "confidence-low", rel, "page confidence is low")
            if frontmatter.get("contested") is True:
                add(findings, "warning", "page-contested", rel, "page is explicitly contested")
            if len(text.splitlines()) > 200:
                add(findings, "warning", "page-large", rel, f"page has {len(text.splitlines())} lines")
            links: Set[str] = set()
            for match in WIKILINK_RE.finditer(body):
                raw_target = match.group(1)
                if unsafe_wikilink_target(raw_target):
                    add(
                        findings,
                        "error",
                        "wikilink-outside-root",
                        rel,
                        f"wikilink must stay inside this wiki: [[{raw_target}]]",
                    )
                    continue
                normalized = normalize_target(raw_target)
                if normalized:
                    links.add(normalized)
            outbound[path] = links
            title = frontmatter.get("title") if isinstance(frontmatter.get("title"), str) else None
            for alias in page_aliases(root, path, title):
                alias_map.setdefault(alias, set()).add(path)

    slug_map: Dict[str, List[Path]] = {}
    for page in pages:
        slug_map.setdefault(page.stem.casefold(), []).append(page)
    for slug, matches in sorted(slug_map.items()):
        if len(matches) > 1:
            joined = ", ".join(str(path.relative_to(root)) for path in matches)
            add(findings, "error", "duplicate-slug", root, f"duplicate slug {slug!r}: {joined}")

    for page, links in outbound.items():
        rel = page.relative_to(root)
        for target in sorted(links):
            if target not in alias_map:
                add(findings, "error", "wikilink-broken", rel, f"unresolved wikilink: [[{target}]]")
            elif len(alias_map[target]) > 1:
                add(findings, "warning", "wikilink-ambiguous", rel, f"ambiguous wikilink: [[{target}]]")
    return pages, outbound, alias_map


def lint_orphans(
    root: Path,
    pages: Sequence[Path],
    outbound: Dict[Path, Set[str]],
    alias_map: Dict[str, Set[Path]],
    findings: List[Finding],
) -> None:
    inbound: Dict[Path, int] = {page: 0 for page in pages}
    for source, links in outbound.items():
        for target in links:
            matches = alias_map.get(target, set())
            if len(matches) == 1:
                target_page = next(iter(matches))
                if target_page != source:
                    inbound[target_page] += 1
    for page, count in inbound.items():
        if count == 0:
            add(findings, "warning", "page-orphan", page.relative_to(root), "no inbound wikilinks from another page")


def lint_index(root: Path, pages: Sequence[Path], alias_map: Dict[str, Set[Path]], findings: List[Finding]) -> None:
    index_path = root / "index.md"
    if not index_path.is_file() or index_path.is_symlink():
        return
    text = read_text(index_path)
    indexed: Set[Path] = set()
    index_counts: Dict[Path, int] = {}
    for match in WIKILINK_RE.finditer(text):
        if unsafe_wikilink_target(match.group(1)):
            add(
                findings,
                "error",
                "index-link-outside-root",
                "index.md",
                f"index wikilink must stay inside this wiki: [[{match.group(1)}]]",
            )
            continue
        target = normalize_target(match.group(1))
        matches = alias_map.get(target, set())
        if not matches:
            add(findings, "error", "index-link-broken", "index.md", f"unresolved index link: [[{target}]]")
        elif len(matches) > 1:
            add(findings, "warning", "index-link-ambiguous", "index.md", f"ambiguous index link: [[{target}]]")
        else:
            page = next(iter(matches))
            indexed.add(page)
            index_counts[page] = index_counts.get(page, 0) + 1
    for page, count in sorted(index_counts.items(), key=lambda item: str(item[0])):
        if count > 1:
            add(
                findings,
                "error",
                "index-page-duplicate",
                page.relative_to(root),
                f"page appears {count} times in index.md; expected exactly once",
            )
    for page in pages:
        if page not in indexed:
            add(findings, "error", "index-page-missing", page.relative_to(root), "page is not listed in index.md")

    header_match = re.search(r"Total pages:\s*(\d+)", text, re.I)
    if header_match and int(header_match.group(1)) != len(pages):
        add(
            findings,
            "warning",
            "index-count-mismatch",
            "index.md",
            f"header says {header_match.group(1)} pages; filesystem has {len(pages)}",
        )


def raw_body_bytes(data: bytes) -> Tuple[Optional[bytes], Optional[str]]:
    match = re.match(br"\A---\r?\n.*?^---\r?\n", data, flags=re.S | re.M)
    if not match:
        return None, "missing raw frontmatter delimiters"
    return data[match.end() :], None


def lint_raw(root: Path, findings: List[Finding]) -> None:
    raw_root = root / "raw"
    if not raw_root.is_dir() or raw_root.is_symlink():
        return
    all_files = safe_files(root, raw_root, findings)
    referenced_snapshots: Set[Path] = set()
    for path in (item for item in all_files if item.suffix.casefold() == ".md"):
        rel = path.relative_to(root)
        try:
            data = path.read_bytes()
            text = data.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            add(findings, "error", "raw-unreadable", rel, str(exc))
            continue
        frontmatter, _, error = parse_frontmatter(text)
        if error or frontmatter is None:
            add(findings, "warning", "raw-frontmatter-invalid", rel, error or "invalid frontmatter")
            continue
        missing = [field for field in RAW_REQUIRED_FRONTMATTER if field not in frontmatter]
        if missing:
            add(findings, "error", "raw-frontmatter-fields-missing", rel, f"missing: {', '.join(missing)}")
        for field in ("source_path", "source_url"):
            value = frontmatter.get(field)
            if value is not None and not isinstance(value, str):
                add(findings, "error", "raw-provenance-invalid", rel, f"{field} must be a string")
        source_path_value = frontmatter.get("source_path")
        source_url_value = frontmatter.get("source_url")
        if isinstance(source_path_value, str) and isinstance(source_url_value, str):
            if not source_path_value.strip() and not source_url_value.strip():
                add(findings, "error", "raw-provenance-empty", rel, "source_path or source_url must be non-empty")
        ingested = frontmatter.get("ingested")
        if ingested is not None and not valid_iso_date(ingested):
            add(findings, "error", "raw-ingested-date-invalid", rel, "ingested must be a real date using YYYY-MM-DD")
        expected = frontmatter.get("sha256")
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
            add(findings, "warning", "raw-hash-missing", rel, "sha256 is missing or invalid")
            continue
        body, body_error = raw_body_bytes(data)
        if body_error or body is None:
            add(findings, "warning", "raw-frontmatter-invalid", rel, body_error or "cannot locate body")
            continue
        body_actual = hashlib.sha256(body).hexdigest()
        if body_actual.casefold() != expected.casefold():
            add(findings, "error", "raw-hash-drift", rel, f"stored {expected}; actual {body_actual}")
        snapshot_file = frontmatter.get("snapshot_file")
        if snapshot_file is not None:
            if (
                not isinstance(snapshot_file, str)
                or not snapshot_file.strip()
                or Path(snapshot_file).name != snapshot_file
                or snapshot_file in (".", "..")
                or Path(snapshot_file).suffix.casefold() == ".md"
            ):
                add(
                    findings,
                    "error",
                    "raw-snapshot-file-invalid",
                    rel,
                    "snapshot_file must be the basename of an adjacent binary file",
                )
                continue
            snapshot_path = path.parent / snapshot_file
            if snapshot_path.is_symlink():
                add(findings, "error", "raw-snapshot-symlink", rel, f"binary snapshot is a symlink: {snapshot_file}")
                continue
            if snapshot_path not in all_files or not snapshot_path.is_file():
                add(findings, "error", "raw-snapshot-missing", rel, f"binary snapshot is missing: {snapshot_file}")
                continue
            referenced_snapshots.add(snapshot_path)
            snapshot_expected = frontmatter.get("snapshot_sha256")
            if not isinstance(snapshot_expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", snapshot_expected):
                add(
                    findings,
                    "error",
                    "raw-snapshot-hash-missing",
                    rel,
                    "snapshot_sha256 is required and must be a 64-character hex digest",
                )
                continue
            snapshot_actual = file_sha256(snapshot_path)
            if snapshot_actual.casefold() != snapshot_expected.casefold():
                add(
                    findings,
                    "error",
                    "raw-snapshot-hash-drift",
                    rel,
                    f"stored {snapshot_expected}; actual {snapshot_actual}",
                )
        elif "snapshot_sha256" in frontmatter:
            add(
                findings,
                "error",
                "raw-snapshot-file-missing",
                rel,
                "snapshot_sha256 requires snapshot_file",
            )

    for path in all_files:
        if path.suffix.casefold() != ".md" and path not in referenced_snapshots:
            add(
                findings,
                "warning",
                "raw-binary-sidecar-missing",
                path.relative_to(root),
                "binary snapshot has no adjacent Markdown sidecar referencing it with snapshot_file",
            )


def lint_log(root: Path, findings: List[Finding]) -> None:
    path = root / "log.md"
    if not path.is_file() or path.is_symlink():
        return
    entries = len(re.findall(r"^##\s+\[\d{4}-\d{2}-\d{2}\]", read_text(path), flags=re.M))
    if entries > 500:
        add(findings, "warning", "log-rotation-needed", "log.md", f"log contains {entries} entries")


def lint_root(root: Path) -> List[Finding]:
    findings: List[Finding] = []
    for name in REQUIRED_FILES:
        path = root / name
        if not path.is_file():
            add(findings, "error", "required-file-missing", name, "required wiki file is missing")
        elif path.is_symlink():
            add(findings, "error", "required-file-symlink", name, "required wiki files must not be symlinks")
    for name in REQUIRED_DIRS:
        path = root / name
        if not path.is_dir():
            add(findings, "error", "required-directory-missing", name, "required wiki directory is missing")
        elif path.is_symlink():
            add(findings, "error", "required-directory-symlink", name, "required wiki directories must not be symlinks")

    lint_purpose(root, findings)
    schema_path = root / "SCHEMA.md"
    taxonomy: Set[str] = set()
    if schema_path.is_file() and not schema_path.is_symlink():
        taxonomy = extract_taxonomy(read_text(schema_path))
        if not taxonomy:
            add(findings, "warning", "taxonomy-empty", "SCHEMA.md", "no concrete tags found under Tag taxonomy")
    pages, outbound, alias_map = lint_pages(root, findings, taxonomy)
    lint_orphans(root, pages, outbound, alias_map, findings)
    lint_index(root, pages, alias_map, findings)
    lint_raw(root, findings)
    lint_log(root, findings)
    return sorted(findings, key=lambda item: (SEVERITY_ORDER[item.severity], item.path, item.code, item.message))


def payload_for(root: Path, findings: Sequence[Finding]) -> Dict[str, Any]:
    counts = {severity: sum(1 for item in findings if item.severity == severity) for severity in SEVERITY_ORDER}
    return {
        "status": "clean" if not findings else "findings",
        "root": str(root),
        "checked_at": date.today().isoformat(),
        "counts": counts,
        "findings": [asdict(item) for item in findings],
    }


def render_human(payload: Dict[str, Any]) -> str:
    findings = payload.get("findings", [])
    if not findings:
        return f"clean: {payload['root']}"
    lines = [
        f"findings: {payload['root']} | errors={payload['counts']['error']} warnings={payload['counts']['warning']} info={payload['counts']['info']}"
    ]
    for severity in ("error", "warning", "info"):
        group = [item for item in findings if item["severity"] == severity]
        if not group:
            continue
        lines.append(f"\n{severity.upper()}")
        lines.extend(f"- {item['code']} | {item['path']} | {item['message']}" for item in group)
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="wiki root to inspect")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        root = Path(args.root).expanduser()
        if not root.is_absolute():
            root = Path.cwd() / root
        root = root.resolve(strict=True)
        if not root.is_dir():
            raise LintFatal(f"root is not a directory: {root}")
        findings = lint_root(root)
        payload = payload_for(root, findings)
        exit_code = 0 if not findings else 1
    except (LintFatal, OSError) as exc:
        payload = {"status": "invalid", "message": str(exc)}
        exit_code = 2
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        if payload.get("status") == "invalid":
            print(f"invalid: {payload['message']}")
        else:
            print(render_human(payload))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
