---
name: hopinn-kb-admin
description: >
  Use only for the Hopinn knowledge base administrator when reviewing and
  publishing packages from Hopinn_ai_kb/90_Входящие. Supports queue review,
  package validation, duplicate and conflict checks, canonical diff preparation,
  creating pre-publication snapshots, updating canonical Markdown files, updating
  indexes and logs, archiving processed packages, and post-publish checks. Use
  when the user asks to review inbox packages, publish a Hopinn KB package, run
  admin review, update the canonical Hopinn knowledge base, or garden the Hopinn
  KB. This skill must ask for explicit confirmation before changing canonical
  files.
---

# Hopinn KB Admin

## Boundaries

This is the administrator skill for the v1 Hopinn knowledge base workflow.

Allowed:

- read all canonical knowledge base files;
- review packages in `90_Входящие`;
- prepare a diff for publication;
- create snapshots before publication;
- update canonical files only after explicit administrator confirmation;
- update indexes, logs, publication log, and archive status;
- prepare backup instructions if an external Git repository is configured.

Not allowed:

- publish without explicit confirmation;
- delete files without explicit confirmation;
- treat `90_Входящие` as canonical knowledge;
- bypass Google Drive or filesystem permissions;
- hide conflicts or sensitive-data risks;
- push to backup Git automatically unless the administrator explicitly asks.

## Setup

1. Find `Hopinn_ai_kb` using `HOPINN_KB_PATH`, a saved local setting, common Google Drive locations, or an explicit user-provided path.
2. Verify:
   - `00_INDEX.md`;
   - `00_Система_знаний/SCHEMA.md`;
   - `00_Система_знаний/PUBLISHING.md`;
   - `00_Система_знаний/PUBLICATION_LOG.md`;
   - `90_Входящие`;
   - `99_Архив/Публикации`;
   - `99_Архив/Снимки`.
3. Check write access to canonical files only if the administrator asks to publish.
4. Warn if Google Drive sync appears incomplete or if conflict copies are present.

## Queue Review

When asked to review inbox:

1. List package folders under `90_Входящие`.
2. For each package, read `PACKAGE.md`.
3. Show status, author, created date, domain, target files, and obvious blockers.
4. Sort by creation date unless the administrator requests another order.

Do not read `proposed/` files as canonical context. Compare them against canonical files.

## Package Validation

For the selected package:

1. Validate `PACKAGE.md` frontmatter and required sections.
2. Check that proposed files exist and are readable.
3. Check local sources and external links.
4. Look for secrets, tokens, passwords, bank access, passport data, and closed personal data.
5. Check Markdown and YAML frontmatter of proposed canonical files.
6. Verify target domains and status values against `00_Система_знаний/KNOWLEDGE_STATUS.md`.
7. Check if proposed changes require a decision file.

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
5. Ask the administrator to choose:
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

1. Create new canonical files from the administrator context, not by blindly moving user-owned files when Google Drive ownership matters.
2. Update existing canonical files.
3. Update relevant `00_CONTEXT.md`, `INDEX.md`, `LOG.md`, and `EXTERNAL_LINKS.md`.
4. Update `00_Система_знаний/PUBLICATION_LOG.md`.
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
6. Report changed files, snapshot path, archive path, and remaining risks.

If a post-publish check fails, stop and offer rollback using the snapshot. Do not keep editing blindly.

## Gardening

When asked to audit or garden the base:

1. Search for documents without `id`, `type`, `domain`, `status`, `owner`, `updated`, or `confidentiality`.
2. Find likely duplicates, stale `draft` and `working_artifact` pages, broken links, and missing external source summaries.
3. Review `OPEN_QUESTIONS.md` for parked or old questions.
4. Prepare a report in `00_Система_знаний/GARDENER_REPORTS.md`.
5. Suggest safe fixes, but apply them only after confirmation.
