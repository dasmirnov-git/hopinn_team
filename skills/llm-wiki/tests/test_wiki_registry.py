from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "wiki_registry.py"
RUN_ROOT = Path("/private/tmp") / f"llm-wiki-registry-tests-{os.getpid()}-{time.time_ns()}"
RUN_ROOT.mkdir(parents=True, exist_ok=False)

spec = importlib.util.spec_from_file_location("wiki_registry", SCRIPT)
assert spec and spec.loader
wiki_registry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wiki_registry)


def make_wiki(path: Path) -> Path:
    for directory in ("raw", "entities", "concepts", "comparisons", "queries"):
        (path / directory).mkdir(parents=True, exist_ok=True)
    (path / "purpose.md").write_text("# Wiki Purpose\n\n## Goal\n\nTest goal.\n", encoding="utf-8")
    (path / "SCHEMA.md").write_text("# Wiki Schema\n", encoding="utf-8")
    (path / "index.md").write_text("# Wiki Index\n", encoding="utf-8")
    (path / "log.md").write_text("# Wiki Log\n", encoding="utf-8")
    return path.resolve()


def run_cli(registry: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--registry", str(registry), "--json", *args],
        text=True,
        capture_output=True,
        check=False,
    )


class RegistryUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = RUN_ROOT / self._testMethodName
        self.root.mkdir(parents=True, exist_ok=False)
        self.registry = self.root / "state" / "registry.yaml"

    def test_missing_registry_is_lazy_empty(self) -> None:
        result = run_cli(self.registry, "list")
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertEqual(json.loads(result.stdout)["wikis"], [])
        self.assertFalse(self.registry.exists())

    def test_registry_environment_and_global_option_order(self) -> None:
        env_registry = self.root / "env" / "registry.yaml"
        env = os.environ.copy()
        env["LLM_WIKI_REGISTRY"] = str(env_registry)
        env["WIKI_PATH"] = str(self.root / "must-be-ignored")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "list", "--json"],
            text=True,
            capture_output=True,
            check=False,
            env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout)["registry"], str(env_registry))
        self.assertFalse(env_registry.exists())

        explicit = self.root / "explicit" / "registry.yaml"
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "list", "--json", "--registry", str(explicit)],
            text=True,
            capture_output=True,
            check=False,
            env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout)["registry"], str(explicit))

    def test_yaml_round_trip_unicode_and_spaces(self) -> None:
        data = {
            "version": 1,
            "wikis": {
                "avito-auto": {
                    "name": "Авито Авто",
                    "path": "/Users/test/Library/CloudStorage/Dropbox/MyAI/Папка с пробелами/wiki",
                    "description": "Финансирование: дилерские стоки",
                    "aliases": ["авито", "floor finance"],
                    "context_paths": ["/Users/test/Library/CloudStorage/Dropbox/MyAI/Проект с пробелами"],
                }
            },
        }
        encoded = wiki_registry.serialize_registry(data)
        self.assertEqual(wiki_registry.parse_registry_yaml(encoded), data)

    def test_yaml_rejects_tags_unknown_fields_and_duplicate_keys(self) -> None:
        bad_values = [
            "version: 1\nwikis: !!python/object {}\n",
            "version: 1\nwikis:\n  a:\n    name: a\n    path: /tmp/a\n    description: x\n    surprise: y\n",
            "version: 1\nversion: 1\nwikis: {}\n",
            "version: 1\nwikis: {}\n  a:\n    name: a\n    path: /tmp/a\n    description: x\n",
        ]
        for value in bad_values:
            with self.subTest(value=value):
                with self.assertRaises(wiki_registry.RegistryError):
                    wiki_registry.parse_registry_yaml(value)

    def test_register_resolve_update_rebind_unregister(self) -> None:
        wiki_a = make_wiki(self.root / "wiki a")
        context = self.root / "project context"
        context.mkdir()
        result = run_cli(
            self.registry,
            "register",
            "--id",
            "alpha",
            "--name",
            "Alpha Wiki",
            "--path",
            str(wiki_a),
            "--description",
            "Alpha research",
            "--alias",
            "альфа",
            "--context-path",
            str(context),
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertTrue(self.registry.exists())
        self.assertEqual(stat.S_IMODE(self.registry.stat().st_mode), 0o600)

        by_alias = run_cli(self.registry, "resolve", "альфа")
        self.assertEqual(json.loads(by_alias.stdout)["wiki"]["id"], "alpha")
        by_cwd = run_cli(self.registry, "resolve", "--cwd", str(context / "nested"))
        self.assertEqual(json.loads(by_cwd.stdout)["reason"], "cwd")

        updated = run_cli(self.registry, "update", "alpha", "--description", "Updated", "--clear-aliases")
        self.assertEqual(updated.returncode, 0, updated.stdout)
        self.assertEqual(json.loads(updated.stdout)["wiki"]["aliases"], [])

        wiki_b = make_wiki(self.root / "wiki moved")
        rebound = run_cli(self.registry, "rebind", "alpha", "--path", str(wiki_b))
        self.assertEqual(rebound.returncode, 0, rebound.stdout)
        self.assertEqual(json.loads(rebound.stdout)["wiki"]["path"], str(wiki_b))

        refused = run_cli(self.registry, "unregister", "alpha", "--confirm-id", "wrong")
        self.assertEqual(refused.returncode, 2)
        removed = run_cli(self.registry, "unregister", "alpha", "--confirm-id", "alpha")
        self.assertEqual(removed.returncode, 0, removed.stdout)
        self.assertTrue(wiki_b.is_dir())

    def test_duplicate_path_and_alias_are_rejected(self) -> None:
        wiki_a = make_wiki(self.root / "wiki-a")
        wiki_b = make_wiki(self.root / "wiki-b")
        first = run_cli(
            self.registry,
            "register",
            "--id",
            "one",
            "--name",
            "One",
            "--path",
            str(wiki_a),
            "--description",
            "One",
            "--alias",
            "shared",
        )
        self.assertEqual(first.returncode, 0, first.stdout)
        duplicate_path = run_cli(
            self.registry,
            "register",
            "--id",
            "two",
            "--name",
            "Two",
            "--path",
            str(wiki_a),
            "--description",
            "Two",
        )
        self.assertEqual(duplicate_path.returncode, 2)
        duplicate_alias = run_cli(
            self.registry,
            "register",
            "--id",
            "two",
            "--name",
            "Two",
            "--path",
            str(wiki_b),
            "--description",
            "Two",
            "--alias",
            "shared",
        )
        self.assertEqual(duplicate_alias.returncode, 2)

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_symlinked_duplicate_path_is_rejected(self) -> None:
        wiki = make_wiki(self.root / "wiki-real")
        link = self.root / "wiki-link"
        os.symlink(wiki, link)
        first = run_cli(
            self.registry,
            "register",
            "--id",
            "real",
            "--name",
            "Real",
            "--path",
            str(wiki),
            "--description",
            "Real path",
        )
        self.assertEqual(first.returncode, 0, first.stdout)
        duplicate = run_cli(
            self.registry,
            "register",
            "--id",
            "linked",
            "--name",
            "Linked",
            "--path",
            str(link),
            "--description",
            "Symlink path",
        )
        self.assertEqual(duplicate.returncode, 2)

    def test_same_context_path_is_ambiguous(self) -> None:
        context = self.root / "shared-context"
        context.mkdir()
        for wiki_id in ("one", "two"):
            wiki = make_wiki(self.root / f"wiki-{wiki_id}")
            result = run_cli(
                self.registry,
                "register",
                "--id",
                wiki_id,
                "--name",
                wiki_id.title(),
                "--path",
                str(wiki),
                "--description",
                wiki_id,
                "--context-path",
                str(context),
            )
            self.assertEqual(result.returncode, 0, result.stdout)
        resolved = run_cli(self.registry, "resolve", "--cwd", str(context / "nested"))
        payload = json.loads(resolved.stdout)
        self.assertEqual(resolved.returncode, 1)
        self.assertEqual(payload["status"], "ambiguous")
        self.assertEqual({item["id"] for item in payload["candidates"]}, {"one", "two"})

    def test_explicit_context_path_routes_and_conflicting_signals_fail(self) -> None:
        wiki_one = make_wiki(self.root / "wiki-one")
        wiki_two = make_wiki(self.root / "wiki-two")
        context_two = self.root / "project-two"
        context_two.mkdir()
        for wiki_id, wiki, contexts in (
            ("one", wiki_one, []),
            ("two", wiki_two, [context_two]),
        ):
            args = [
                "register",
                "--id",
                wiki_id,
                "--name",
                wiki_id.title(),
                "--path",
                str(wiki),
                "--description",
                f"{wiki_id} description",
            ]
            for context in contexts:
                args.extend(["--context-path", str(context)])
            result = run_cli(self.registry, *args)
            self.assertEqual(result.returncode, 0, result.stdout)

        by_explicit_context = run_cli(self.registry, "resolve", "--path", str(context_two / "nested"))
        context_payload = json.loads(by_explicit_context.stdout)
        self.assertEqual(by_explicit_context.returncode, 0, by_explicit_context.stdout)
        self.assertEqual(context_payload["wiki"]["id"], "two")

        consistent = run_cli(self.registry, "resolve", "two", "--path", str(context_two / "nested"))
        self.assertEqual(consistent.returncode, 0, consistent.stdout)
        self.assertEqual(json.loads(consistent.stdout)["reason"], "selector_and_path")

        conflict = run_cli(self.registry, "resolve", "one", "--path", str(wiki_two))
        conflict_payload = json.loads(conflict.stdout)
        self.assertEqual(conflict.returncode, 2, conflict.stdout)
        self.assertEqual(conflict_payload["status"], "invalid")
        self.assertEqual({item["id"] for item in conflict_payload["candidates"]}, {"one", "two"})

    def test_wiki_and_project_context_paths_must_be_separate(self) -> None:
        project = self.root / "project"
        wiki = make_wiki(project / "wiki")
        result = run_cli(
            self.registry,
            "register",
            "--id",
            "nested",
            "--name",
            "Nested",
            "--path",
            str(wiki),
            "--description",
            "Invalid nested layout",
            "--context-path",
            str(project),
        )
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("overlaps project context path", json.loads(result.stdout)["message"])
        self.assertFalse(self.registry.exists())

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_symlinked_required_marker_is_rejected(self) -> None:
        wiki = self.root / "wiki"
        for directory in ("raw", "entities", "concepts", "comparisons", "queries"):
            (wiki / directory).mkdir(parents=True, exist_ok=True)
        external = self.root / "external-purpose.md"
        external.write_text("# External\n", encoding="utf-8")
        os.symlink(external, wiki / "purpose.md")
        for name in ("SCHEMA.md", "index.md", "log.md"):
            (wiki / name).write_text(f"# {name}\n", encoding="utf-8")
        result = run_cli(
            self.registry,
            "register",
            "--id",
            "unsafe",
            "--name",
            "Unsafe",
            "--path",
            str(wiki),
            "--description",
            "Must be rejected",
        )
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("must not be a symlink", json.loads(result.stdout)["message"])

    def test_corrupt_registry_fails_closed(self) -> None:
        self.registry.parent.mkdir(parents=True)
        original = "version: 1\nwikis: !!python/object {}\n"
        self.registry.write_text(original, encoding="utf-8")
        result = run_cli(self.registry, "list")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "invalid")
        self.assertEqual(self.registry.read_text(encoding="utf-8"), original)

    def test_concurrent_registers_do_not_lose_updates(self) -> None:
        wiki_a = make_wiki(self.root / "wiki-a")
        wiki_b = make_wiki(self.root / "wiki-b")
        commands = []
        for wiki_id, wiki in (("one", wiki_a), ("two", wiki_b)):
            commands.append(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--registry",
                    str(self.registry),
                    "--json",
                    "register",
                    "--id",
                    wiki_id,
                    "--name",
                    wiki_id.title(),
                    "--path",
                    str(wiki),
                    "--description",
                    f"{wiki_id} description",
                ]
            )
        processes = [subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for command in commands]
        results = [process.communicate(timeout=15) + (process.returncode,) for process in processes]
        self.assertEqual([item[2] for item in results], [0, 0], results)
        listed = json.loads(run_cli(self.registry, "list").stdout)
        self.assertEqual({item["id"] for item in listed["wikis"]}, {"one", "two"})

    def test_atomic_replace_failure_preserves_original_registry(self) -> None:
        self.registry.parent.mkdir(parents=True)
        original = wiki_registry.serialize_registry(wiki_registry.empty_registry())
        self.registry.write_text(original, encoding="utf-8")
        replacement = {
            "version": 1,
            "wikis": {
                "candidate": {
                    "name": "Candidate",
                    "path": str(self.root / "candidate"),
                    "description": "Must not replace the original on failure",
                    "aliases": [],
                    "context_paths": [],
                }
            },
        }
        with mock.patch.object(wiki_registry.os, "replace", side_effect=OSError("simulated replace failure")):
            with self.assertRaises(OSError):
                wiki_registry.atomic_write_registry(self.registry, replacement)
        self.assertEqual(self.registry.read_text(encoding="utf-8"), original)
        self.assertEqual(list(self.registry.parent.glob(f".{self.registry.name}.*")), [])

    def test_stale_lock_is_recovered_conservatively(self) -> None:
        wiki = make_wiki(self.root / "wiki")
        lock = Path(str(self.registry) + ".lock")
        lock.mkdir(parents=True)
        (lock / "owner.json").write_text(
            json.dumps({"pid": 99999999, "host": os.uname().nodename, "created": 1}),
            encoding="utf-8",
        )
        result = run_cli(
            self.registry,
            "register",
            "--id",
            "recovered",
            "--name",
            "Recovered",
            "--path",
            str(wiki),
            "--description",
            "Recovered after stale lock",
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertFalse(lock.exists())

    def test_doctor_reports_missing_path_without_mutation(self) -> None:
        self.registry.parent.mkdir(parents=True)
        text = (
            'version: 1\nwikis:\n  missing:\n    name: "Missing"\n'
            f'    path: {json.dumps(str(self.root / "not-there"))}\n'
            '    description: "Unavailable"\n'
        )
        self.registry.write_text(text, encoding="utf-8")
        before = self.registry.read_bytes()
        result = run_cli(self.registry, "doctor")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["status"], "issues")
        self.assertEqual(self.registry.read_bytes(), before)

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_doctor_reports_marker_replaced_by_symlink_after_registration(self) -> None:
        wiki = make_wiki(self.root / "wiki")
        registered = run_cli(
            self.registry,
            "register",
            "--id",
            "changed",
            "--name",
            "Changed",
            "--path",
            str(wiki),
            "--description",
            "Marker will change after registration",
        )
        self.assertEqual(registered.returncode, 0, registered.stdout)
        purpose = wiki / "purpose.md"
        preserved = wiki / "purpose-original.md"
        purpose.rename(preserved)
        os.symlink(preserved, purpose)
        result = run_cli(self.registry, "doctor")
        payload = json.loads(result.stdout)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(payload["status"], "issues")
        self.assertIn("missing or unsafe required marker: purpose.md", payload["findings"][0]["message"])


if __name__ == "__main__":
    print(f"Retained test artifacts: {RUN_ROOT}")
    unittest.main(verbosity=2)
