"""Compare the stored clause wording with the insurer's own PDF, offline.

Usage: python scripts/check_policy_wording.py /path/to/insurer.pdf
Needs pdftotext (Poppler). Reads local files only; never downloads or edits.
A changed PDF fails even when every quoted paragraph still matches: a person
must review the new document first.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SOURCE_SHA256 = "890ab4794c98a56eda8ef2749124e2114589cc00a5e596bed0392ea13667efce"
TEMPLATE = (
    Path(__file__).resolve().parents[1] / "apps/api/src/ciq_api/fixtures/policy-template.json"
)
_FURNITURE = re.compile(
    r"UIN: NIAHLIP25044V022425 Page \d+ of 31|"
    r"AROGYA SANJEEVANI POLICY, THE NEW INDIA ASSURANCE CO\. LTD",
)


def normalise(text):
    """Collapse layout only. Words, figures and punctuation must match exactly."""
    text = _FURNITURE.sub(" ", re.sub(r"\s+", " ", text))
    return re.sub(r"\s+", " ", text).replace("pre- existing", "pre-existing").strip()


def problems(clauses, page_text):
    """Every stored paragraph must appear on its cited page or an adjoining one.

    Adjoining pages hold the lead-in to a clause, or the end of one that runs on.
    """
    found = []
    for clause in clauses:
        pages = range(max(1, clause["page"] - 1), clause["page"] + 2)
        source = normalise(" ".join(page_text(page) for page in pages))
        found += [
            f"{clause['clause_id']}: not in the source: {line[:60]}"
            for line in clause["text"].split("\n")
            if not line.strip() or normalise(line) not in source
        ]
    return found


def main(argv):
    pdf = Path(argv[1])
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != SOURCE_SHA256:
        print("FAIL: this is not the reviewed document; review it before use")
        return 1

    def page_text(page):
        return subprocess.run(
            ["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(pdf), "-"],
            check=True, capture_output=True, text=True, timeout=30,
        ).stdout

    clauses = json.loads(TEMPLATE.read_text())["clauses"]
    found = problems(clauses, page_text)
    print("\n".join(found) or f"PASS: {len(clauses)} clauses match the reviewed document")
    return bool(found)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
