"""Data-driven waiting-period and exclusion checks."""

from __future__ import annotations

import re
from datetime import date, timedelta

from .models import MemberCondition, Policy, PreAuthFacts, Rule, RuleCheck

# Policy clause 6.3.b: the first-days wait ends after twelve months' unbroken cover.
CONTINUOUS_COVER_MONTHS = 12
LOW_EYE_POWER = "refractive_error_below_7_5_dioptres"
LOW_EYE_POWER_LIMIT = 7.5
_DENIED_BEFORE = re.compile(
    r"\b(?:no|not|non|nil|never|without|den(?:y|ies|ied)|negative for)\b")
_DENIED_AFTER = re.compile(
    r"\b(?:ruled out|excluded|absent|denied|unlikely"
    r"|not (?:seen|found|present|suspected|reported))\b")


def completed_months(start: date, end: date) -> int:
    """Return whole calendar months elapsed, never a rounded approximation."""

    if end < start:
        return 0
    months = (end.year - start.year) * 12 + end.month - start.month
    return months - int(end.day < start.day)


def _tokens(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (value or "").casefold()).strip("_")


def _case_text(facts: PreAuthFacts) -> str:
    return "_".join(
        _tokens(value) for value in (facts.diagnosis, facts.procedure, facts.clinical_note)
    )


def _high_eye_power(facts: PreAuthFacts) -> bool:
    """True only if every number given alongside an eye power is 7.5 or more.

    Anything unclear stays excluded, so that a person looks at it.
    """
    texts = [
        text.casefold() for text in (facts.diagnosis, facts.procedure, facts.clinical_note)
        if text and re.search(r"diopt(?:re|er)", text.casefold())
    ]
    if not texts or any(re.search(r"\b(?:below|under|less|up to)\b", text) for text in texts):
        return False
    numbers = [float(n) for text in texts for n in re.findall(r"\d+(?:\.\d+)?", text)]
    return bool(numbers) and min(numbers) >= LOW_EYE_POWER_LIMIT


def _condition_matches(condition: str, facts: PreAuthFacts) -> bool:
    aliases = {
        "cataract": ("cataract", "phacoemulsification"),
        "hernia": ("hernia",),
        "gallstones": ("gallstone", "cholelithiasis"),
        "non_infective_arthritis": ("arthritis",),
        "joint_replacement": ("joint_replacement", "arthroplasty"),
        "osteoarthritis": ("osteoarthritis",),
        "osteoporosis": ("osteoporosis",),
        "refractive_error_below_7_5_dioptres": (
            "refractive_error",
            "refractive_eye_surgery",
        ),
    }
    if condition == LOW_EYE_POWER and _high_eye_power(facts):
        return False
    text = _case_text(facts)
    return any(alias in text for alias in aliases.get(condition, (_tokens(condition),)))


def _is_accident(facts: PreAuthFacts) -> bool:
    """True only for an accident the request states and does not deny.

    A denial is read within one clause of a sentence. Doubtful wording counts as no
    accident, because that sends the claim to a person instead of paying it.
    """
    stated, denied = set(), set()
    for value in (facts.diagnosis, facts.procedure, facts.clinical_note):
        for clause in re.split(r"[.,;:\n]|\bbut\b", (value or "").casefold()):
            # A stroke is an illness, whatever its name.
            clause = re.sub(r"(?:cerebro|cerebral )[\s-]*vascular accident", "stroke", clause)
            for found in re.finditer(r"(atraumatic)|(accident|trauma|fracture)", clause):
                word = found[2] or "trauma"
                no = (found[1] or _DENIED_BEFORE.search(clause[:found.start()])
                      or re.search(r"\bnon$", clause[:found.start()])
                      or _DENIED_AFTER.search(clause[found.end():]))
                (denied if no else stated).add(word)
    if stated & {"accident", "trauma"}:
        return True
    return "fracture" in stated and not denied


def _result(
    rule: Rule,
    applies: bool,
    reason: str,
    *,
    elapsed: int | None = None,
    required: int | None = None,
) -> RuleCheck:
    return RuleCheck(
        rule_id=rule.rule_id,
        clause_id=rule.clause_id,
        rule_type=rule.rule_type,
        applies=applies,
        months_elapsed=elapsed,
        months_required=required,
        reason=reason,
    )


def check_waiting_periods(
    policy: Policy,
    facts: PreAuthFacts,
    rules: tuple[Rule, ...],
    declared_conditions: tuple[MemberCondition, ...] = (),
) -> tuple[RuleCheck, ...]:
    """Evaluate waiting-period and exclusion rules without Snowflake or an LLM."""

    if facts.admission_date is None:
        return ()
    admission = facts.admission_date
    cover_months = completed_months(policy.continuous_cover_since, admission)
    checks: list[RuleCheck] = []

    for rule in rules:
        if rule.product_id != policy.product_id:
            continue
        params = rule.params
        if rule.rule_type == "WAITING_INITIAL":
            days_required = int(params["days"])
            # "More than twelve months" is not reached on the anniversary itself.
            long_cover = completed_months(
                policy.continuous_cover_since, admission - timedelta(days=1)
            ) >= CONTINUOUS_COVER_MONTHS
            inside = (
                (admission - policy.inception_date).days < days_required and not long_cover
            )
            exempt = bool(params.get("accident_exempt")) and _is_accident(facts)
            applies = inside and not exempt
            if applies:
                reason = f"Admission is inside the first {days_required} days."
            elif inside and exempt:
                reason = "Initial waiting period is checked but the accident exemption applies."
            else:
                reason = "Initial waiting period does not apply."
            checks.append(_result(rule, applies, reason, elapsed=cover_months, required=1))
        elif rule.rule_type == "WAITING_SPECIFIC":
            required = int(params["months"])
            matched = [
                condition
                for condition in params.get("conditions", ())
                if _condition_matches(str(condition), facts)
            ]
            exempt = bool(params.get("accident_exempt")) and _is_accident(facts)
            applies = bool(matched) and cover_months < required and not exempt
            reason = (
                f"{matched[0]} is inside its {required}-month waiting period."
                if applies
                else "Specific waiting period does not apply."
            )
            checks.append(
                _result(rule, applies, reason, elapsed=cover_months, required=required)
            )
        elif rule.rule_type == "WAITING_PED":
            required = int(params["months"])
            declared_match = any(
                condition.declared_at_proposal
                and facts.icd10_code is not None
                and condition.icd10_code == facts.icd10_code
                for condition in declared_conditions
            )
            applies = declared_match and cover_months < required
            reason = (
                f"Declared pre-existing condition is inside the {required}-month window."
                if applies
                else "Pre-existing disease waiting period does not apply."
            )
            checks.append(
                _result(rule, applies, reason, elapsed=cover_months, required=required)
            )
        elif rule.rule_type == "EXCLUSION":
            condition = str(params["condition"])
            applies = _condition_matches(condition, facts)
            reason = (
                f"Case matches exclusion {condition}."
                if applies
                else "Configured exclusion does not match the case."
            )
            checks.append(_result(rule, applies, reason))

    return tuple(checks)
