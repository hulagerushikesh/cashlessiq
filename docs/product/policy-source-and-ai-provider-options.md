# Policy source and AI provider: options

26 December 2026, corrected the same day and updated on 27 December. Nothing here is bought or switched on, and the agent stays
inactive. Prices and availability were read on this date and change often.

> **Correction.** The first version recommended Gemini 3.5 Flash in Mumbai at about ₹4 per claim, and
> the owner agreed to it on that basis. That was wrong. Google processes Gemini in India only for
> customers who [reserve capacity](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/provisioned-throughput/szpt.md.txt).
> The smallest reservation lists at about ₹1.3 lakh for a week or ₹3 lakh for a month. Pay-per-use Gemini runs
> only on [global, US or EU](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/3-5-flash) endpoints.
> The policy source is unaffected and its exact wording is now loaded.

> **Update, 27 December.** The owner chose Claude Haiku 5.5 on Amazon in India. The connection is built
> and rehearsed offline with canned answers. It has never contacted Amazon, and the agent stays off.

## Recommendation

1. **Policy source:** use the New India Assurance Arogya Sanjeevani wording that the owner already
   checked. Replace it with the customer's own policy when there is a pilot customer.
2. **AI provider:** build for Claude Haiku 5.5 on Amazon, processed in India and paid per use.
   Compare it with an OpenAI model on the same Amazon service before any real use.

Both can be built and rehearsed offline for ₹0 with made-up claims and canned answers. The first
real AI call needs its own approval.

## What the AI does here

The fixed rules decide the outcome and every rupee. The AI only explains that result to a human
reviewer and cites the clauses. It cannot deny a claim, and an answer that changes a number is
rejected. So the provider matters most for privacy, accurate copying, citations and speed, and
less for raw reasoning power.

## Decision 1: where the policy text comes from

**Decided 26 December: option A.** The exact wording of the ten clauses is now in the app's policy
template, replacing placeholders.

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

**Decided 27 December: Claude Haiku 5.5 on Amazon, processed in India.**

### Comparison

Cost per claim assumes 8,000 tokens in, 3,000 out and ₹100 to the dollar. Today's requests are 9
to 13 KB with the exact clause text, roughly 3,000 to 4,000 tokens; the rest is margin. No call was made.

