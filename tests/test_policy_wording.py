"""The template carries reviewed insurer wording, not placeholders."""

import hashlib
import json
import re

from scripts.check_policy_wording import SOURCE_SHA256, TEMPLATE, main, problems

POLICY = json.loads(TEMPLATE.read_text())
CLAUSES = {clause["clause_id"]: clause for clause in POLICY["clauses"]}
WORDING_SHA256 = "83e64a400e1b793fd817109de69be35d22beaeacf77a827c24f3955c0d8ad826"


def test_reviewed_wording_cannot_change_silently():
    raw = json.dumps(POLICY["clauses"], sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(raw).hexdigest() == WORDING_SHA256
    assert "Synthetic reference" not in raw.decode()
    assert SOURCE_SHA256 in POLICY["reason"] and "New India Assurance" in POLICY["reason"]


def test_every_rule_figure_is_stated_in_its_own_clause():
    for rule in POLICY["rules"]:
        text = CLAUSES[rule["clause_id"]]["text"].replace(",", "")
        for key, value in rule["params"].items():
            if type(value) is int:
                assert re.search(rf"(?<!\d){value}(?!\d)", text), (rule["rule_id"], key)


def test_checker_reports_changed_words_and_accepts_layout():
    clause = {"clause_id": "C", "page": 2, "text": "Up to 5%\nof the claim"}
    pages = {1: "", 2: "Up  to\n 5%", 3: "of the\nclaim"}
    assert problems([clause], pages.__getitem__) == []
    pages[2] = "Up to 6%"
    assert len(problems([clause], pages.__getitem__)) == 1


def test_an_unreviewed_document_is_refused(tmp_path, capsys):
    other = tmp_path / "other.pdf"
    other.write_bytes(b"a newer edition")
    assert main(["check", str(other)]) == 1
    assert "not the reviewed document" in capsys.readouterr().out
