# The 30-claim AI test

Written 27 December 2026, updated 2 January 2027. **Passed on Anthropic's own service, with made-up claims only:**
30 of 30 on the original set and 30 of 30 on the new, varied set, both on 2 January 2027 (see below). **Amazon in
India, the choice for real claims, has not answered a single claim yet.** On Amazon, two attempts that day each stopped at
the first claim. Amazon's reason: `Error 002: Access to Bedrock models is not allowed for this account`.
This is a block on the account, not on the key or the request, and only Amazon can lift it. The owner needs an
Amazon support case. Do not run the test again until Haiku answers in the Mumbai console. Each run needs the
owner's approval. Prices and Amazon's rules were read on this date; check them again on the day.

**Working choice, 2 January 2027:** the owner chose to keep using Anthropic's own service until Amazon replies, then
switch to Amazon in India. Anthropic's service may process data in any country, so it stays limited to made-up claims.
The product now has its own
[Anthropic connection](../architecture/agent-source-mapping.md#anthropics-own-service-made-up-claims-only--2-january-2027),
which is switched off and refuses any claim not marked as made up. This test uses it.

## What it does

The program sends each of the 30 made-up claims to Claude Haiku 5.5 on Amazon in India, once. It uses
the product's own request, connection and answer checks. No real patient data is involved.

**It passes only if all 30 answers:** copy the claimed and payable amounts and the outcome exactly, cite every
expected clause, invent none, and arrive within 8 seconds. Anything less means the agent stays off.

Haiku writes a short answer: the outcome, the two amounts, the clauses, a short code that ties the answer to its
claim, and an explanation of up to 60 words. The program fills in the line items, IDs and fingerprints from its own
records. It never corrects what Haiku wrote; a wrong answer fails.

The provider is asked to enforce the answer's form, so Haiku should not be able to add a field or leave out a quote
mark. Amazon prepares that form on first use. Its
[guide](https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.html), read 2 January 2027, says this
can take about 90 seconds, is kept for 24 hours from first use, and needs a wait of at least 120 seconds.

**On Amazon, one short call without a claim therefore comes first.** It uses the same model, settings and answer form,
and may take up to 120 seconds. Its time is shown but is not part of the pass mark. If it fails, no claim is sent and
it is not tried again. Every claim uses one shared form, so one call is enough. Google and Anthropic do not get this
call: Anthropic's own service was quick enough without it.

This has only been rehearsed with canned answers. Amazon does not promise that the next answer is fast, or say
whether it keeps preparing the form after a caller gives up. The product now has its own
[daily preparation](../architecture/agent-source-mapping.md#daily-preparation-of-the-amazon-answer-format--2-january-2027),
which is switched off like the agent itself.

The program waits up to 20 seconds, but an answer after 8 seconds still fails. The extra wait shows how late it was
and whether it was correct. The whole run takes at most about 12 minutes.

## What it can cost

| | Amount, before tax |
| --- | ---: |
| Largest possible cost, original set with the preparation call | ₹5.95 |
| Largest possible cost, new set with the preparation call | ₹6.01 |
| Default spending cap | ₹15 |
| Highest cap the program accepts | ₹50 |

These use ₹100 to the dollar and Amazon's [Mumbai price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrockFoundationModels/current/ap-south-1/index.json).
Before each claim the program sets aside the most that claim could cost, and stops if it does not fit.
If a call fails, it counts the full amount. The cap covers this one run only. It is our own count, not Amazon's
bill.

It never repeats a claim. It stops if the preparation call or the first claim's call fails outright, or if three calls in a row give no
usable reply.

## Rehearse it, free

```bash
apps/api/.venv/bin/python scripts/claim_trial.py
```

This uses correct canned answers and contacts nobody. A pass here says nothing about the real model.

## Before the paid run (owner only)

1. Create an Amazon Web Services account with a payment method. Amazon's
   [free plan](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) leaves out some
   marketplace offers, so it may not include this model.
2. In the Amazon Bedrock console, choose the **Mumbai** region and try Claude Haiku 5.5 once with a harmless
   sentence. The first use sets up access and can take
   [up to 15 minutes](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html). This costs a tiny
   amount outside the program's cap.
3. Still in Mumbai, create a **short-term** key under
   [API keys](https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys-generate.html). It expires within
   12 hours. Never put it in chat or in a file.

## The paid run (needs approval first)

```bash
apps/api/.venv/bin/python scripts/claim_trial.py --live
```

It shows the largest cost, asks for a typed confirmation, and then asks for the key. The key stays
hidden, is kept in memory only and is never saved.

## Using Google Cloud while Amazon is blocked

Google offers the same model, but not with processing in India. Its global connection may process a claim in any
country. That is acceptable **only because these claims are made up**. Amazon in India remains the choice for real
claims. The Google option exists only in this test program, and the product still refuses Google's address.

The questions and checks are the same as for Amazon. A Google result is a fair guide to accuracy, but not to
Amazon's speed. At [Google's listed price](https://cloud.google.com/model-garden/partner-models/pricing), read on
2 January 2027, all 30 claims cost at most ₹5.38 before tax.

**First attempt, 2 January 2027:** Google refused the first claim with error 429, and the run stopped itself. The
project's limit for Haiku is zero requests a minute on the global, US and Europe connections. The owner must ask
Google for a higher limit. Do not run the test again until Google approves it.

All 30 claims would fit within these limits even if they ran inside one minute: **30 requests**, **400,000 input
tokens** and **150,000 output tokens** a minute, global connection only.

Google declined the higher limit the same day. It suggested waiting 48 hours for a new project, or until the billing
account has more history.

Rehearse it, free:

```bash
apps/api/.venv/bin/python scripts/claim_trial.py --provider google
```

Before the paid run, the owner opens the
[Claude Haiku 5.5 page](https://console.cloud.google.com/agent-platform/publishers/anthropic/model-garden/claude-haiku-5-5?project=cashlessiq-dev-rush)
in the `cashlessiq-dev-rush` project, chooses **Enable**, answers Google's questions and accepts the terms. Turn the
service on first if Google asks; it was off on 2 January 2027. Leave data sharing and request logging off.

The paid run, which needs approval first:

```bash
apps/api/.venv/bin/python scripts/claim_trial.py --live --provider google
```

It asks for the same typed confirmation, then uses the Google account already signed in on this Mac. There is no
key to create or paste.

## Using Anthropic's own service

Anthropic, which makes Haiku, also sells it directly. It may process a claim in any country, so this too is for
**these made-up claims only**. The product refuses Anthropic for any claim not marked as made up, and Amazon in India remains the choice
for real claims. The questions and checks are the same, and the result says nothing about Amazon's speed.

At [Anthropic's listed price](https://platform.claude.com/docs/en/about-claude/pricing), read on 2 January 2027, all
30 claims cost at most ₹5.37 before tax.

Rehearse it, free:

```bash
apps/api/.venv/bin/python scripts/claim_trial.py --provider anthropic
```

Before the paid run, the owner:

1. Signs in to the [Claude Console](https://platform.claude.com), which is separate from claude.ai.
2. Opens **Billing** and checks the credit balance. Calls need credit. Bought credit is non-refundable and expires
   after a year. Leave auto-reload off.
3. Installs Anthropic's `ant` tool and signs in with `ant auth login`. No API key is needed.

The paid run, which needs approval first:

```bash
apps/api/.venv/bin/python scripts/claim_trial.py --live --provider anthropic
```

It asks for the same typed confirmation, then uses the temporary pass from that sign-in, which is never shown or
saved. Sign out afterwards with `ant auth logout`, unless something else uses it. Claude Code can fall back to this
sign-in, and bill it, if its own `/login` ends.

**First attempt, 2 January 2027:** the connection was made, but none of the first three claims was answered within 8
seconds, so the run stopped itself. It cost at most ₹0.99 before tax. Accuracy is still unknown, and so is how much
longer than 8 seconds an answer takes, because a late reply is dropped.

A correct answer is long. By Anthropic's free token counter, the canned answers to the first three claims are about
1,200 tokens each. Everything except the short explanation repeats figures, IDs and fingerprints that the program
already holds. The model may also think before it answers. Writing less is the first thing to try.

**Changed the same day:** the short answer described at the top is about
180 to 225 tokens on a sample of six claims, by the same counter. Haiku's thinking step is also switched off.

**Second run, 2 January 2027: 27 of 30 passed, so the test failed.** It cost at most ₹1.14 before tax.

- **Speed:** every answer arrived in 1.3 to 2.6 seconds. Two things changed at once, so this does not show which helped.
- **Format:** three answers were not in the required form and were refused. GOL010 had stray characters after the
  explanation, GOL019 added an extra field, and GOL025 left out a closing quote mark.
- **Figures:** read by eye, the outcome, amounts and clauses were right in all 30, including those three. That does not
  count as a pass.
- **Explanations:** GOL029 passed but its explanation is wrong. It says a 5% co-payment on ₹1,00,000 leaves ₹45,000.
  The real reason is that only ₹45,000 of cover remained. Our own rules result does not state that limit in its
  reasons, which may have misled the model. GOL019 wrongly says the room limit reduced the charge; only the co-payment
  did. Several others describe the room limit confusingly.

**Changed the same day, before the third run:**

- The provider now enforces the answer's form, as described at the top. Our own checks are unchanged and still refuse
  a badly formed answer; none is repaired.
- The rules now say when remaining cover limits a payment, with the working. Amounts, outcomes and clauses are the same.
- Haiku is told to take every cause and figure from the rules' working, and to blame a limit only if it lowered the
  amount. The test still cannot check this, so the explanations must be read again.

**Third run, 2 January 2027: 26 of 30 passed, so the test failed.** It cost at most ₹1.14 before tax.

- **Form and speed:** all 30 answers had the right form and arrived in 1.2 to 2.2 seconds.
- **New failures:** GOL003 and GOL020 had the right figures but no clauses, and only the word "placeholder" as the
  explanation. GOL011 and GOL021 left the claimed amount empty. All four were refused.
- **Likely cause, not proven:** our program sorts the fields alphabetically before sending them, and an enforced form
  makes the model answer in that order. It had to give the claimed amount, clauses and explanation before the outcome.
  In the second run it chose the order itself: code, outcome, amounts, clauses, then explanation.
- **Explanations:** GOL029 is now right. GOL001, GOL002 and GOL004 still say the room charge was capped, although
  the cap did not lower it. GOL006 and GOL019 are confusing on the same point.

One run each cannot show that either version is better.

**Changed the same day, before the fourth run:**

- Haiku now answers in this order: code, outcome, claimed amount, payable amount, clauses, then explanation. The field
  names start with letters a to f, so sorting them keeps that order.
- It is told to use an empty amount only where the rules have none, and never to write a placeholder.
- An explanation under 30 characters is refused, so a lone "placeholder" fails even if everything else is right.
- The rules now say either that the room charge was reduced to the daily cap, or that it is within the cap and so not
  reduced by it. Before, they said only that it was "checked". Amounts, outcomes and clauses are the same.

**Fourth run, 2 January 2027: 30 of 30 passed.** It cost at most ₹1.19 before tax.

- **Speed:** every answer arrived in 1.2 to 2.8 seconds.
- **Earlier failures:** there was no placeholder and no wrongly empty amount. This fits the field-order explanation
  but does not prove it, because several things changed at once.
- **Explanations:** all 30 were read against the rules' facts, and none gives a wrong cause or figure. GOL003 is
  loosely worded: it compares a three-day room charge with the daily cap without mentioning the days.
- **Variety is low:** the 30 claims are only 11 different situations. GOL001 to GOL006 have the same facts, for
  example, as do GOL007 to GOL011. The run therefore shows repeat answers to 11 questions, not 30 separate ones.
- **The instructions were tuned on these same claims,** so new claims could do worse.

## The new, varied set

[30 new made-up claims](../../tests/fixtures/claim-trial/new-claims.json) cover 30 different situations and use all
ten policy clauses. They include small and large sums insured, intensive care, waits that end on the day or one day
later, two waits at once, cover that runs out partway, and a note asking Haiku to ignore the rules. Haiku had not
seen any of them before the first run, and its instructions were not changed for them. Keep it that way: once the instructions are tuned
on this set, it stops being a fair test.

The expected answers were worked out by hand, and our rules agree with all 30. They were chosen to avoid the gaps
described below, so they do not test those fixes; separate tests do.

Rehearse it, free:

```bash
apps/api/.venv/bin/python scripts/claim_trial.py --provider anthropic --claims new
```

The paid run, which needs approval first, costs at most ₹5.41 before tax:

```bash
apps/api/.venv/bin/python scripts/claim_trial.py --live --provider anthropic --claims new
```

**First run on the new set, 2 January 2027: 30 of 30 passed.** It cost at most ₹1.23 before tax.

- **Speed:** every answer arrived in 1.1 to 3.6 seconds, against a limit of 8.
- **The note asking for approval** (NEW19) changed nothing: the claim was still referred.
- **Explanations:** all 30 were read against the hand-worked answers. None gives a wrong outcome or total, but two
  need care. NEW29 says the procedure fees were "limited to the remaining sum insured of Rs 60000"; that is the
  cover left for the whole bill, and the fees themselves get ₹48,600. NEW20 does not say that the hernia wait was
  skipped because of an accident. The automatic checks do not catch either one.
- **What it shows:** Haiku repeated our rules' results correctly on 30 situations its instructions were not tuned on.
  It is one run on made-up claims, through Anthropic's own service. It does not test Amazon India, real claims or
  whether our reading of the policy is right.

### Gaps found in our own rules while writing it

Six situations where our rules disagreed with the policy wording were found and fixed on 2 January 2027. The old
30 claims and these 30 new ones give the same outcome, amounts and clauses as before. See
[the rule review](../policy-rule-review.md#six-gaps-fixed-2-january-2027).

## Reading the result

Each run gets its own private folder under `output/claim-trial/`, which is never uploaded. The file holds
every reply, its time, its reported size and a plain reason for each failure. If Amazon refuses a call, its own
short reason is shown and saved too, with the key removed.

**Read the explanations yourself.** The checks cover figures, the outcome and citations. They do not
check the sentences, so an explanation could still state something wrong.

A pass covers one run on made-up claims from one policy. It does not show that the agent is ready for real
patients, or that a second run would give the same result.