| Option | Processed in India? | Price per million tokens, in / out | Per claim | 30 test claims |
| --- | --- | --- | ---: | ---: |
| Gemini 3.5 Flash or Flash-Lite, reserved in Mumbai | [Yes](https://docs.cloud.google.com/gemini/platform/resources/data-residency.md.txt) | [$7.85 an hour for a week, or $4.07 for a month](https://cloud.google.com/vertex-ai/generative-ai/pricing) | - | about ₹1.3 lakh minimum |
| Gemini 3.5 Flash, pay per use | **No**: global, US or EU | $1.50 / $9 global | ₹3.9 | ₹117 |
| **Claude Haiku 5.5, Amazon India** (build first) | [Yes, since 15 December](https://aws.amazon.com/about-aws/whats-new/2026/12/bedrock-claude-haiku-india-cris/) | [$0.11 / $0.55](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrockFoundationModels/current/ap-south-1/index.json) | ₹0.3 | ₹8 |
| Claude Sonnet 5, Amazon India | [Yes, Mumbai and Hyderabad](https://aws.amazon.com/about-aws/whats-new/2026/09/claude-region-expansion-in-sk/) | $2.20 / $11 * | ₹5.1 | ₹152 |
| OpenAI GPT-5.6 Terra or Luna, Amazon India (compare) | [Yes](https://aws.amazon.com/about-aws/whats-new/2026/08/amazon-bedrock-openai-india-v1/) | Not checked | - | - |
| Newest Gemini (3.8 Flash) | No | $1.50 / $7.50 from 1 January | ₹3.5 | ₹104 |
| Newest Claude (Opus 5.6) from Anthropic | No India option listed | [$4 / $20](https://platform.claude.com/docs/en/about-claude/pricing.md) | ₹9.2 | ₹276 |
| Snowflake Cortex, used in the hackathon | Not checked | Needs a paid account; the trial was due to end in October | - | - |

\* Anthropic's list price plus the 10% it states for regional endpoints. Amazon's own India price
was not confirmed for Sonnet 5. The Haiku 5.5 price is from Amazon's own Mumbai price list, read on
27 December. Taxes are extra.

### Why Amazon in India first

- It is the only option found that is both processed in India and paid per use, so a small test costs
  rupees, not lakhs.
- Claude and OpenAI models sit behind the same Amazon service, so two makers can be compared with one
  account and one connection.
- **The catch:** it needs a new Amazon account and billing, which only the owner can create. The rest
  of the project stays on Google Cloud.

**The alternative** is pay-per-use Gemini on the existing Google account, with processing outside
India. That is fine for made-up claims, but would have to be replaced or reserved before real ones.

### What is still open

- **Amazon's own India price** is confirmed for Haiku 5.5 only.
- **Which kind of access key to use.** Amazon advises short-lived keys. A long-lived one is simpler for a
  single test but must be deleted straight after it.
- **Quality is unknown.** The hackathon agent got 27 of 30 outcomes right but cited only 55% of the
  expected clauses. That was a different design, so it only tells us what to measure.
- **Speed is unknown.** The hackathon agent averaged 41 seconds. The current agent allows 8 seconds
  at most for the AI's own answer, and that limit will not be raised to make a model fit.

This comparison was written by Claude, which is made by Anthropic, whose model is now the one
recommended for the first build. Treat that with care: the choice should rest on the 30-claim test.

### What the Amazon connection does

- **It stays in India.** It accepts one address, Amazon's Mumbai endpoint, and one model name, the India
  version of Haiku 5.5. Amazon's [model page](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-5-5.html)
  lists only Mumbai and Hyderabad as places that version can run. The worldwide version is refused.
- **It asks once.** There is no retry, no redirect and no switch to another model.
- **It refuses anything unexpected:** a declined, cut-off, slow or garbled reply, a different model, a
  changed amount, or a missing or made-up clause. A declined or cut-off reply is still recorded with its
  size, because it may be charged.
- **It checks the answer format itself.** Amazon can enforce a format, but
  [preparing a new one can take about 90 seconds](https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.html),
  far beyond the 8-second limit.

**What Amazon keeps.** Its [abuse-detection page](https://docs.aws.amazon.com/bedrock/latest/userguide/abuse-detection.html)
names the models whose prompts it stores for up to 30 days, and Haiku 5.5 is not among them. Amazon also has a
["none" setting](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html) that blocks retention,
with a legal exception for child-abuse material. Use that setting from the first call, and leave Amazon's
optional prompt logging off. Its written terms still need review before real claims.

## Steps after a decision

| Step | Cost | Approval |
| --- | --- | --- |
| 1. Load the exact clause text with page and fingerprint | ₹0 | **Done 26 December** |
| 2. Build the provider connection and rehearse it with canned answers, including refusals, slow and garbled replies | ₹0 | **Done 27 December** |
| 3. Run the 30 made-up claims through Haiku, then through a second model | About ₹8 for Haiku; second model to be priced; plus any machine time | Separate approval, with a spending cap |
| 4. Build an agent-enabled release and test it in the private preview | To be estimated | Separate approval |

Step 2 covers the request, the address, the reply checker and the one-attempt safety record. The installed
release does not contain it yet. The [test program for step 3](claim-trial.md) is also built, with a spending
cap. It has only been rehearsed. A paid run needs the owner's Amazon account and separate approval.

**Pass mark proposed for step 3:** all 30 amounts and outcomes copied exactly, every expected clause
cited, no made-up clause, and every answer inside the time limit. Fewer than that means the agent
stays off.

Real patient claims would still need a customer contract, legal advice, the provider's data
terms in writing, and the production gates in
[the agent controller guide](../../deploy/agent-controller/README.md).
