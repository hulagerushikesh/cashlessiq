# Policy rule human-review gate

## Selected source

- Product: Arogya Sanjeevani Policy, The New India Assurance Co. Ltd
- UIN: `NIAHLIP25044V022425`
- Version recorded by CashlessIQ: `V02 2024-25`
- Official source: <https://www.newindia.co.in/assets/docs/know-more/health/arogya-sanjeevani/POLICY%20CLAUSES%20Arogya%20Sanjeevani.pdf>
- PDF metadata creation date observed: 6 March 2025

The values below were checked against the selected PDF and approved by Rushikesh.

| Rule | Clause/page | Parameter to verify | Status |
|---|---|---|---|
| Room cap | 4.1(a), p.7 | 2% SI, max INR 5,000/day | Verified |
| ICU cap | 4.1(b), p.7 | 5% SI, max INR 10,000/day | Verified |
| Proportionate deduction | 4.1 Note (b), p.8 | Applies to other hospital expenses; medicines exempt | Verified |
| Cataract sublimit | 4.3, p.8 | 25% SI or INR 40,000, lower, per eye/year | Verified |
| PED waiting | 6.1, p.9 | 36 months continuous coverage | Verified |
| Specific waiting | 6.2(i), p.10 | Listed conditions including cataract/hernia: 24 months | Verified |
| Specific waiting | 6.2(ii), p.10 | Joint replacement/age-related OA/osteoporosis: 36 months | Verified |
| Initial waiting | 6.3, p.10 | 30 days; covered accidents exempt | Verified |
| Refractive error exclusion | 7.12, p.12 | Correction below 7.5 dioptres excluded | Verified |
| Co-payment | 9.5, p.15 | 5% of admissible payable claim | Verified |

## Exact wording loaded, 26 December 2026

The policy template now carries the insurer's exact words for the ten clauses above, not
placeholders. Each keeps its lead-in and page number, so it can be read on its own. The text comes
from the same reviewed file, which the insurer's site still served unchanged that day.

Source: Arogya Sanjeevani Policy, The New India Assurance Co. Ltd, UIN `NIAHLIP25044V022425`.
The insurer's [terms](https://www.newindia.co.in/terms-and-conditions) allow accurate, acknowledged
reproduction. Before each release, download the file again and run
`python scripts/check_policy_wording.py <file>`: it stops if the document or any quoted word differs.

Only the wording changed. No rule, amount or existing stored policy did. A new policy made from the
template still needs approval by a second person. Members and claims remain made up.

## Six gaps fixed, 2 January 2027

| Situation | Before | Now |
|---|---|---|
| The request denies an accident, such as "no history of trauma" | Counted as an accident, so the 30-day wait was skipped | Only an accident that is stated and not denied skips a wait. Doubtful wording goes to a person. A stroke ("cerebrovascular accident") is not an accident |
| Eye power of 7.5 dioptres or more | Excluded | Not excluded, if every number given with the eye power is 7.5 or more. Anything unclear is still referred |
| New policy after more than 12 months of unbroken cover | 30-day wait applied | No 30-day wait (clause 6.3.b) |
| Cataract surgery on both eyes | One limit for the whole bill | One limit per eye if the bill separates them. If not, and the bill is over one limit, the hospital is asked for each eye's cost |
| Separately billed charges, such as diagnostics, with a room over the limit | Not reduced | Reduced in proportion, except medicines |
| No cover left | "Approve with deductions" for INR 0 | Referred to a person, with that reason |

The cataract limit now also covers every line of a cataract bill. Before, an itemised bill could go over it.

The charges fix is part of the policy data, so it reaches only policies made from the updated template. A policy that
is already stored keeps its old list until a new version is approved by two people. The other fixes apply to every
new calculation. Results already saved do not change.

### Readings a policy expert should confirm

- A line that mixes medicines with something else, such as "Medicines and diagnostics", is still not reduced.
- If a stay includes both an ordinary room and intensive care, only the room rate reduces the other charges, and the
  intensive-care charge itself is only capped. The clause also mentions intensive-care rates but not how to combine
  them.
- An intensive-care rate over its limit does not yet reduce other charges.
- Earlier cataract claims for the same eye in the same year are not checked.
- Accidents are recognised from words in the request, so unusual wording can be missed. It then goes to a person.

## Items requiring an explicit decision

1. **Resolved:** use the operative clause 6.1 value of 36 months for PED waiting.
2. **Resolved:** apply the mandatory 5% co-payment to all admissible payable cases; therefore clean and
   accident-exempt cases are `APPROVE_WITH_DEDUCTIONS` rather than full `APPROVE`.

## Sign-off

- Reviewer name: Rushikesh
- Review date/time (IST): 2026-09-29 23:30
- Source PDF SHA-256: `890ab4794c98a56eda8ef2749124e2114589cc00a5e596bed0392ea13667efce`
- Decisions on items 1 and 2: 36-month PED; mandatory 5% co-pay applied
- Approved to populate `VERIFIED_BY` / `VERIFIED_AT`: Yes
