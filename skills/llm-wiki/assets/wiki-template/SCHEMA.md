# Wiki Schema

## Domain

[Describe the domain in one precise paragraph.]

## Directory and page types

| Type | Directory | Use |
|---|---|---|
| entity | `entities/` | People, organizations, products, places, or other named subjects |
| concept | `concepts/` | Ideas, methods, themes, or topics |
| comparison | `comparisons/` | Side-by-side analysis with explicit dimensions |
| query | `queries/` | Confirmed, high-value answers worth preserving |

## Filenames

- Use lowercase kebab-case Markdown filenames.
- Keep one canonical page per subject.
- Search existing pages before creating another.

## Required frontmatter

```yaml
---
title: "Page title"
created: "YYYY-MM-DD"
updated: "YYYY-MM-DD"
type: "entity | concept | comparison | query"
tags: ["approved-tag"]
sources: ["raw/path/source.md"]
---
```

Optional quality fields: `confidence: high | medium | low`, `contested: true | false`, and `contradictions: ["page-slug"]`.

## Tag taxonomy

- [Replace with 10–20 stable domain tags before ingesting sources.]

Use only approved tags. Add a new tag here before using it on a page.

## Page thresholds

- Create a page when a subject is central to one source or materially appears in multiple sources.
- Merge passing mentions into an existing page.
- Split a page above roughly 200 lines when a coherent subtopic exists.

## Links and provenance

- Use `[[wikilinks]]` for maintained wiki pages.
- Prefer at least two meaningful outbound links when suitable related pages exist.
- Cite relative paths inside `raw/` for factual claims. Never cite an absolute path, `..` traversal, URL, or symlink as a maintained page source.
- Preserve dated conflicting claims instead of silently overwriting them.

## Update policy

1. Compare source dates and provenance.
2. Update facts supported by newer or stronger evidence.
3. Record genuine conflicts and lower confidence when unresolved.
4. Update `index.md` only after page writes validate.
5. Append `log.md` only for successful mutating operations or explicitly filed query results.
