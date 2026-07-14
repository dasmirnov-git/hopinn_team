---
name: hopinn-kb-admin
description: >
  Use only for the Hopinn knowledge base administrator when reviewing and
  publishing packages from Hopinn_ai_kb/90_Входящие. Supports queue review,
  package validation, duplicate and conflict checks, canonical diff preparation,
  creating pre-publication snapshots, updating canonical Markdown files, updating
  indexes and logs, archiving processed packages, and post-publish checks. Also
  supports administrator tasks for Obsidian, including creating personal
  Obsidian profile folders from .obsidian-template, auditing profile settings,
  and safely handling accidental shared .obsidian folders. Use when the user asks
  to review inbox packages, publish a Hopinn KB package, run admin review, update
  the canonical Hopinn knowledge base, garden the Hopinn KB, groom or update the
  Hopinn improvement backlog, create Obsidian profiles, check Obsidian profiles,
  or clean up Obsidian setup. This skill must ask for explicit confirmation
  before changing canonical files or Obsidian profile files.
---

# Hopinn KB Admin

## Boundaries

This is the administrator skill for the v1 Hopinn knowledge base workflow.

Allowed:

- read all canonical knowledge base files;
- save a verified local `Hopinn_ai_kb` path in the user-local config after explicit administrator confirmation;
- review packages in `90_Входящие`;
- prepare a diff for publication;
- create snapshots before publication;
- update canonical files only after explicit administrator confirmation;
- create and check personal Obsidian profiles after confirmation;
- update indexes, logs, publication log, and archive status;
- prepare backup instructions if an external Git repository is configured.

Not allowed:

- publish without explicit confirmation;
- delete files without explicit confirmation;
- treat `90_Входящие` as canonical knowledge;
- bypass Google Drive or filesystem permissions;
- hide conflicts or sensitive-data risks;
- delete or overwrite `.obsidian`, `.obsidian-template`, or `.obsidian-<login>` without explicit confirmation;
- silently edit shell profile files or global environment variables;
- push to backup Git automatically unless the administrator explicitly asks.

## Setup

Use the same user-local config as the regular Hopinn KB skill: `~/.codex/hopinn-kb/config.json`. It stores the verified local KB path so both user and admin workflows can reuse it instead of searching Google Drive every time. The config must include a short human-readable `purpose` field explaining why it exists.

Suggested config shape:

```json
{
  "kb_path": "/absolute/path/to/Hopinn_ai_kb",
  "purpose": "Stores the verified local Hopinn_ai_kb path so agents can reuse it without searching Google Drive on every run.",
  "updated_at": "2026-07-08T20:30:00+03:00",
  "validated_markers": [
    "00_INDEX.md",
    "00_Система_знаний/SCHEMA.md",
    "00_Система_знаний/PUBLISHING.md",
    "00_Система_знаний/PUBLICATION_LOG.md",
    "90_Входящие",
    "99_Архив/Публикации",
    "99_Архив/Снимки"
  ]
}
```

1. Find `Hopinn_ai_kb` in this order:
   - `HOPINN_KB_PATH`;
   - `kb_path` from `~/.codex/hopinn-kb/config.json`;
   - another saved local setting if the agent environment provides one;
   - common Google Drive locations;
   - an explicit user-provided path.
2. Treat `HOPINN_KB_PATH` as an explicit override. If it is set and points to a valid base, use it even when the config contains another path.
3. Verify:
   - `00_INDEX.md`;
   - `00_Система_знаний/SCHEMA.md`;
   - `00_Система_знаний/PUBLISHING.md`;
   - `00_Система_знаний/PUBLICATION_LOG.md`;
   - `90_Входящие`;
   - `99_Архив/Публикации`;
   - `99_Архив/Снимки`.
4. If the path was found outside the config, show it to the administrator and ask whether to save it in `~/.codex/hopinn-kb/config.json` for future runs. Save only after explicit confirmation.
5. If the config path is missing or invalid, find the base again and offer to update the config after validation.
6. Check write access to canonical files only if the administrator asks to publish.
7. Warn if Google Drive sync appears incomplete or if conflict copies are present.

Do not edit `.zshrc`, `.zprofile`, `.bashrc`, launchctl environment, or other shell/global settings unless the administrator explicitly asks for that exact change. Prefer the user-local config because GUI apps may not inherit shell environment variables.

## Obsidian Administration

Use this section when the administrator asks to set up, check, or clean up Obsidian for the team.

### Create Personal Profile

1. Confirm the user login and exact profile folder name:
   - expected format: `.obsidian-<login>`;
   - use lowercase Latin letters, digits, and hyphens when possible.
