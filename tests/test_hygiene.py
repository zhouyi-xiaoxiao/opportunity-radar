import json
import re
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).parents[1]
EXAMPLES = ROOT / "src/opportunity_radar/examples"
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
        self.assertEqual(sorted(p.name for p in EXAMPLES.glob("*.json")), ["profile.example.json", "sources.example.json"])
        for path in EXAMPLES.glob("*.json"):
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertIsInstance(payload, dict)
    def test_example_sources_are_public_and_checked(self):
        sources = json.loads((EXAMPLES / "sources.example.json").read_text(encoding="utf-8"))["sources"]
        self.assertTrue(8 <= len(sources) <= 15); self.assertEqual(len({s["id"] for s in sources}), len(sources))
        for source in sources:
            with self.subTest(source=source["id"]):
                address = urlsplit(source["url"])
                self.assertIn(address.scheme, ("http", "https")); self.assertIsNone(address.username); self.assertNotRegex(address.query.lower(), r"key=|token=|secret=")
                self.assertRegex(source["last_checked"], r"^20\d\d-\d\d-\d\d$")
                for note in ("terms", "terms_url", "robots"): self.assertTrue(source[note])
    def test_versions_agree(self):
        version = re.search(r'__version__ = "([^"]+)"', (ROOT / "src/opportunity_radar/__init__.py").read_text(encoding="utf-8"))[1]
        for name, pattern in (("setup.py", r'version="([^"]+)"'), ("pyproject.toml", r'(?m)^version = "([^"]+)"'), ("CITATION.cff", r"(?m)^version: (\S+)"), ("CHANGELOG.md", r"(?m)^## (\d\S*)")):
            self.assertEqual(re.search(pattern, (ROOT / name).read_text(encoding="utf-8"))[1], version, name)

if __name__ == "__main__":
    unittest.main()
