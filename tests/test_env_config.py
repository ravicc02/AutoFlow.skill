import tempfile
import unittest
from pathlib import Path
import sys


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from env_config import env_report, load_skill_env, parse_env_file, resolve_env_file  # noqa: E402


class EnvConfigTests(unittest.TestCase):
    def test_old_prompt_service_is_ignored_even_in_existing_env_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".env").write_text(
                "BASEURL=https://images.example.test\nAPIKEY=test-key\nEXTRA=kept\n"
                "VALIDATOR_APIKEY:old-secret\nVALIDATOR_MODEL=old-model\n", encoding="utf-8",
            )
            report = env_report(root, environ={})
            self.assertEqual(set(load_skill_env(root, environ={})), {"BASEURL", "APIKEY", "EXTRA"})
        self.assertTrue(report["image"]["configured"])
        self.assertEqual(report["configured_fields"], ["APIKEY", "BASEURL", "EXTRA"])
        self.assertNotIn("validator", report)

    def test_parses_canonical_and_legacy_lines_without_exposing_secrets(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".env"
            path.write_text(
                "BASEURL=https://images.example.test\n"
                "APIKEY=secret-value\n"
                "IMAGE_MODEL:gpt-image-2.5\n"
                "IMAGE_DEFAULT_RESOLUTION=1024x1024\n",
                encoding="utf-8",
            )
            values = parse_env_file(path)
            report = env_report(Path(temp), environ={})

        self.assertEqual(values["IMAGE_MODEL"], "gpt-image-2.5")
        self.assertTrue(report["image"]["configured"])
        self.assertEqual(report["image"]["model"], "gpt-image-2.5")
        self.assertNotIn("secret-value", repr(report))
        self.assertFalse(report["secrets_exposed"])

    def _layout(self, temp):
        parent = Path(temp)
        root = parent / "autoflow"
        root.mkdir()
        private = parent / "_autoflow_private"
        private.mkdir()
        return root, private / ".env", root / ".env"

    def test_explicit_env_file_wins_over_private_and_legacy(self):
        with tempfile.TemporaryDirectory() as temp:
            root, private_env, legacy_env = self._layout(temp)
            explicit = Path(temp) / "elsewhere" / "custom.env"
            explicit.parent.mkdir()
            explicit.write_text("BASEURL=https://explicit.example.test\nAPIKEY=explicit-secret\n", encoding="utf-8")
            private_env.write_text("BASEURL=https://private.example.test\nAPIKEY=private-secret\n", encoding="utf-8")
            legacy_env.write_text("BASEURL=https://legacy.example.test\nAPIKEY=legacy-secret\n", encoding="utf-8")
            environ = {"AUTOFLOW_ENV_FILE": str(explicit)}
            values = load_skill_env(root, environ=environ)
            report = env_report(root, environ=environ)
        self.assertEqual(values["BASEURL"], "https://explicit.example.test")
        self.assertEqual(report["env_file"], str(explicit.resolve()))
        self.assertEqual(report["env_source"], "AUTOFLOW_ENV_FILE")
        self.assertTrue(report["env_file_exists"])
        self.assertNotIn("explicit-secret", repr(report))

    def test_private_env_outside_skill_tree_wins_over_legacy(self):
        with tempfile.TemporaryDirectory() as temp:
            root, private_env, legacy_env = self._layout(temp)
            private_env.write_text("BASEURL=https://private.example.test\nAPIKEY=private-secret\n", encoding="utf-8")
            legacy_env.write_text("BASEURL=https://legacy.example.test\nAPIKEY=legacy-secret\n", encoding="utf-8")
            values = load_skill_env(root, environ={})
            report = env_report(root, environ={})
        self.assertEqual(values["BASEURL"], "https://private.example.test")
        self.assertEqual(report["env_file"], str(private_env.resolve()))
        self.assertEqual(report["env_source"], "private")
        self.assertNotIn("private-secret", repr(report))

    def test_legacy_root_env_is_read_only_as_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _private_env, legacy_env = self._layout(temp)
            legacy_env.write_text("BASEURL=https://legacy.example.test\nAPIKEY=legacy-secret\n", encoding="utf-8")
            report = env_report(root, environ={})
        self.assertEqual(report["env_file"], str(legacy_env.resolve()))
        self.assertEqual(report["env_source"], "legacy")
        self.assertTrue(report["image"]["configured"])

    def test_missing_explicit_env_file_does_not_fall_back(self):
        with tempfile.TemporaryDirectory() as temp:
            root, private_env, _legacy_env = self._layout(temp)
            private_env.write_text("BASEURL=https://private.example.test\nAPIKEY=private-secret\n", encoding="utf-8")
            missing = Path(temp) / "nope.env"
            environ = {"AUTOFLOW_ENV_FILE": str(missing)}
            self.assertEqual(load_skill_env(root, environ=environ), {})
            report = env_report(root, environ=environ)
        self.assertEqual(report["env_file"], str(missing.resolve()))
        self.assertFalse(report["env_file_exists"])
        self.assertFalse(report["image"]["configured"])

    def test_no_env_file_reports_private_path_to_create(self):
        with tempfile.TemporaryDirectory() as temp:
            root, private_env, _legacy_env = self._layout(temp)
            path, source = resolve_env_file(root, environ={})
            report = env_report(root, environ={})
        self.assertEqual(path, private_env.resolve())
        self.assertEqual(source, "none")
        self.assertEqual(report["env_source"], "none")
        self.assertFalse(report["env_file_exists"])
        self.assertFalse(report["secrets_exposed"])


    def test_grandparent_private_env_found(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "skills" / "autoflow"
            root.mkdir(parents=True)
            grand = Path(temp) / "_autoflow_private"
            grand.mkdir()
            (grand / ".env").write_text("BASEURL=https://example.test\nAPIKEY=test\n", encoding="utf-8")
            path, source = resolve_env_file(root, environ={})
            self.assertEqual(path, (grand / ".env").resolve())
            self.assertEqual(source, "private")


if __name__ == "__main__":
    unittest.main()
