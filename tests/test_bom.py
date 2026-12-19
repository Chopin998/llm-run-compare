"""Exercise UTF-8 BOM handling through the documented CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
UTF8_BOM = b"\xef\xbb\xbf"


class BomTests(unittest.TestCase):
    def run_cli(self, *paths):
        return subprocess.run(
            [sys.executable, str(ROOT / "llm_run_compare.py"), str(paths[0]),
             str(paths[1]), "--groups", str(paths[2]), "--json"],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )

    def test_bom_in_all_inputs_matches_plain_utf8(self):
        originals = [EXAMPLES / name for name in
                     ("baseline.jsonl", "candidate.jsonl", "groups.jsonl")]
        plain = self.run_cli(*originals)
        self.assertEqual(plain.returncode, 0, plain.stderr)
        with tempfile.TemporaryDirectory() as directory:
            copies = [Path(directory) / path.name for path in originals]
            for original, copy in zip(originals, copies):
                copy.write_bytes(UTF8_BOM + original.read_bytes())
            actual = self.run_cli(*copies)
        self.assertEqual(actual.returncode, 0, actual.stderr)
        self.assertEqual(json.loads(actual.stdout), json.loads(plain.stdout))

    def test_bom_at_start_of_later_line_still_errors(self):
        baseline = EXAMPLES / "baseline.jsonl"
        lines = baseline.read_bytes().splitlines(keepends=True)
        with tempfile.TemporaryDirectory() as directory:
            malformed = Path(directory) / "baseline.jsonl"
            malformed.write_bytes(lines[0] + UTF8_BOM + b"".join(lines[1:]))
            actual = self.run_cli(malformed, EXAMPLES / "candidate.jsonl",
                                  EXAMPLES / "groups.jsonl")
        self.assertEqual(actual.returncode, 2)
        self.assertIn(":2: invalid JSON", actual.stderr)
