# Multi-wiki registry contract

## Contents

1. Location and lifecycle
2. YAML schema
3. Validation rules
4. CLI contract
5. Resolution rules
6. Failure and concurrency behavior

## Location and lifecycle

Resolve the registry path in this order:

1. Global CLI option `--registry PATH`.
2. Environment variable `LLM_WIKI_REGISTRY`.
3. `~/.codex/llm-wiki/registry.yaml`.

A missing registry means an empty registry. Create the file lazily on the first successful mutation. Never use `WIKI_PATH`, `~/wiki`, a global active wiki, or a default wiki.

## YAML schema

Empty registry:

```yaml
version: 1
wikis: {}
```

Populated example only:

```yaml
version: 1
wikis:
  avito-auto:
    name: "Avito Auto"
    path: "/absolute/path/to/wiki"
    description: "B2B dealer-stock financing research."
    aliases:
      - "авито"
      - "floor finance"
    context_paths:
      - "/absolute/path/to/project"
```

The entry key is a stable lowercase slug. `name`, `path`, and `description` are required. `aliases` and `context_paths` are optional lists of strings.

The bundled parser intentionally supports only this safe subset: mappings, scalar strings, integer `version`, and lists of strings. It rejects YAML tags, anchors, aliases, multiline scalars, duplicate keys, tabs, and unknown fields.

## Validation rules

- Store canonical absolute paths; expand `~` only from explicit CLI input.
- Require the wiki root to contain `purpose.md`, `SCHEMA.md`, `index.md`, `log.md`, and `raw/`.
- Reject duplicate IDs, case-folded names, aliases, and canonical wiki paths.
- Reject aliases that collide with any other ID, name, or alias.
- Require `context_paths` to be existing directories used only for routing, never as implicit sources.
- Reject containment or overlap between every wiki root and every project `context_path`. Wiki storage stays separate from project folders.
- Overlap between two `context_paths` is allowed but can make path or cwd resolution ambiguous.
- Never store `active`, `default`, source contents, credentials, or wiki-derived knowledge.

## CLI contract

Invoke commands as:

```bash
python3 <skill-root>/scripts/wiki_registry.py [--registry PATH] [--json] COMMAND ...
```

Commands:

- `list` — list entries; a missing registry returns an empty list.
- `show SELECTOR` — select by ID, name, or alias without reading wiki content.
- `register --id ID --name NAME --path PATH --description TEXT [--alias VALUE]... [--context-path PATH]...`
- `update ID [--name NAME] [--description TEXT] [--alias VALUE]... [--clear-aliases] [--context-path PATH]... [--clear-context-paths]` — supplied list flags replace the full stored list.
- `rebind ID --path PATH` — update only the registry path after validating the destination.
- `unregister ID --confirm-id ID` — remove only the record; exact confirmation is required.
- `resolve [SELECTOR] [--path PATH] [--cwd PATH]` — deterministic resolution only.
- `doctor` — read-only registry and marker diagnostics.

Every command supports machine-readable `--json`. Resolution returns one of:

- `resolved` with one entry and a deterministic reason;
- `ambiguous` with candidates;
- `not_found`;
- `invalid` with errors.

Semantic comparison against `description` stays with the agent and runs only after deterministic resolution returns no unique candidate.

## Resolution rules

An explicit user selection always wins. Resolve explicit paths against both wiki roots and `context_paths`. If selector and path are both supplied, they must identify the same wiki; otherwise return `invalid`. Then consider cwd containment. For path and cwd matches, prefer the unique longest ancestor across `path` and `context_paths`; return `ambiguous` on a tie.

Do not select the only registered wiki merely because it is the only entry. An unrelated request must remain unrelated.

## Failure and concurrency behavior

- Treat parse or validation errors as fail-closed. Never overwrite a malformed registry.
- Acquire an adjacent lock directory before every mutation, reread under the lock, and detect stale locks conservatively.
- Write a temporary file in the registry directory, flush and `fsync`, set mode `0600`, atomically replace the registry, and `fsync` the parent directory where supported.
- `doctor` and all reads remain lock-free and non-mutating.
- `rebind` does not move a directory. `unregister` does not delete one.
