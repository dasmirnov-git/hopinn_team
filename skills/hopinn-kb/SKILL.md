---
name: hopinn-kb
description: >
  Use for team members working with the Hopinn knowledge base on Google Drive:
  first-time setup, finding the local Hopinn_ai_kb folder, checking offline file
  access, loading relevant canonical context into a local task, preparing a
  finished work result as a publication package, running preflight checks, and
  submitting the package to 90_Входящие. Also helps users set up, check, and
  troubleshoot Obsidian for Hopinn_ai_kb with a personal Obsidian profile
  folder. Use proactively, even without an explicit user request, when the task
  is clearly related to Hopinn, Hop-in, HopInn, Secret Hotels, secrethotels.ru,
  Hopinn_ai_kb, Hopinn_docs, blind booking, opaque booking, the Hopinn pilot,
  TravelLine hotel integration, or other project work. Also use when the user
  says to use Hopinn knowledge base context, connect Hopinn KB, save a result to
  the Hopinn knowledge base, prepare a publication package, set up Obsidian,
  check Obsidian, or fix Obsidian access. This skill must not modify canonical
  knowledge base files directly.
---

# Hopinn KB

## Boundaries

This is the user skill for the v1 Hopinn knowledge base workflow.

Allowed:

- find and validate the local `Hopinn_ai_kb` folder;
- save a verified local `Hopinn_ai_kb` path in the user-local config after explicit user confirmation;
- read canonical context files;
- help the user set up and check Obsidian;
- prepare publication proposals;
- write only to `90_Входящие`;
- ask the user before creating or changing a package.

Not allowed:

- edit canonical files outside `90_Входящие`;
- use `90_Входящие` as verified context;
- bypass Google Drive or filesystem permissions;
- store secrets, tokens, passwords, bank access, passport data, or closed personal data;
- silently edit shell profile files or global environment variables;
- silently change Obsidian settings.

## Proactive Use

If a task appears related to Hopinn, Hop-in, HopInn, Secret Hotels, `secrethotels.ru`, blind booking, opaque booking, TravelLine integration, the pilot, prototypes, market sizing, investors, hotels, or any other project-specific Hopinn work, use this skill automatically before answering or acting.

Default behavior:

1. Find and validate `Hopinn_ai_kb`.
2. Read `00_INDEX.md`.
3. Load the relevant canonical context files for the task.
4. Tell the user which context files were used.
5. Continue the task using the loaded context.

If the base cannot be found or read, say so directly and continue only with a clear caveat.

Automatic context loading does not grant permission to edit canonical files. Canonical changes still go through `90_Входящие` and administrator publication.

## User Identity

For publication packages and improvement notes, use the user's display name, not a generic label. If the display name is unknown, ask once before creating a package.

Use this format in package metadata and proposed log entries:

- `author: Дмитрий С.`
- `Автор / инициатор: Дмитрий С.; внесено Codex`

## Setup

