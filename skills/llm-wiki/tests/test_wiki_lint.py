from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "wiki_lint.py"
RUN_ROOT = Path("/private/tmp") / f"llm-wiki-lint-tests-{os.getpid()}-{time.time_ns()}"
RUN_ROOT.mkdir(parents=True, exist_ok=False)


def write_page(path: Path, title: str, page_type: str, link: str) -> None:
    path.write_text(
        "---\n"
        f'title: "{title}"\n'
        'created: "2026-07-18"\n'
        'updated: "2026-07-18"\n'
        f'type: "{page_type}"\n'
        'tags: ["test"]\n'
        'sources: ["raw/articles/source.md"]\n'
        'confidence: "high"\n'
        "---\n"
        f"# {title}\n\nLinks to [[{link}]].\n",
        encoding="utf-8",
    )


def make_valid_wiki(path: Path) -> Path:
    for directory in ("raw/articles", "raw/papers", "raw/transcripts", "raw/assets", "entities", "concepts", "comparisons", "queries"):
        (path / directory).mkdir(parents=True, exist_ok=True)
    (path / "purpose.md").write_text(
        "# Wiki Purpose\n\n"
        "## Goal\n\nSupport a concrete test decision.\n\n"
        "## Key Questions\n\n1. What is supported?\n\n"
        "## Scope\n\n### In scope\n\n- Test facts.\n\n### Out of scope\n\n- Production facts.\n\n"
        "## Working Thesis\n\nThe structure is valid.\n\n"
        "## Success Criteria\n\n- Structural lint passes.\n",
        encoding="utf-8",
    )
    (path / "SCHEMA.md").write_text(
        "# Wiki Schema\n\n## Tag taxonomy\n\n- test\n",
        encoding="utf-8",
    )
    body = b"# Raw source\n\nStable body.\n"
    digest = hashlib.sha256(body).hexdigest()
    raw = (
        "---\n"
        'source_path: "/tmp/source.txt"\n'
        'source_url: ""\n'
        'ingested: "2026-07-18"\n'
        f'sha256: "{digest}"\n'
        "---\n"
    ).encode("utf-8") + body
    (path / "raw/articles/source.md").write_bytes(raw)
    write_page(path / "entities/alpha.md", "Alpha", "entity", "beta")
    write_page(path / "concepts/beta.md", "Beta", "concept", "alpha")
    (path / "index.md").write_text(
        "# Wiki Index\n\n> Last updated: 2026-07-18 | Total pages: 2\n\n"
        "## Entities\n\n- [[alpha]] — Alpha.\n\n"
        "## Concepts\n\n- [[beta]] — Beta.\n\n"
        "## Comparisons\n\n## Queries\n",
        encoding="utf-8",
    )
    (path / "log.md").write_text("# Wiki Log\n\n## [2026-07-18] create | Test wiki\n", encoding="utf-8")
    return path.resolve()


def run_lint(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root), "--json"],
        text=True,
        capture_output=True,
        check=False,
    )


class WikiLintTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = RUN_ROOT / self._testMethodName
        self.root.mkdir(parents=True, exist_ok=False)

    def test_valid_wiki_is_clean(self) -> None:
        wiki = make_valid_wiki(self.root / "wiki")
        result = run_lint(wiki)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertEqual(json.loads(result.stdout)["status"], "clean")

    def test_broken_link_unknown_tag_orphan_and_index_gap(self) -> None:
        wiki = make_valid_wiki(self.root / "wiki")
        (wiki / "entities/alpha.md").write_text(
            (wiki / "entities/alpha.md").read_text(encoding="utf-8")
            .replace('tags: ["test"]', 'tags: ["unknown"]')
            .replace("[[beta]]", "[[missing]]"),
            encoding="utf-8",
        )
        (wiki / "index.md").write_text(
            (wiki / "index.md").read_text(encoding="utf-8").replace("- [[beta]] — Beta.\n", ""),
            encoding="utf-8",
        )
        payload = json.loads(run_lint(wiki).stdout)
        codes = {item["code"] for item in payload["findings"]}
        self.assertTrue({"wikilink-broken", "tag-not-in-taxonomy", "page-orphan", "index-page-missing"} <= codes)

    def test_raw_hash_drift_is_error(self) -> None:
        wiki = make_valid_wiki(self.root / "wiki")
        raw = wiki / "raw/articles/source.md"
        raw.write_bytes(raw.read_bytes() + b"changed\n")
        payload = json.loads(run_lint(wiki).stdout)
        self.assertIn("raw-hash-drift", {item["code"] for item in payload["findings"]})

    def test_binary_snapshot_sidecar_hashes_the_binary(self) -> None:
        wiki = make_valid_wiki(self.root / "wiki")
        binary = wiki / "raw/papers/report.pdf"
        binary_bytes = b"%PDF-test-binary\x00\x01"
        binary.write_bytes(binary_bytes)
        binary_digest = hashlib.sha256(binary_bytes).hexdigest()
        sidecar_body = "# Extracted report\n\nTest extraction.\n"
        body_digest = hashlib.sha256(sidecar_body.encode("utf-8")).hexdigest()
        sidecar = wiki / "raw/papers/report.pdf.md"
        sidecar.write_text(
            "---\n"
            'source_path: "/tmp/report.pdf"\n'
            'source_url: ""\n'
            'ingested: "2026-07-18"\n'
            'snapshot_file: "report.pdf"\n'
            f'snapshot_sha256: "{binary_digest}"\n'
            f'sha256: "{body_digest}"\n'
            "---\n"
            + sidecar_body,
            encoding="utf-8",
        )
        clean = run_lint(wiki)
        self.assertEqual(clean.returncode, 0, clean.stdout)
        binary.write_bytes(binary_bytes + b"drift")
        drift_codes = {item["code"] for item in json.loads(run_lint(wiki).stdout)["findings"]}
        self.assertIn("raw-snapshot-hash-drift", drift_codes)
        binary.write_bytes(binary_bytes)
        sidecar.write_text(sidecar.read_text(encoding="utf-8") + "sidecar drift\n", encoding="utf-8")
        body_drift_codes = {item["code"] for item in json.loads(run_lint(wiki).stdout)["findings"]}
        self.assertIn("raw-hash-drift", body_drift_codes)

    def test_duplicate_index_entry_is_reported(self) -> None:
        wiki = make_valid_wiki(self.root / "wiki")
        index = wiki / "index.md"
        index.write_text(
            index.read_text(encoding="utf-8").replace("- [[alpha]] — Alpha.\n", "- [[alpha]] — Alpha.\n- [[alpha]] — Duplicate.\n"),
            encoding="utf-8",
        )
        codes = {item["code"] for item in json.loads(run_lint(wiki).stdout)["findings"]}
        self.assertIn("index-page-duplicate", codes)

    def test_invalid_dates_titles_filenames_and_raw_metadata_are_reported(self) -> None:
        wiki = make_valid_wiki(self.root / "wiki")
        alpha = wiki / "entities/alpha.md"
        alpha.write_text(
            alpha.read_text(encoding="utf-8")
            .replace('title: "Alpha"', 'title: ""')
            .replace('created: "2026-07-18"', 'created: "2026-99-99"'),
            encoding="utf-8",
        )
        (wiki / "concepts/Bad Name.md").write_text(
            (wiki / "concepts/beta.md").read_text(encoding="utf-8").replace('title: "Beta"', 'title: "Bad Name"'),
            encoding="utf-8",
        )
        body = b"Metadata is incomplete.\n"
        digest = hashlib.sha256(body).hexdigest()
        (wiki / "raw/articles/incomplete.md").write_bytes(
            f'---\nsha256: "{digest}"\n---\n'.encode("utf-8") + body
        )
        codes = {item["code"] for item in json.loads(run_lint(wiki).stdout)["findings"]}
        self.assertTrue(
            {"title-invalid", "date-invalid", "filename-not-kebab-case", "raw-frontmatter-fields-missing"} <= codes
        )

    def test_malformed_quoted_frontmatter_is_rejected(self) -> None:
        wiki = make_valid_wiki(self.root / "wiki")
        alpha = wiki / "entities/alpha.md"
        alpha.write_text(
            alpha.read_text(encoding="utf-8").replace('title: "Alpha"', 'title: "Alpha'),
            encoding="utf-8",
        )
        codes = {item["code"] for item in json.loads(run_lint(wiki).stdout)["findings"]}
        self.assertIn("frontmatter-invalid", codes)

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_external_sources_wikilinks_and_internal_symlinks_are_rejected(self) -> None:
        wiki = make_valid_wiki(self.root / "wiki")
        alpha = wiki / "entities/alpha.md"
        alpha.write_text(
            alpha.read_text(encoding="utf-8")
            .replace('sources: ["raw/articles/source.md"]', 'sources: ["../other-wiki/raw/source.md"]')
            .replace("[[beta]]", "[[../other-wiki/concepts/beta]]"),
            encoding="utf-8",
        )
        external = self.root / "external.md"
        external.write_text("secret external content\n", encoding="utf-8")
        os.symlink(external, wiki / "concepts/escape.md")
        codes = {item["code"] for item in json.loads(run_lint(wiki).stdout)["findings"]}
        self.assertTrue({"source-outside-raw", "wikilink-outside-root", "internal-symlink"} <= codes)

    def test_incomplete_purpose_is_reported(self) -> None:
        wiki = make_valid_wiki(self.root / "wiki")
        (wiki / "purpose.md").write_text(
            "# Wiki Purpose\n\n## Goal\n\n[Replace with goal]\n",
            encoding="utf-8",
        )
        payload = json.loads(run_lint(wiki).stdout)
        codes = {item["code"] for item in payload["findings"]}
        self.assertIn("purpose-heading-missing", codes)
        self.assertIn("purpose-section-empty", codes)

    def test_missing_markers_are_findings(self) -> None:
        (self.root / "raw").mkdir()
        result = run_lint(self.root)
        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertIn("required-file-missing", {item["code"] for item in payload["findings"]})

    def test_missing_root_is_invalid(self) -> None:
        result = run_lint(self.root / "does-not-exist")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "invalid")


if __name__ == "__main__":
    print(f"Retained test artifacts: {RUN_ROOT}")
    unittest.main(verbosity=2)
