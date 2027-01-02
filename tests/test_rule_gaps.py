"""Situations where the rules once disagreed with the policy wording."""

from dataclasses import replace
from datetime import date

import pytest

from cashlessiq.rules import evaluate_case
from cashlessiq.rules.models import CostItem, Outcome, Policy, PreAuthFacts
from data_gen.policies import PRODUCT
from tests.test_phase3a_rules import _rules

ADMISSION = date(2026, 10, 2)


def assess(*, lines=(("Medical management", 20_000),), si=500_000, remaining=None,
           inception=date(2022, 1, 1), cover=None, rate=3_000, days=2, icu_days=0,
           diagnosis="Fever", procedure="Medical care", note="Stable."):
    policy = Policy("P", "M", PRODUCT["product_id"], "T", si, inception, cover or inception)
    facts = PreAuthFacts(
        "R", diagnosis, "A00", procedure, False, ADMISSION, days, "Twin sharing", rate,
        icu_days, tuple(CostItem(*line) for line in lines), sum(a for _, a in lines), note)
    return evaluate_case(policy, facts, _rules(),
                         si_remaining_inr=si if remaining is None else remaining)


DAY_29 = {"inception": date(2026, 9, 3)}


@pytest.mark.parametrize("text", [
    "No history of trauma or accident.", "Patient denies any accident", "Non-traumatic pain",
    "Atraumatic onset", "Accident ruled out", "Fever without trauma; stable",
    "Cerebrovascular accident", "Trauma not suspected",
])
@pytest.mark.parametrize("field", ["note", "diagnosis"])
def test_a_denied_accident_does_not_skip_the_wait(text, field):
    result = assess(**DAY_29, **{field: text})
    assert result.outcome == Outcome.REFER and result.clause_ids == ("NIA-6.3",)


@pytest.mark.parametrize("case", [
    {"note": "Road accident yesterday."}, {"diagnosis": "Fracture of the wrist"},
    {"note": "No fever. Injured in an accident."},
    {"diagnosis": "Fracture of the wrist", "note": "Accident at home; no head trauma."},
])
def test_a_real_accident_still_skips_the_wait(case):
    result = assess(**DAY_29, **case)
    assert result.outcome == Outcome.APPROVE_WITH_DEDUCTIONS and "NIA-6.3" in result.clause_ids


def test_a_fracture_with_trauma_denied_goes_to_a_person():
    result = assess(**DAY_29, diagnosis="Fracture of the spine", note="No trauma reported.")
    assert result.outcome == Outcome.REFER


@pytest.mark.parametrize("text,excluded", [
    ("Refractive error of 9 dioptres", False), ("Refractive error of 7.5 dioptres", False),
    ("Refractive error of -8.25 diopters", False),
    ("Refractive error of 7.4 dioptres", True), ("Refractive error of 0.5 dioptre", True),
    ("Refractive error, right 9 and left 6 dioptres", True),
    ("Refractive error, right 6, left 9 dioptres", True),
    ("Refractive error below 7.5 dioptres", True), ("Refractive error", True),
])
def test_eye_power_exclusion_follows_the_stated_power(text, excluded):
    result = assess(diagnosis=text, procedure="Laser vision correction", rate=0, days=1)
    assert (result.outcome == Outcome.REFER) is excluded
    assert ("NIA-7.12" in result.clause_ids) is excluded


def test_a_low_power_in_the_note_keeps_the_exclusion():
    result = assess(diagnosis="Refractive error of 9 dioptres", note="Left eye is 5 dioptres.")
    assert result.outcome == Outcome.REFER


@pytest.mark.parametrize("cover,refers", [
    (date(2022, 1, 1), False), (date(2025, 10, 1), False),
    (date(2025, 10, 2), True),  # Exactly twelve months is not more than twelve.
    (date(2026, 9, 3), True),
])
def test_long_continuous_cover_skips_the_first_thirty_days(cover, refers):
    result = assess(**DAY_29, cover=cover)
    assert (result.outcome == Outcome.REFER) is refers


CATARACT = {"diagnosis": "Cataract", "rate": 0, "days": 1}


@pytest.mark.parametrize("procedure,lines,payable", [
    ("Lens replacement - both eyes", (("Left eye", 50_000), ("Right eye", 30_000)), 66_500),
    ("Lens replacement - both eyes", (("Package", 38_000),), 36_100),  # No limit is reached.
    ("Lens replacement - one eye", (("Package", 90_000),), 38_000),
    ("Lens replacement - one eye", (("Surgery", 35_000), ("Medicines", 10_000)), 38_000),
    ("Lens replacement - one eye", (("Cataract package", 40_000), ("Medicines", 5_000)), 38_000),
])
def test_cataract_limit_applies_to_each_eye(procedure, lines, payable):
    result = assess(**CATARACT, procedure=procedure, lines=lines)
    assert result.payable.total_payable_inr == payable


@pytest.mark.parametrize("case", [
    {"procedure": "Lens replacement - both eyes"},
    {"procedure": "Lens replacement", "diagnosis": "Bilateral cataract"},
    {"procedure": "Left eye and right eye lens replacement"},
])
def test_two_eyes_on_one_bill_asks_for_the_cost_of_each(case):
    result = assess(**{**CATARACT, **case}, lines=(("Package", 100_000),))
    assert result.outcome == Outcome.QUERY and result.payable is None
    assert result.queries == ("Please provide the cost for each eye separately.",)
    assert result.clause_ids == ("NIA-4.3",)


def test_every_other_charge_except_medicines_shrinks_with_an_expensive_room():
    result = assess(rate=10_000, lines=(
        ("Room and nursing", 20_000), ("Diagnostics", 15_000), ("Medicines", 4_000)))
    assert [line.payable_inr for line in result.payable.lines] == [9_500, 7_125, 3_800]


def test_proportion_stays_limited_when_a_policy_lists_categories_only():
    rules = tuple(
        replace(rule, params={**rule.params, "applies_to": ["surgery"]})
        if rule.rule_type == "PROPORTIONATE_DEDUCTION" else rule for rule in _rules())
    policy = Policy("P", "M", PRODUCT["product_id"], "T", 500_000, date(2022, 1, 1),
                    date(2022, 1, 1))
    facts = PreAuthFacts("R", "Fever", "A00", "Care", False, ADMISSION, 2, "Single", 10_000, 0,
                         (CostItem("Diagnostics", 15_000),), 15_000, None)
    result = evaluate_case(policy, facts, rules, si_remaining_inr=500_000)
    assert result.payable.total_payable_inr == 14_250


@pytest.mark.parametrize("remaining,outcome", [
    (0, Outcome.REFER), (-5, Outcome.REFER), (1, Outcome.APPROVE_WITH_DEDUCTIONS)])
def test_no_cover_left_goes_to_a_person(remaining, outcome):
    result = assess(remaining=remaining)
    assert result.outcome == outcome
    if outcome == Outcome.REFER:
        assert result.payable is None and result.clause_ids == ("NIA-4.1-A",)
        assert result.refer_reasons == ("No sum insured remains for this policy year.",)
