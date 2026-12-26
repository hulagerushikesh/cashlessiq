# Policy source and AI provider: options

26 December 2026. Written for the owner's decision. Nothing here is chosen, bought or switched
on, and the agent stays inactive. Prices and availability were read on this date and change often.

## Recommendation

1. **Policy source:** use the New India Assurance Arogya Sanjeevani wording that the owner already
   checked. Replace it with the customer's own policy when there is a pilot customer.
2. **AI provider:** build for Gemini 3.5 Flash on Google Cloud, processed in Mumbai. Compare it
   with Claude Haiku 5.5 on Amazon before any real use.

Both can be built and rehearsed offline for ₹0 with made-up claims and canned answers. The first
real AI call needs its own approval.

## What the AI does here

The fixed rules decide the outcome and every rupee. The AI only explains that result to a human
reviewer and cites the clauses. It cannot deny a claim, and an answer that changes a number is
rejected. So the provider matters most for privacy, accurate copying, citations and speed, and
less for raw reasoning power.

## Decision 1: where the policy text comes from

The app's current policy template holds placeholders ("Synthetic reference ... verify original
policy wording"), so the agent has no real clause text to explain yet.

| Option | Good | Not good | Cost |
| --- | --- | --- | --- |
| **A. One public wording: New India Arogya Sanjeevani** (recommended now) | The owner checked and signed off its rules on 29 September. The file on the insurer's site today is byte for byte the same, and the product page shows the same product number (`NIAHLIP25044V022425`) | One product only | ₹0 |
| B. Public wordings from several insurers | Shows that the product handles more than one policy | Each needs its own reading, sign-off and permission check | ₹0, plus review time |
| **C. The customer's own policy** (recommended for a pilot) | It is the text that really governs their claims, supplied under a contract | Needs a customer first | Part of the pilot |
| D. Text from aggregator sites, or written by an AI | Fast | Wrong or outdated wording cannot be traced. Not recommended | - |

**Permission.** The insurer's [terms page](https://www.newindia.co.in/terms-and-conditions) allows
free reproduction when it is accurate, not misleading and names the source. Third-party material is
excluded. That is enough for private testing. Get a lawyer's view before a commercial release.

**How it would work.** Store the exact clause text with its page, the file's fingerprint and the
product number. Two people approve it, as the app already requires. Check the insurer's file again
before each release, and stop if it has changed.

## Decision 2: which AI provider

### The privacy rules that shape the choice

- Insurance rules in force since January 2025 require insurers to keep records of policies and
  claims [in data centres in India only](https://taxguru.in/corporate-law/irdai-maintenance-information-regulated-entities-sharing-information-authority-regulations-2025.html).
  The text covers where records are **kept**. It does not clearly settle whether an AI may
  **process** them abroad, or how the rule applies to a claims administrator.
- Most duties under India's data protection rules start in
  [mid-May 2027](https://www.barandbench.com/law-firms/view-point/meity-notifies-final-digital-personal-data-protection-rules-2025).

Processing in India avoids the open question, so it is treated as a requirement for real claims.
This is a reading of public sources, not legal advice.

### Comparison

Cost per claim assumes 8,000 tokens in, 3,000 out and ₹100 to the dollar. Today's requests are 8
to 12 KB, roughly 3,000 to 4,000 tokens; the rest allows for real clause text. No call was made.

| Option | Processed in India? | Price per million tokens, in / out | Per claim | 30 test claims |
| --- | --- | --- | ---: | ---: |
| **Gemini 3.5 Flash, Google Mumbai** (build first) | [Yes](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/data-residency) | [$1.65 / $9.90](https://cloud.google.com/vertex-ai/generative-ai/pricing) | ₹4.3 | ₹129 |
| Gemini 3.5 Flash-Lite, Google Mumbai | Yes | $0.33 / $2.75 | ₹1.1 | ₹33 |
| **Claude Haiku 5.5, Amazon India** (compare) | [Yes, since 15 December](https://aws.amazon.com/about-aws/whats-new/2026/12/bedrock-claude-haiku-india-cris/) | $0.11 / $0.55 * | ₹0.3 | ₹8 |
| Claude Sonnet 5, Amazon India | [Yes, Mumbai and Hyderabad](https://aws.amazon.com/about-aws/whats-new/2026/09/claude-region-expansion-in-sk/) | $2.20 / $11 * | ₹5.1 | ₹152 |
| Newest Gemini (3.8 Flash) | No | $1.50 / $7.50 from 1 January | ₹3.5 | ₹104 |
| Newest Claude (Opus 5.6) from Anthropic | No India option listed | [$4 / $20](https://platform.claude.com/docs/en/about-claude/pricing.md) | ₹9.2 | ₹276 |
| Snowflake Cortex, used in the hackathon | Not checked | Needs a paid account; the trial was due to end in October | - | - |

\* Anthropic's list price plus the 10% it states for regional endpoints. Amazon's own India price
was not confirmed.

### Why Gemini in Mumbai first

- The project already runs on Google Cloud, with sign-in that needs no stored key. Amazon would
  mean a new account, new billing and a second set of access rules.
- Google says it [does not train on customer data](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/vertex-ai-zero-data-retention)
  without permission.
- The cost difference is small at test volumes. At 10,000 claims a month it would be about ₹43,000
  against ₹2,500 for Haiku, which is why Haiku should be compared before real use.

### What is still open with it

- **Google may log prompts to check for abuse**, and its page describes no switch for that. Resolve
  this with Google before real claims. Short-term caching (up to 24 hours) can be switched off.
- **The newest Gemini models are not offered with India processing**, so this choice stays a
  generation behind.
- **Quality is unknown.** The hackathon agent got 27 of 30 outcomes right but cited only 55% of the
  expected clauses. That was a different design, so it only tells us what to measure.
- **Speed is unknown.** The hackathon agent averaged 41 seconds. The current agent has 38 seconds
  for its whole run, and that limit will not be raised to make a model fit.

This comparison was written by Claude, which is made by Anthropic, one of the providers listed. The
choice should rest on the 30-claim test, not on this page.

## Steps after a decision

| Step | Cost | Approval |
| --- | --- | --- |
| 1. Load the exact clause text with page, fingerprint and two-person approval | ₹0 | This decision |
| 2. Build the provider connection and rehearse it with canned answers, including refusals, slow and garbled replies | ₹0 | This decision |
| 3. Run the 30 made-up claims through the chosen model, then through Haiku | Under ₹200 for both, plus any machine time | Separate approval, with a spending cap |
| 4. Build an agent-enabled release and test it in the private preview | To be estimated | Separate approval |

The agent currently speaks only Snowflake's format, so step 2 is real work: a new fixed address, a
new reply checker, a new release and the same rehearsals as before.

**Pass mark proposed for step 3:** all 30 amounts and outcomes copied exactly, every expected clause
cited, no made-up clause, and every answer inside the time limit. Fewer than that means the agent
stays off.

Real patient claims would still need a customer contract, legal advice, Google's or Amazon's data
terms in writing, and the production gates in
[the agent controller guide](../../deploy/agent-controller/README.md).