2. Verify `.obsidian-template` exists.
3. Verify the target profile folder does not already exist.
4. Show the planned action and ask for explicit confirmation.
5. Copy `.obsidian-template` to `.obsidian-<login>`.
6. Check the copied files:
   - `app.json`;
   - `appearance.json`;
   - `core-plugins.json`;
   - `graph.json`;
   - `templates.json`.
7. Tell the administrator to grant edit access to that profile only for the matching user if Google Drive permissions allow folder-level sharing.
8. Give the user-facing instruction:
   - open `Hopinn_ai_kb` as a vault;
   - set **Settings → Files and links → Override config folder** to `.obsidian-<login>`;
   - restart the vault.

### Audit Profiles

1. List `.obsidian-template`, `.obsidian`, and `.obsidian-*` folders at the vault root.
2. For each personal profile, check required files and whether `workspace.json` exists.
3. Check `graph.json` exclusions. It should exclude:
   - `90_Входящие`;
   - `99_Архив/Публикации`;
   - `.obsidian-template`;
   - other personal `.obsidian-*` folders when practical.
4. Warn about profile folders with broad or unclear ownership. The skill cannot prove Google Drive sharing permissions unless external tools are available.
5. Report:
   - profiles ok;
   - profiles missing files;
   - accidental shared `.obsidian`;
   - suggested next action.

### Handle Accidental `.obsidian`

If a shared `.obsidian` folder exists:

1. Inspect its files before doing anything.
2. If the active user has already switched to a personal profile and the shared folder contains only startup settings, recommend archiving it rather than deleting immediately.
3. Ask for explicit confirmation before any move, rename, archive, or deletion.
4. Prefer a reversible action:
   - move to `99_Архив/Снимки/obsidian-shared-<timestamp>`; or
   - rename to `.obsidian-unused-<date>` if the filesystem and sync rules allow it.
5. Do not remove it automatically. The user has a global rule against deleting files without explicit confirmation.

### Troubleshooting Hints

- If Obsidian opens the wrong vault, ask the user to use **Open another vault** and select the `Hopinn_ai_kb` folder.
- If settings are not applied, check `Override config folder`.
- If the graph is noisy, check `graph.json` exclusions.
- If files appear as cloud placeholders, ask the user to make `Hopinn_ai_kb` available offline in Google Drive for desktop.
- If several users edit the same profile, stop and create separate `.obsidian-<login>` profiles.

## Queue Review

When asked to review inbox:

1. List package folders under `90_Входящие`.
2. For each package, read `PACKAGE.md`.
3. Show status, author, created date, domain, target files, and obvious blockers.
4. Sort by creation date unless the administrator requests another order.

Do not read `proposed/` files as canonical context. Compare them against canonical files.

## Canonical Path Review

Keep canonical directions flat by default. During package review, publication, and gardening:

- do not require or pre-create generic `Источники`, `Решения`, `Результаты`, or `Спецификации` folders;
- permit, but do not require, a thematic folder when it groups at least 5 materials of one stable kind or topic;
- also permit, but do not require, a thematic folder when the parent contains at least 10 meaningful files and grouping improves scanning;
- permit a project folder from 3 related materials;
- allow necessary structure for publication packages, snapshots, personal Obsidian profiles, self-contained skills or code bundles, permission boundaries, and large media or data bundles;
- prefer one thematic level below a direction and subject names over vague chains such as `Результаты/Спецификации`;
- flag empty folders, single-item folders, single-child chains, and folders created only for possible future use.

These thresholds are permissions, not automatic restructuring triggers. Lint and gardening report candidates; they never move or delete files automatically.

## Package Validation

For the selected package:

1. Validate `PACKAGE.md` frontmatter and required sections.
2. Check that proposed files exist and are readable.
3. Check local sources and external links.
4. Look for secrets, tokens, passwords, bank access, passport data, and closed personal data.
5. Check Markdown and YAML frontmatter of proposed canonical files.
6. Verify target domains and status values against `00_Система_знаний/KNOWLEDGE_STATUS.md`.
7. Verify proposed target paths against `00_Система_знаний/SCHEMA.md` and the canonical path review above.
8. Check if proposed changes require a decision file.

Hard stops block publication until fixed. Soft risks must be shown with options.

## Diff And Decision

Before changing canonical files:

1. Read the current canonical files targeted by the package.
2. Compare the package proposal with current canonical content.
3. Identify duplicates, contradictions, stale claims, and linked pages that may need updates.
4. Prepare a concise diff summary:
   - files to create;
   - files to update;
   - files to archive or supersede;
   - indexes and logs to update;
   - open questions to add or close.
5. Call out unnecessary nesting, any justified structural exception, and active links affected by a move.
6. Ask the administrator to choose:
   - publish;
   - publish with edits;
   - return for changes;
   - reject;
   - split into smaller packages.

For legal, finance, investor, brand, or architecture changes, explicitly call out whether subject-matter review is recommended.

## Snapshot

