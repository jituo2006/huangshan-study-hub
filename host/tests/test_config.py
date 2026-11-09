from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from studyhub.__main__ import main
from studyhub.config import ConfigError, load_config

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "host/config.example.toml"


class ConfigTests(unittest.TestCase):
    def test_example_is_valid_without_creating_data_directory(self):
        config = load_config(EXAMPLE)
        self.assertEqual(config.transport, "ble")
        self.assertEqual(config.data_dir, ROOT / "data")
        self.assertEqual(config.todoist_project, "")
        self.assertEqual(config.vocab_endpoint, "")

    def test_vocabulary_endpoint_requires_https_without_embedded_credentials(self):
        source = EXAMPLE.read_text()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.toml"
            for endpoint in (
                "http://example.invalid/v1/vocabulary",
                "https://user:secret@example.invalid/v1/vocabulary",
                "https://example.invalid/v1/vocabulary?token=secret",
                "https://example.invalid/other",
            ):
                with self.subTest(endpoint=endpoint):
                    path.write_text(source.replace('endpoint = ""', f'endpoint = "{endpoint}"'))
                    with self.assertRaises(ConfigError):
                        load_config(path)
            endpoint = "https://example.invalid/v1/vocabulary"
            path.write_text(source.replace('endpoint = ""', f'endpoint = "{endpoint}"'))
            self.assertEqual(load_config(path).vocab_endpoint, endpoint)

    def test_data_path_is_relative_to_config_not_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.toml"
            path.write_text(EXAMPLE.read_text().replace('"../data"', '"runtime"'))
            config = load_config(path)
            self.assertEqual(config.data_dir, (path.parent / "runtime").resolve())
            self.assertFalse(config.data_dir.exists())

    def test_invalid_settings_are_rejected(self):
        original = EXAMPLE.read_text()
        replacements = [
            ('mode = "ble"', 'mode = "wifi"'),
            ('mode = "ble"', 'mode = "uart"'),
            ('baudrate = 1000000', 'baudrate = true'),
            ('latitude = 39.9042', 'latitude = 100'),
            ('latitude = 39.9042', 'latitude = nan'),
            ('longitude = 116.4074', 'longitude = true'),
            ('"Asia/Shanghai"', '"Not/AZone"'),
            ('"http://127.0.0.1:8765"', '"http://example.com:8765"'),
            ('"http://127.0.0.1:8765"', '"http://user:secret@127.0.0.1:8765"'),
            ('"http://127.0.0.1:8765"', '"http://["'),
            ('"http://127.0.0.1:8765"', '"http://127.0.0.1:0"'),
            ('"STUDYHUB_TODOIST_TOKEN"', '"bad variable name"'),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.toml"
            for before, after in replacements:
                with self.subTest(setting=before):
                    self.assertIn(before, original)
                    path.write_text(original.replace(before, after))
                    with self.assertRaises(ConfigError):
                        load_config(path)

    def test_doctor_never_prints_token_value(self):
        output = io.StringIO()
        with patch.dict(os.environ, {"STUDYHUB_TODOIST_TOKEN": "secret-value"}):
            with redirect_stdout(output):
                self.assertEqual(main(["doctor", "--config", str(EXAMPLE)]), 0)
        self.assertNotIn("secret-value", output.getvalue())
        self.assertIn("未接入", output.getvalue())

    def test_malformed_config_diagnostic_does_not_echo_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.toml"
            path.write_text('secret-value = "unterminated')
            output = io.StringIO()
            with redirect_stderr(output):
                self.assertEqual(main(["doctor", "--config", str(path)]), 2)
            self.assertNotIn("secret-value", output.getvalue())


if __name__ == "__main__":
    unittest.main()
