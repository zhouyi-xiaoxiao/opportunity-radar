import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
SKIP = {".git", "__pycache__", "test_hygiene.py", "build", "dist", ".venv"}
SECRET_PATTERNS = (r"/Users/", r"C:\\Users\\", r"ghp_[A-Za-z0-9_]+", r"AKIA[0-9A-Z]{16}", r"BEGIN PRIVATE KEY")

def files():
    for path in ROOT.rglob("*"):
        if path.is_file() and path.suffix != ".pyc" and not any(part in SKIP or part.endswith(".egg-info") for part in path.parts):
            yield path

class HygieneTests(unittest.TestCase):
    def test_portable_paths_and_tokens_absent(self):
        for path in files():
            data = path.read_text(encoding="utf-8", errors="ignore")
            for pattern in SECRET_PATTERNS:
                self.assertIsNone(re.search(pattern, data), f"portable hygiene violation in {path.name}")
    def test_citation_metadata(self):
        text = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
        self.assertIn("cff-version: 1.2.0", text)
        self.assertRegex(text, r"(?m)^title:\s+\S+")
        self.assertRegex(text, r"(?m)^license:\s+\S+")
    def test_example_json(self):
        for path in (ROOT / "examples").glob("*.json"):
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertIsInstance(payload, dict)
    def test_examples_use_documentation_host(self):
        for path in (ROOT / "examples").glob("*.json"):
            self.assertIn("example.org", path.read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