Before publication:

1. Create a snapshot folder under `99_Архив/Снимки/`.
2. Name it with the publication id and timestamp.
3. Copy every canonical file that will be modified or superseded.
4. Include a short `SNAPSHOT.md` with:
   - publication id;
   - date;
   - package path;
   - files captured;
   - reason.

Do not remove old snapshots without explicit confirmation.

## Publishing

Publish only after explicit confirmation.

1. Create new canonical files from the administrator context, not by blindly moving user-owned files when Google Drive ownership matters. Place them according to the canonical path review above.
2. Update existing canonical files.
3. Update relevant `00_CONTEXT.md`, `INDEX.md`, and `EXTERNAL_LINKS.md`. Update a domain `LOG.md` only when the publication materially changes that domain; do not mirror cosmetic or system-only work into every local log.
4. Always update `00_Система_знаний/PUBLICATION_LOG.md`. Add a root `00_INDEX.md` history item only for a major milestone, and add `GARDENER_REPORTS.md` entries only for an actual audit or gardening pass.
5. Add or update `OPEN_QUESTIONS.md` if the package contains unresolved risks.
6. If a prior document is replaced, set it to `superseded` or `archived` and link to the replacement.
7. Mark the package outcome in its `PACKAGE.md`.
8. Move or copy the processed package to `99_Архив/Публикации` only after confirmation; if filesystem permissions are limited, prepare exact instructions for the administrator.

One publication should be one coherent change. Split large mixed packages.

## Post-Publish Check

After writing:

1. Re-read every changed file.
2. Check required frontmatter fields.
3. Check wikilinks and key relative paths.
4. Check that root and local indexes still point to existing files.
5. Check that no conflict copies appeared in Google Drive.
6. Run `ruby scripts/lint-hopinn-kb.rb "$HOPINN_KB_PATH"` from the `hopinn_team` repository when that script is available. If it is unavailable, run equivalent checks for frontmatter, allowed statuses, duplicate IDs, wikilinks, conflict copies, and likely secrets.
7. Report changed files, snapshot path, archive path, lint result, and remaining risks.

If a post-publish check fails, stop and offer rollback using the snapshot. Do not keep editing blindly.

## Gardening

When asked to audit or garden the base:

1. Search for documents without `id`, `type`, `domain`, `status`, `owner`, `updated`, or `confidentiality`.
2. Find likely duplicates, stale `draft` and `working_artifact` pages, broken links, and missing external source summaries.
3. Run the bundled lint and review its structural `WARN` and `INFO` findings.
4. Check empty folders, folders with 1-2 materials, folders with 3-4 materials that may need the one-project exception, single-child chains, and nesting deeper than one thematic level.
5. For a parent with at least 10 meaningful files, consider whether grouping would help, but do not treat a flat folder as a defect. For a thematic folder with at least 5 similar materials, do not require further splitting.
6. Record why any project, technical, permission, archive, media, or data-bundle exception is retained when it would otherwise look excessive.
7. Review `OPEN_QUESTIONS.md` for parked or old questions.
8. Prepare a report in `00_Система_знаний/GARDENER_REPORTS.md` with candidates and recommended actions.
9. Suggest safe fixes, but never move or delete files automatically; apply them only after confirmation and a snapshot.

## Improvement Backlog

Use this section when the administrator asks to record, review, groom, or apply improvements from `00_Система_знаний/IMPROVEMENTS.md`.

Allowed:

- add confirmed improvement entries to the canonical backlog;
- group repeated issues into themes;
- propose changes to KB structure, templates, skills, Obsidian setup, package workflow, or integrations;
- mark entries as `accepted`, `in_progress`, `done`, `wont_do`, or `superseded`;
- open follow-up publication packages when an improvement needs wider review.

Workflow:

1. Read `00_Система_знаний/IMPROVEMENTS.md`, `PUBLICATION_LOG.md`, and recent `GARDENER_REPORTS.md`.
2. Group entries by component:
   - `kb-content`;
   - `kb-process`;
   - `hopinn-kb`;
   - `hopinn-kb-admin`;
   - `obsidian`;
   - `google-drive`;
   - `integrations`;
   - `other`.
3. Separate bugs from improvements:
   - bug = something failed, misled the agent, broke a link, lost context, or caused avoidable manual work;
   - improvement = a better rule, template, trigger, automation, or documentation pattern.
4. For each entry, decide the next action:
   - fix now;
   - create a package;
   - update a skill;
   - add an open question;
   - leave for later;
   - reject with reason.
5. Before editing canonical files or skill files, show a concise diff plan and ask for explicit confirmation unless the administrator has already explicitly requested the change.
6. After changes, update `IMPROVEMENTS.md`, related logs, `PUBLICATION_LOG.md`, and `GARDENER_REPORTS.md`.
