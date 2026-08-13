#!/usr/bin/env python3
"""Deterministic, dependency-free registry for isolated local LLM wikis.

The registry is a deliberately small YAML subset.  This module never reads wiki
content for semantic routing and never creates, moves, or deletes a wiki root.
Mutations are serialized with an adjacent lock and committed atomically.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple


REGISTRY_VERSION = 1
DEFAULT_REGISTRY = Path.home() / ".codex" / "llm-wiki" / "registry.yaml"
REQUIRED_MARKERS = ("purpose.md", "SCHEMA.md", "index.md", "log.md", "raw")
ENTRY_FIELDS = ("name", "path", "description", "aliases", "context_paths")
ID_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
LOCK_TIMEOUT_SECONDS = 10.0
STALE_LOCK_SECONDS = 300.0


class RegistryError(Exception):
    """A safe, user-facing registry error."""


def _fold(value: str) -> str:
    return value.strip().casefold()


def _json_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _parse_scalar(raw: str, line_no: int) -> str:
    value = raw.strip()
    if not value:
        raise RegistryError(f"line {line_no}: empty scalar")
    if value.startswith('"'):
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError as exc:
            raise RegistryError(f"line {line_no}: invalid quoted string: {exc.msg}") from exc
        if not isinstance(decoded, str):
            raise RegistryError(f"line {line_no}: expected a string")
        return decoded
    if value.startswith("'"):
        if len(value) < 2 or not value.endswith("'"):
            raise RegistryError(f"line {line_no}: unterminated single-quoted string")
        return value[1:-1].replace("''", "'")
    if any(ch in value for ch in ("#", "\t", "!", "&", "*", "{", "}", "[", "]", "|", ">")):
        raise RegistryError(
            f"line {line_no}: unsupported YAML syntax; quote scalar values with JSON-style double quotes"
        )
    return value


def parse_registry_yaml(text: str) -> Dict[str, Any]:
    """Parse the strict version-1 registry YAML subset."""
    if "\t" in text:
        raise RegistryError("tabs are not allowed in registry YAML")
    raw_lines = text.splitlines()
    lines: List[Tuple[int, int, str]] = []
    for line_no, raw in enumerate(raw_lines, 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if indent % 2:
            raise RegistryError(f"line {line_no}: indentation must use multiples of two spaces")
        content = raw[indent:].rstrip()
        if content.startswith(("---", "...", "!", "&", "*")):
            raise RegistryError(f"line {line_no}: YAML documents, tags, anchors, and aliases are unsupported")
        lines.append((line_no, indent, content))

    if not lines:
        raise RegistryError("registry file is empty")

    version_seen = False
    wikis_seen = False
    wikis_inline_empty = False
    wikis: Dict[str, Dict[str, Any]] = {}
    current_id: Optional[str] = None
    current_list: Optional[str] = None

    for line_no, indent, content in lines:
        if indent == 0:
            current_id = None
            current_list = None
            if content.startswith("version:"):
                if version_seen:
                    raise RegistryError(f"line {line_no}: duplicate version key")
                value = content.split(":", 1)[1].strip()
                if value != str(REGISTRY_VERSION):
                    raise RegistryError(
                        f"line {line_no}: unsupported registry version {value!r}; expected {REGISTRY_VERSION}"
                    )
                version_seen = True
            elif content == "wikis:" or content == "wikis: {}":
                if wikis_seen:
                    raise RegistryError(f"line {line_no}: duplicate wikis key")
                wikis_seen = True
                wikis_inline_empty = content.endswith("{}")
            else:
                key = content.split(":", 1)[0]
                raise RegistryError(f"line {line_no}: unknown top-level key {key!r}")
            continue

        if not wikis_seen:
            raise RegistryError(f"line {line_no}: entries must appear under wikis")
        if wikis_inline_empty:
            raise RegistryError(f"line {line_no}: wikis: {{}} cannot also contain entries")

        if indent == 2:
            current_list = None
            if not content.endswith(":") or content.count(":") != 1:
                raise RegistryError(f"line {line_no}: expected a wiki ID followed by ':'")
            wiki_id = content[:-1].strip()
            if not ID_RE.fullmatch(wiki_id):
                raise RegistryError(f"line {line_no}: invalid wiki ID {wiki_id!r}")
            if wiki_id in wikis:
                raise RegistryError(f"line {line_no}: duplicate wiki ID {wiki_id!r}")
            wikis[wiki_id] = {}
            current_id = wiki_id
            continue

        if indent == 4:
            if current_id is None:
                raise RegistryError(f"line {line_no}: field appears outside a wiki entry")
            if ":" not in content:
                raise RegistryError(f"line {line_no}: expected field: value")
            field, raw_value = content.split(":", 1)
            field = field.strip()
            raw_value = raw_value.strip()
            if field not in ENTRY_FIELDS:
                raise RegistryError(f"line {line_no}: unknown wiki field {field!r}")
            entry = wikis[current_id]
            if field in entry:
                raise RegistryError(f"line {line_no}: duplicate field {field!r}")
            if field in ("aliases", "context_paths"):
                if raw_value == "[]":
                    entry[field] = []
                    current_list = None
                elif not raw_value:
                    entry[field] = []
                    current_list = field
                else:
                    raise RegistryError(f"line {line_no}: {field} must be a block list or []")
            else:
                if not raw_value:
                    raise RegistryError(f"line {line_no}: {field} requires a scalar value")
                entry[field] = _parse_scalar(raw_value, line_no)
                current_list = None
            continue

        if indent == 6:
            if current_id is None or current_list is None:
                raise RegistryError(f"line {line_no}: list item appears outside aliases/context_paths")
            if not content.startswith("- "):
                raise RegistryError(f"line {line_no}: expected '- value'")
            value = _parse_scalar(content[2:].strip(), line_no)
            wikis[current_id][current_list].append(value)
            continue

        raise RegistryError(f"line {line_no}: unsupported indentation level")

    if not version_seen:
        raise RegistryError("missing required top-level key 'version'")
    if not wikis_seen:
        raise RegistryError("missing required top-level key 'wikis'")

    registry: Dict[str, Any] = {"version": REGISTRY_VERSION, "wikis": wikis}
    validate_registry_structure(registry)
    return registry


def serialize_registry(registry: Dict[str, Any]) -> str:
    validate_registry_structure(registry)
    wikis = registry["wikis"]
    if not wikis:
        return "version: 1\nwikis: {}\n"
    out = ["version: 1", "wikis:"]
    for wiki_id in sorted(wikis):
        entry = wikis[wiki_id]
        out.append(f"  {wiki_id}:")
        for field in ("name", "path", "description"):
            out.append(f"    {field}: {_json_string(entry[field])}")
        for field in ("aliases", "context_paths"):
            values = entry.get(field, [])
            if not values:
                continue
            out.append(f"    {field}:")
            for value in values:
                out.append(f"      - {_json_string(value)}")
    return "\n".join(out) + "\n"


def _path_key(value: str) -> str:
    real = os.path.realpath(value)
    try:
        stat_result = os.stat(real)
    except OSError:
        return "path:" + os.path.normcase(real)
    return f"inode:{stat_result.st_dev}:{stat_result.st_ino}"


def _paths_overlap(first: str, second: str) -> bool:
    first_real = os.path.realpath(first)
    second_real = os.path.realpath(second)
    try:
        common = os.path.commonpath([first_real, second_real])
    except ValueError:
        return False
    return common == first_real or common == second_real


def validate_registry_structure(registry: Dict[str, Any]) -> None:
    if set(registry) != {"version", "wikis"}:
        raise RegistryError("registry must contain only version and wikis")
    if registry["version"] != REGISTRY_VERSION or not isinstance(registry["wikis"], dict):
        raise RegistryError("invalid registry structure")

    labels: Dict[str, str] = {}
    paths: Dict[str, str] = {}
    wiki_roots: List[Tuple[str, str]] = []
    context_roots: List[Tuple[str, str]] = []
    for wiki_id, entry in registry["wikis"].items():
        if not isinstance(wiki_id, str) or not ID_RE.fullmatch(wiki_id):
            raise RegistryError(f"invalid wiki ID {wiki_id!r}")
        if not isinstance(entry, dict):
            raise RegistryError(f"wiki {wiki_id!r} must be a mapping")
        unknown = set(entry) - set(ENTRY_FIELDS)
        if unknown:
            raise RegistryError(f"wiki {wiki_id!r} has unknown fields: {', '.join(sorted(unknown))}")
        for field in ("name", "path", "description"):
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise RegistryError(f"wiki {wiki_id!r} requires a non-empty {field}")
        for field in ("aliases", "context_paths"):
            value = entry.get(field, [])
            if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
                raise RegistryError(f"wiki {wiki_id!r} field {field} must be a list of non-empty strings")
            if len({_fold(item) for item in value}) != len(value):
                raise RegistryError(f"wiki {wiki_id!r} field {field} contains duplicates")
        if not os.path.isabs(entry["path"]):
            raise RegistryError(f"wiki {wiki_id!r} path must be absolute")
        for context_path in entry.get("context_paths", []):
            if not os.path.isabs(context_path):
                raise RegistryError(f"wiki {wiki_id!r} context path must be absolute: {context_path!r}")

        local_labels = [wiki_id, entry["name"], *entry.get("aliases", [])]
        for label in local_labels:
            key = _fold(label)
            previous = labels.get(key)
            if previous is not None and previous != wiki_id:
                raise RegistryError(f"routing label {label!r} collides between {previous!r} and {wiki_id!r}")
            labels[key] = wiki_id

        path_key = _path_key(entry["path"])
        previous_path = paths.get(path_key)
        if previous_path is not None:
            raise RegistryError(f"wiki path collision between {previous_path!r} and {wiki_id!r}")
        paths[path_key] = wiki_id
        wiki_roots.append((wiki_id, entry["path"]))
        context_roots.extend((wiki_id, value) for value in entry.get("context_paths", []))

    for wiki_id, wiki_root in wiki_roots:
        for context_id, context_root in context_roots:
            if _paths_overlap(wiki_root, context_root):
                raise RegistryError(
                    f"wiki path for {wiki_id!r} overlaps project context path for {context_id!r}: {context_root}"
                )


def empty_registry() -> Dict[str, Any]:
    return {"version": REGISTRY_VERSION, "wikis": {}}


def registry_path(explicit: Optional[str]) -> Path:
    raw = explicit or os.environ.get("LLM_WIKI_REGISTRY")
    path = Path(raw).expanduser() if raw else DEFAULT_REGISTRY
    if not path.is_absolute():
        path = Path.cwd() / path
    return Path(os.path.abspath(str(path)))


def load_registry(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return empty_registry()
    if not path.is_file():
        raise RegistryError(f"registry path is not a file: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RegistryError(f"cannot read registry {path}: {exc}") from exc
    return parse_registry_yaml(text)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _lock_is_stale(lock_path: Path) -> bool:
    owner_path = lock_path / "owner.json"
    try:
        owner = json.loads(owner_path.read_text(encoding="utf-8"))
        created = float(owner.get("created", 0))
        host = str(owner.get("host", ""))
        pid = int(owner.get("pid", 0))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        try:
            created = lock_path.stat().st_mtime
        except OSError:
            return False
        host = ""
        pid = 0
    if time.time() - created <= STALE_LOCK_SECONDS:
        return False
    return host != socket.gethostname() or not _pid_alive(pid)


def _remove_lock(lock_path: Path) -> None:
    owner_path = lock_path / "owner.json"
    try:
        owner_path.unlink()
    except FileNotFoundError:
        pass
    lock_path.rmdir()


@contextmanager
def registry_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_path = Path(str(path) + ".lock")
    deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
    while True:
        try:
            lock_path.mkdir(mode=0o700)
        except FileExistsError:
            if _lock_is_stale(lock_path):
                try:
                    _remove_lock(lock_path)
                    continue
                except OSError:
                    pass
            if time.monotonic() >= deadline:
                raise RegistryError(f"timed out waiting for registry lock: {lock_path}")
            time.sleep(0.05)
            continue
        owner = {"pid": os.getpid(), "host": socket.gethostname(), "created": time.time()}
        try:
            (lock_path / "owner.json").write_text(json.dumps(owner), encoding="utf-8")
        except OSError as exc:
            try:
                _remove_lock(lock_path)
            except OSError:
                pass
            raise RegistryError(f"cannot initialize registry lock {lock_path}: {exc}") from exc
        break
    try:
        yield
    finally:
        try:
            _remove_lock(lock_path)
        except OSError:
            pass


def atomic_write_registry(path: Path, registry: Dict[str, Any]) -> None:
    data = serialize_registry(registry)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent), text=True)
    temp_path = Path(temp_name)
    try:
        os.chmod(temp_path, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temp_path), str(path))
        try:
            dir_fd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except Exception:
        try:
            temp_path.unlink()
        except FileNotFoundError:
            pass
        raise


def canonical_existing_directory(raw: str, label: str) -> str:
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise RegistryError(f"{label} does not exist or cannot be resolved: {candidate}: {exc}") from exc
    if not resolved.is_dir():
        raise RegistryError(f"{label} is not a directory: {resolved}")
    return str(resolved)


def validate_wiki_root(raw: str) -> str:
    root = canonical_existing_directory(raw, "wiki path")
    missing: List[str] = []
    for marker in REQUIRED_MARKERS:
        marker_path = Path(root) / marker
        if marker_path.is_symlink():
            raise RegistryError(f"not a valid wiki root {root}; marker must not be a symlink: {marker}")
        if marker == "raw":
            ok = marker_path.is_dir()
        else:
            ok = marker_path.is_file()
        if not ok:
            missing.append(marker)
    if missing:
        raise RegistryError(f"not a valid wiki root {root}; missing: {', '.join(missing)}")
    for current_raw, dirnames, filenames in os.walk(root, followlinks=False):
        current = Path(current_raw)
        for name in [*dirnames, *filenames]:
            candidate = current / name
            if candidate.is_symlink():
                relative = candidate.relative_to(Path(root))
                raise RegistryError(f"not a valid wiki root {root}; internal symlink is forbidden: {relative}")
    return root


def normalize_context_paths(values: Sequence[str]) -> List[str]:
    result: List[str] = []
    seen = set()
    for value in values:
        path = canonical_existing_directory(value, "context path")
        key = _path_key(path)
        if key in seen:
            raise RegistryError(f"duplicate context path: {path}")
        seen.add(key)
        result.append(path)
    return result


def entry_payload(wiki_id: str, entry: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": wiki_id,
        "name": entry["name"],
        "path": entry["path"],
        "description": entry["description"],
        "aliases": list(entry.get("aliases", [])),
        "context_paths": list(entry.get("context_paths", [])),
    }


def exact_candidates(registry: Dict[str, Any], selector: str) -> List[Tuple[str, Dict[str, Any]]]:
    key = _fold(selector)
    matches: List[Tuple[str, Dict[str, Any]]] = []
    for wiki_id, entry in registry["wikis"].items():
        labels = [wiki_id, entry["name"], *entry.get("aliases", [])]
        if any(_fold(label) == key for label in labels):
            matches.append((wiki_id, entry))
    return matches


def _is_within(candidate: str, ancestor: str) -> bool:
    try:
        return os.path.commonpath([candidate, ancestor]) == ancestor
    except ValueError:
        return False


def path_candidates(
    registry: Dict[str, Any], raw_path: str, include_context: bool
) -> List[Tuple[int, str, Dict[str, Any], str]]:
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    resolved = os.path.realpath(str(candidate))
    matches: List[Tuple[int, str, Dict[str, Any], str]] = []
    for wiki_id, entry in registry["wikis"].items():
        roots = [(entry["path"], "wiki_path")]
        if include_context:
            roots.extend((value, "context_path") for value in entry.get("context_paths", []))
        for root, kind in roots:
            root_real = os.path.realpath(root)
            if _is_within(resolved, root_real):
                matches.append((len(root_real), wiki_id, entry, kind))
    if not matches:
        return []
    longest = max(item[0] for item in matches)
    best: Dict[str, Tuple[int, str, Dict[str, Any], str]] = {}
    for item in matches:
        if item[0] == longest:
            best[item[1]] = item
    return list(best.values())


def resolution_payload(
    status: str,
    reason: Optional[str] = None,
    matches: Iterable[Tuple[str, Dict[str, Any]]] = (),
    message: Optional[str] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"status": status}
    if reason:
        payload["reason"] = reason
    candidates = [entry_payload(wiki_id, entry) for wiki_id, entry in matches]
    if status == "resolved" and len(candidates) == 1:
        payload["wiki"] = candidates[0]
    elif candidates:
        payload["candidates"] = candidates
    if message:
        payload["message"] = message
    return payload


def resolve_registry(
    registry: Dict[str, Any], selector: Optional[str], explicit_path: Optional[str], cwd: Optional[str]
) -> Dict[str, Any]:
    selector_matches = exact_candidates(registry, selector) if selector else []
    path_matches_raw = (
        path_candidates(registry, explicit_path, include_context=True) if explicit_path else []
    )
    path_matches = [(wiki_id, entry) for _, wiki_id, entry, _ in path_matches_raw]

    if selector and explicit_path:
        if not selector_matches and not path_matches:
            return resolution_payload(
                "not_found",
                "explicit_signals",
                message=f"no wiki matches selector {selector!r} or path {explicit_path!r}",
            )
        if len(selector_matches) == 1:
            selected_id = selector_matches[0][0]
            path_ids = {wiki_id for wiki_id, _ in path_matches}
            if selected_id in path_ids:
                return resolution_payload("resolved", "selector_and_path", selector_matches)
        combined: Dict[str, Dict[str, Any]] = {}
        for wiki_id, entry in [*selector_matches, *path_matches]:
            combined[wiki_id] = entry
        return resolution_payload(
            "invalid",
            "conflicting_explicit_signals",
            sorted(combined.items()),
            f"selector {selector!r} and path {explicit_path!r} do not identify the same wiki",
        )

    if selector:
        if len(selector_matches) == 1:
            return resolution_payload("resolved", "selector", selector_matches)
        if len(selector_matches) > 1:
            return resolution_payload("ambiguous", "selector", selector_matches)
        return resolution_payload("not_found", "selector", message=f"no wiki matches {selector!r}")

    if explicit_path:
        if len(path_matches) == 1:
            return resolution_payload("resolved", "path", path_matches)
        if len(path_matches) > 1:
            return resolution_payload("ambiguous", "path", path_matches)
        return resolution_payload("not_found", "path", message=f"no wiki contains path {explicit_path!r}")

    cwd_value = cwd or os.getcwd()
    matches = path_candidates(registry, cwd_value, include_context=True)
    pairs = [(wiki_id, entry) for _, wiki_id, entry, _ in matches]
    if len(pairs) == 1:
        return resolution_payload("resolved", "cwd", pairs)
    if len(pairs) > 1:
        return resolution_payload("ambiguous", "cwd", pairs)
    return resolution_payload("not_found", "cwd", message="no registered wiki matches the current directory")


def _mutate(path: Path, callback: Any) -> Any:
    with registry_lock(path):
        registry = load_registry(path)
        result = callback(registry)
        validate_registry_structure(registry)
        atomic_write_registry(path, registry)
        return result


def command_list(path: Path, _args: argparse.Namespace) -> Tuple[Dict[str, Any], int]:
    registry = load_registry(path)
    wikis = [entry_payload(wiki_id, registry["wikis"][wiki_id]) for wiki_id in sorted(registry["wikis"])]
    return {"status": "ok", "registry": str(path), "wikis": wikis}, 0


def command_show(path: Path, args: argparse.Namespace) -> Tuple[Dict[str, Any], int]:
    registry = load_registry(path)
    result = resolve_registry(registry, args.selector, None, None)
    return result, 0 if result["status"] == "resolved" else 1


def command_register(path: Path, args: argparse.Namespace) -> Tuple[Dict[str, Any], int]:
    if not ID_RE.fullmatch(args.id):
        raise RegistryError("ID must use lowercase letters, digits, and internal hyphens")
    root = validate_wiki_root(args.path)
    contexts = normalize_context_paths(args.context_path or [])
    aliases = [value.strip() for value in (args.alias or [])]
    entry = {
        "name": args.name.strip(),
        "path": root,
        "description": args.description.strip(),
        "aliases": aliases,
        "context_paths": contexts,
    }

    def apply(registry: Dict[str, Any]) -> Dict[str, Any]:
        if args.id in registry["wikis"]:
            raise RegistryError(f"wiki ID already exists: {args.id}")
        registry["wikis"][args.id] = entry
        validate_registry_structure(registry)
        return entry_payload(args.id, entry)

    wiki = _mutate(path, apply)
    return {"status": "ok", "action": "registered", "registry": str(path), "wiki": wiki}, 0


def command_update(path: Path, args: argparse.Namespace) -> Tuple[Dict[str, Any], int]:
    if not any(
        [
            args.name is not None,
            args.description is not None,
            args.alias is not None,
            args.clear_aliases,
            args.context_path is not None,
            args.clear_context_paths,
        ]
    ):
        raise RegistryError("update requires at least one changed field")

    def apply(registry: Dict[str, Any]) -> Dict[str, Any]:
        if args.id not in registry["wikis"]:
            raise RegistryError(f"unknown wiki ID: {args.id}")
        entry = registry["wikis"][args.id]
        if args.name is not None:
            entry["name"] = args.name.strip()
        if args.description is not None:
            entry["description"] = args.description.strip()
        if args.clear_aliases:
            entry["aliases"] = []
        elif args.alias is not None:
            entry["aliases"] = [value.strip() for value in args.alias]
        if args.clear_context_paths:
            entry["context_paths"] = []
        elif args.context_path is not None:
            entry["context_paths"] = normalize_context_paths(args.context_path)
        validate_registry_structure(registry)
        return entry_payload(args.id, entry)

    wiki = _mutate(path, apply)
    return {"status": "ok", "action": "updated", "registry": str(path), "wiki": wiki}, 0


def command_rebind(path: Path, args: argparse.Namespace) -> Tuple[Dict[str, Any], int]:
    root = validate_wiki_root(args.path)

    def apply(registry: Dict[str, Any]) -> Dict[str, Any]:
        if args.id not in registry["wikis"]:
            raise RegistryError(f"unknown wiki ID: {args.id}")
        registry["wikis"][args.id]["path"] = root
        validate_registry_structure(registry)
        return entry_payload(args.id, registry["wikis"][args.id])

    wiki = _mutate(path, apply)
    return {"status": "ok", "action": "rebound", "registry": str(path), "wiki": wiki}, 0


def command_unregister(path: Path, args: argparse.Namespace) -> Tuple[Dict[str, Any], int]:
    if args.confirm_id != args.id:
        raise RegistryError("--confirm-id must exactly match the ID being unregistered")

    def apply(registry: Dict[str, Any]) -> Dict[str, Any]:
        if args.id not in registry["wikis"]:
            raise RegistryError(f"unknown wiki ID: {args.id}")
        entry = registry["wikis"].pop(args.id)
        return entry_payload(args.id, entry)

    wiki = _mutate(path, apply)
    return {
        "status": "ok",
        "action": "unregistered",
        "registry": str(path),
        "wiki": wiki,
        "wiki_directory_untouched": True,
    }, 0


def command_resolve(path: Path, args: argparse.Namespace) -> Tuple[Dict[str, Any], int]:
    registry = load_registry(path)
    result = resolve_registry(registry, args.selector, args.path, args.cwd)
    if result["status"] == "resolved":
        return result, 0
    if result["status"] == "invalid":
        return result, 2
    return result, 1


def command_doctor(path: Path, _args: argparse.Namespace) -> Tuple[Dict[str, Any], int]:
    registry = load_registry(path)
    findings: List[Dict[str, str]] = []
    for wiki_id, entry in sorted(registry["wikis"].items()):
        root = Path(entry["path"])
        if not root.exists():
            findings.append({"severity": "error", "wiki": wiki_id, "message": f"wiki path is missing: {root}"})
            continue
        if not root.is_dir():
            findings.append({"severity": "error", "wiki": wiki_id, "message": f"wiki path is not a directory: {root}"})
            continue
        for marker in REQUIRED_MARKERS:
            marker_path = root / marker
            ok = not marker_path.is_symlink() and (marker_path.is_dir() if marker == "raw" else marker_path.is_file())
            if not ok:
                findings.append(
                    {"severity": "error", "wiki": wiki_id, "message": f"missing or unsafe required marker: {marker}"}
                )
        canonical = os.path.realpath(entry["path"])
        if canonical != entry["path"]:
            findings.append(
                {
                    "severity": "warning",
                    "wiki": wiki_id,
                    "message": f"stored path is not canonical; consider rebind to {canonical}",
                }
            )
        for context_path in entry.get("context_paths", []):
            if not Path(context_path).is_dir():
                findings.append(
                    {"severity": "warning", "wiki": wiki_id, "message": f"context path is unavailable: {context_path}"}
                )

    status = "ok" if not findings else "issues"
    errors = sum(1 for finding in findings if finding["severity"] == "error")
    payload = {
        "status": status,
        "registry": str(path),
        "wiki_count": len(registry["wikis"]),
        "findings": findings,
    }
    return payload, 1 if findings else 0


def build_command_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            "Global options may appear before or after the command: "
            "--registry PATH overrides LLM_WIKI_REGISTRY/default; --json emits JSON."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="list registered wikis")

    show = subparsers.add_parser("show", help="show one wiki by ID, name, or alias")
    show.add_argument("selector")

    register = subparsers.add_parser("register", help="validate and register an existing wiki")
    register.add_argument("--id", required=True)
    register.add_argument("--name", required=True)
    register.add_argument("--path", required=True)
    register.add_argument("--description", required=True)
    register.add_argument("--alias", action="append")
    register.add_argument("--context-path", action="append")

    update = subparsers.add_parser("update", help="update routing metadata without moving a wiki")
    update.add_argument("id")
    update.add_argument("--name")
    update.add_argument("--description")
    alias_group = update.add_mutually_exclusive_group()
    alias_group.add_argument("--alias", action="append")
    alias_group.add_argument("--clear-aliases", action="store_true")
    context_group = update.add_mutually_exclusive_group()
    context_group.add_argument("--context-path", action="append")
    context_group.add_argument("--clear-context-paths", action="store_true")

    rebind = subparsers.add_parser("rebind", help="point a record at an already moved valid wiki")
    rebind.add_argument("id")
    rebind.add_argument("--path", required=True)

    unregister = subparsers.add_parser("unregister", help="remove a registry record, never wiki files")
    unregister.add_argument("id")
    unregister.add_argument("--confirm-id", required=True)

    resolve = subparsers.add_parser("resolve", help="resolve exact selector/path/cwd signals")
    resolve.add_argument("selector", nargs="?")
    resolve.add_argument("--path")
    resolve.add_argument("--cwd")

    subparsers.add_parser("doctor", help="read-only registry and marker diagnostics")
    return parser


def extract_global_options(argv: Sequence[str]) -> Tuple[Optional[str], bool, List[str]]:
    registry: Optional[str] = None
    json_output = False
    remaining: List[str] = []
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == "--json":
            json_output = True
            index += 1
            continue
        if token == "--registry":
            if index + 1 >= len(argv):
                raise RegistryError("--registry requires a path")
            registry = argv[index + 1]
            index += 2
            continue
        if token.startswith("--registry="):
            registry = token.split("=", 1)[1]
            index += 1
            continue
        remaining.append(token)
        index += 1
    return registry, json_output, remaining


def render_human(payload: Dict[str, Any]) -> str:
    status = payload.get("status", "unknown")
    if "wiki" in payload:
        wiki = payload["wiki"]
        return f"{status}: {wiki['id']} | {wiki['name']} | {wiki['path']}"
    if "wikis" in payload:
        if not payload["wikis"]:
            return f"{status}: no registered wikis"
        return "\n".join(
            [f"{status}: {len(payload['wikis'])} registered wiki(s)"]
            + [f"- {wiki['id']} | {wiki['name']} | {wiki['path']} | {wiki['description']}" for wiki in payload["wikis"]]
        )
    if "candidates" in payload:
        return "\n".join(
            [f"{status}: {payload.get('reason', '')}".rstrip()]
            + [f"- {wiki['id']} | {wiki['name']} | {wiki['path']} | {wiki['description']}" for wiki in payload["candidates"]]
        )
    if "findings" in payload:
        if not payload["findings"]:
            return f"{status}: registry is healthy ({payload.get('wiki_count', 0)} wiki(s))"
        return "\n".join(
            [f"{status}: {len(payload['findings'])} finding(s)"]
            + [f"- [{item['severity']}] {item.get('wiki', '-')}: {item['message']}" for item in payload["findings"]]
        )
    return f"{status}: {payload.get('message', payload.get('action', ''))}".rstrip()


COMMANDS = {
    "list": command_list,
    "show": command_show,
    "register": command_register,
    "update": command_update,
    "rebind": command_rebind,
    "unregister": command_unregister,
    "resolve": command_resolve,
    "doctor": command_doctor,
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    json_output = "--json" in raw_argv
    try:
        explicit_registry, json_output, command_argv = extract_global_options(raw_argv)
        parser = build_command_parser()
        args = parser.parse_args(command_argv)
        path = registry_path(explicit_registry)
        payload, exit_code = COMMANDS[args.command](path, args)
    except RegistryError as exc:
        payload = {"status": "invalid", "message": str(exc)}
        exit_code = 2
    except OSError as exc:
        payload = {"status": "invalid", "message": f"filesystem error: {exc}"}
        exit_code = 2
    except KeyboardInterrupt:
        payload = {"status": "invalid", "message": "interrupted"}
        exit_code = 130
    if json_output:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(render_human(payload))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
