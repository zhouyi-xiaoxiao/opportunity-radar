"""Run every command in README.md with an installed copy of the package.

    python tests/run_readme_commands.py           feeds replaced by local files
    python tests/run_readme_commands.py --live    real feeds, one request each

Run it with the Python that has the package installed. Commands run in order in
an empty directory, exactly as written, except that `pip install .` is skipped:
it needs the checkout and must already have been done. Without --live the
addresses written by init-config are swapped for generated local feeds, so that
automated checks do not send traffic to the sites on the list.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

README = Path(__file__).resolve().parents[1] / "README.md"
SKIP = "python -m pip install ."
FEEDS = {
    "rss": '<rss version="2.0"><channel><item><title>Sample research grant {id}</title><link>https://example.org/{id}</link><description>Deadline: 15 January 2099</description></item></channel></rss>',
    "json": '[{{"id": 1, "title": "Sample data challenge {id}", "url": "https://example.org/{id}"}}]',
}


def commands():
    for block in re.findall(r"```bash\n(.*?)```", README.read_text(encoding="utf-8"), re.S):
        for line in block.splitlines():
            if line.strip() and not line.startswith("#"): yield line.strip()


def use_local_feeds(folder):
    path = folder / "examples" / "sources.example.json"; config = json.loads(path.read_text(encoding="utf-8"))
    for source in config["sources"]:
        feed = folder / f"feed-{source['id']}"; feed.write_text(FEEDS[source["format"]].format(id=source["id"]), encoding="utf-8")
        source["url"] = feed.as_uri()
    path.write_text(json.dumps(config), encoding="utf-8")


def main(argv):
    live = "--live" in argv; failed = 0; ran = 0
    env = dict(os.environ, PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]); env.pop("PYTHONPATH", None)
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        for command in commands():
            if command == SKIP: print(f"skip  {command}"); continue
            result = subprocess.run(command, shell=True, cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
            ran += 1; failed += result.returncode != 0
            print(f"{'ok   ' if result.returncode == 0 else 'FAIL '} {command}")
            if result.returncode or "--show" in argv: print(result.stdout[:3000])
            if "init-config" in command and not live: use_local_feeds(folder)
        digest = folder / "digest.md"
        entries = len(re.findall(r"(?m)^### \d+\. ", digest.read_text(encoding="utf-8"))) if digest.exists() else 0
        print(f"{ran} commands run, {failed} failed, {entries} entries in digest.md")
        if live and digest.exists() and "--keep" in argv: Path(argv[argv.index("--keep") + 1]).write_text(digest.read_text(encoding="utf-8"), encoding="utf-8")
    return 1 if failed or not entries else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