Use `~/.codex/hopinn-kb/config.json` as the user-local config. It stores the verified local KB path so future runs can reuse it instead of searching Google Drive every time. The config must include a short human-readable `purpose` field explaining why it exists.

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
    "90_Входящие/README.md"
  ]
}
```

1. Find the local knowledge base path in this order:
   - `HOPINN_KB_PATH`;
   - `kb_path` from `~/.codex/hopinn-kb/config.json`;
   - another previously saved user-local setting if the agent environment provides one;
   - common Google Drive locations containing `Hopinn_ai_kb`;
   - ask the user for the path.
2. Treat `HOPINN_KB_PATH` as an explicit override. If it is set and points to a valid base, use it even when the config contains another path.
3. Verify that these files or folders exist:
   - `00_INDEX.md`;
   - `00_Система_знаний/SCHEMA.md`;
   - `00_Система_знаний/PUBLISHING.md`;
   - `90_Входящие/README.md`.
4. If the path was found outside the config, show it to the user and ask whether to save it in `~/.codex/hopinn-kb/config.json` for future runs. Save only after explicit confirmation.
5. If the config path is missing or invalid, find the base again and offer to update the config after validation.
6. Check that canonical files are readable.
7. Check that a package can be created in `90_Входящие`. If testing write access, create a tiny diagnostic file only with user confirmation and remove it only with user confirmation.
8. If the user uses Obsidian, check that `.obsidian-<login>` exists. If it does not, tell the user to ask the administrator to create a personal profile.

Do not edit `.zshrc`, `.zprofile`, `.bashrc`, launchctl environment, or other shell/global settings unless the user explicitly asks for that exact change. Prefer the user-local config because GUI apps may not inherit shell environment variables.

Report setup results briefly: path, path source (`HOPINN_KB_PATH`, config, search, or user-provided), config saved/updated/not saved, read access, inbox write access, Obsidian profile status, and any blocker.

## Obsidian Setup And Check

Trigger examples:

- «Настрой Obsidian для базы Hopinn».
- «Проверь Obsidian».
- «Почему Obsidian не видит базу Hopinn?»
- «Проверь, правильно ли у меня настроен vault».

Workflow:

1. Find `Hopinn_ai_kb` using the normal setup flow.
2. Check that Obsidian is installed if the local OS allows it:
   - macOS common path: `/Applications/Obsidian.app`;
   - otherwise ask the user to confirm installation.
3. Check that the user has a personal config folder:
   - expected format: `.obsidian-<login>`;
   - for unknown login, ask the user what folder name the administrator assigned.
4. If local Obsidian app config is readable, check whether `Hopinn_ai_kb` is registered as a vault.
5. Ask the user to verify **Settings → Files and links → Override config folder** equals the personal config folder. Do not assume UI state unless it is visible in local files.
6. Check the personal profile files:
   - `app.json`;
   - `appearance.json`;
   - `core-plugins.json`;
   - `graph.json`;
   - `templates.json`;
   - `workspace.json` if the vault has already been opened.
7. Check whether a shared `.obsidian` folder exists in the vault. If it exists:
   - explain that it is usually created before switching to a personal profile;
   - do not delete it;
   - ask the user to contact the administrator or use `hopinn-kb-admin`.
8. Check graph/search exclusions if `graph.json` is readable. It should exclude:
   - `90_Входящие`;
   - `99_Архив/Публикации`;
   - `.obsidian-template`;
   - other personal `.obsidian-*` folders when practical.

Report status as:

```text
Obsidian check:
- Vault path: ...
- Registered in Obsidian: yes/no/unknown
- Personal profile: ok/missing
- Override config folder: user-confirmed/needs-check/unknown
- Shared .obsidian folder: absent/present
- Graph exclusions: ok/needs-check
- Next step: one concrete action
```

Do not launch GUI apps, edit Obsidian settings, remove `.obsidian`, or write diagnostic files unless the user explicitly asks and the environment permits it.

## Reading Context

When the user asks to use Hopinn context:

1. Read `00_INDEX.md`.
2. Choose relevant directions from the task.
3. Read each relevant `00_CONTEXT.md`, `INDEX.md`, and only the linked files needed for the task.
4. Prefer files with `status: current`.
5. Use `draft`, `working_artifact`, and `discussion` only with an explicit caveat.
6. Ignore:
   - `90_Входящие`;
   - `99_Архив/Публикации`;
   - `.obsidian-*`;
   - technical cache files.
7. Tell the user which context files were used.

If context is missing, stale, contradictory, or blocked by permissions, say so directly. Do not invent project facts.

## Improvement Notes

During Hopinn work, watch for reusable improvements:

- the skill missed relevant context;
- setup or Obsidian instructions were confusing;
- the base had stale, missing, duplicated, or contradictory content;
- a workflow required manual steps that should become a skill instruction;
- a recurring bug or friction appeared in Google Drive, Obsidian, package publication, integrations, or AI usage.

When this happens:

1. Mention the improvement briefly at the end of the work.
2. If the user agrees, create a package in `90_Входящие` proposing an update to `00_Система_знаний/IMPROVEMENTS.md` or to the relevant skill.
3. Do not edit `IMPROVEMENTS.md` directly.

Suggested improvement entry fields:

- id;
- date;
- reporter;
- component;
- severity;
- status;
- what happened;
- impact;
- proposed next action;
- linked files or task.

## Choosing Canonical Paths

When proposing target files for a package, read `00_Система_знаний/SCHEMA.md` and keep the base flat by default:

- put content files directly in the relevant direction while the direction is small;
- do not pre-create `Источники`, `Решения`, `Результаты`, `Спецификации`, or other folders for possible future use;
- a thematic folder is permitted, but not required, when it can immediately group at least 5 materials of one stable kind or topic;
- a thematic folder is also permitted, but not required, when its parent contains at least 10 meaningful files and grouping improves scanning;
- a folder for one project is permitted from 3 related materials;
- publication packages, snapshots, personal Obsidian profiles, self-contained skills or code bundles, permission boundaries, and large media or data bundles may use their own necessary structure;
- prefer no more than one thematic level below a direction and use a subject name instead of a vague lifecycle chain such as `Результаты/Спецификации`;
- do not propose empty folders, single-item folder chains, or folders created only "for later".

The numbers above allow a folder; they do not require one. If classification is uncertain, propose the direction root and flag the path for administrator review.

## Preparing a Package

Trigger examples:

- «Сохрани результат в базу знаний Hopinn».
- «Подготовь публикацию в Hopinn KB».
- «Передай этот итог во входящие базы».

Workflow:

1. Summarize what changed and why it should be saved.
2. Identify the target domain and likely canonical files using the canonical path rules above.
3. Check for duplicates and contradictions in the relevant canonical context.
4. Decide whether the material should be `draft`, `working_artifact`, `discussion`, or `current`.
5. Collect sources and external links. A bare Google Docs link is not enough; add a short summary, owner, access level, and last checked date.
6. Run preflight.
7. Show the user the proposed package summary and risks.
8. Create the package only after explicit confirmation.

Package folder name:

```text
YYYY-MM-DD_HHMM_author_short-topic
```

Minimum structure:

```text
90_Входящие/
└── 2026-07-07_2340_author_topic/
    ├── PACKAGE.md
    ├── proposed/
    └── sources/
