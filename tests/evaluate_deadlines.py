"""Score the deadline reader against labelled sentences.

Run from the repository root:  python tests/evaluate_deadlines.py [--errors]

Each row of tests/data/deadline_sentences.json is one sentence copied from a
public feed. A language model decided the answer by reading the sentence, before
the reader was run on it: an ISO date, "uncertain", or "none". One development label, a date marked "(TBC)", was later corrected to "uncertain".
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from opportunity_radar.deadlines import find_deadline  # noqa: E402

DATA = Path(__file__).resolve().parent / "data" / "deadline_sentences.json"


def predict(text):
    found = find_deadline(text)
    if found is None: return "none"
    return found.date.isoformat() if found.date else "uncertain"


def is_date(value): return value not in ("none", "uncertain")


def measure(rows):
    pairs = [(row["expected"], predict(row["text"])) for row in rows]
    correct = sum(1 for want, got in pairs if is_date(got) and want == got)
    returned = sum(1 for _, got in pairs if is_date(got))
    labelled = sum(1 for want, _ in pairs if is_date(want))
    return {"sentences": len(pairs), "labelled_dates": labelled, "returned_dates": returned, "correct_dates": correct,
            "precision": correct / returned if returned else 0.0, "recall": correct / labelled if labelled else 0.0,
            "same_answer": sum(1 for want, got in pairs if want == got)}


def main(argv):
    rows = json.loads(DATA.read_text(encoding="utf-8"))
    for split in ("development", "held-out"):
        part = [row for row in rows if row["split"] == split]
        if not part: continue
        m = measure(part)
        print(f"{split}: {m['sentences']} sentences, {m['labelled_dates']} with a date; "
              f"precision {m['correct_dates']}/{m['returned_dates']} = {m['precision']:.3f}, "
              f"recall {m['correct_dates']}/{m['labelled_dates']} = {m['recall']:.3f}, "
              f"same answer {m['same_answer']}/{m['sentences']}")
        if "--errors" in argv:
            for row in part:
                got = predict(row["text"])
                if got != row["expected"]: print(f"  expected {row['expected']}, got {got}: {row['text']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