```

`PACKAGE.md` must include:

```markdown
---
id: PUB-20260707-2340-author-topic
status: proposed
author: author
created: 2026-07-07T23:40:00+03:00
domain: product
---

# Предложение на публикацию

## Зачем сохраняем

## Краткий результат

## Какие канонические страницы предлагается изменить

## Новые файлы

## Источники и внешние ссылки

## Возможные противоречия и риски

## Открытые вопросы для обсуждения

## Проверка чувствительных данных

## Предлагаемая запись в LOG.md
```

## Preflight

Hard stops:

- secrets, API keys, passwords, tokens, bank access, passport data, or closed personal data;
- no right to store or share the material;
- unreadable or missing source for an important claim;
- broken Markdown or YAML in proposed files;
- attempt to edit canonical files directly;
- unexplained replacement or deletion of current canonical knowledge.

Soft risks:

- likely duplicate;
- weak source;
- contradiction with current context;
- `current` status for an unverified hypothesis;
- impact on legal, finance, brand, architecture, or investor materials.

For soft risks, offer three choices:

1. refine before submitting;
2. submit with a lower status, such as `draft`, `working_artifact`, or `discussion`;
3. submit the useful part and add an open question proposal.

## Submission

After confirmation:

1. Create the package folder under `90_Входящие`.
2. Write `PACKAGE.md`.
3. Add proposed files under `proposed/`.
4. Add allowed local sources under `sources/`.
5. Re-read the created files and verify they are complete.
6. Tell the user the package path and any remaining risks.

Do not mark the package as published. Only the administrator skill publishes canonical changes.
