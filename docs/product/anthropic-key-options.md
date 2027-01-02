# Where the product gets its Anthropic access: options

2 January 2027. **The owner chose option A the same day.** Its
[offline part is built](../architecture/agent-source-mapping.md#a-10-minute-anthropic-pass-with-no-stored-key--2-january-2027)
and connected to the protected handoff, but switched off. No account, rule or key has been created, and nothing has been
bought. Prices and rules were read on this date; check them again before relying on them. This covers **made-up claims only**, until Amazon in India replies.

## Recommendation

**Option A: store no key at all.** The test server proves who it is, and Anthropic gives it a pass that lasts about
10 minutes. There is no lasting key to leak, copy into a backup or remember to change. The server already has the kind of
Google identity this needs.

If setup on Anthropic's side does not work, use option B.

## The options

| | How it works | Good | Not good | Cost of keeping it |
| --- | --- | --- | --- | --- |
| **A. No stored key** (recommended) | Google vouches for the server. Anthropic checks that and [issues a short pass](https://platform.claude.com/docs/en/manage-claude/wif-providers/gcp) | Nothing lasting to steal. Each pass ends by itself. Amazon offers a similar route | Most building work. One more call to Anthropic before each claim, which can fail or be slow | ₹0 expected. Anthropic's pages name no charge |
| **B. Key in Google's secret store** | The owner creates a key and puts it in [Secret Manager](https://cloud.google.com/secret-manager/pricing), kept in Mumbai. The server reads it when needed | Simple and well understood. Can be limited to one server identity | A lasting key exists and must be changed on a schedule. Reads of the key are [not logged unless that is turned on](https://docs.cloud.google.com/logging/docs/audit/configure-data-access), which may cost extra | ₹0 for the first 6 stored versions and 10,000 reads a month across the billing account, then about ₹6 a month per version |
| **C. Key in a file on the server** | The owner types a key into a locked file on the server | Least building work | Stays on the disk and can end up in disk copies and backups. No record of who read it. Easy to forget | ₹0 |
| **D. The owner's own sign-in** | What the paid tests used | Already works for tests on the Mac | Tied to one person, and it runs out. Not suitable for a server | ₹0 |

Claude's own charges are separate and the same for all four: at most about ₹5.42 for 30 made-up claims.
Rupee figures use ₹100 to the dollar, rounded up on purpose.

## What is true for every option

- **Use a separate Anthropic workspace for CashlessIQ, with a low monthly limit.** Anthropic allows a
  [monthly spending limit per workspace](https://platform.claude.com/docs/en/manage-claude/workspaces). Its page does
  not say whether a limit can be slightly overshot, so keep the prepaid balance small and automatic top-up off.
- **Other programs on the server must not get the access.** In A and B, any program that can reach the server's Google
  identity could ask for it. Only the small protected step that hands over the pass may do so, and the build must test
  that the others are refused.
- **The product still sends one claim per pass, never retries, and refuses claims not marked as made up.**
- **The access is never written** to the code, logs, backups or a chat message.
- **It can be stopped quickly.** For A, remove the rule on Anthropic's side. For B and C, disable the key. How fast
  either takes effect is not stated, so a live test should measure it.

## Not suitable for real claims

Anthropic's own service offers only ["global" or "us"](https://platform.claude.com/docs/en/manage-claude/data-residency)
for where a claim is processed. India is not a choice. Keeping the key safely does not change that.

## When Amazon replies

Amazon can also accept a [Google-vouched identity](https://docs.aws.amazon.com/STS/latest/APIReference/API_AssumeRoleWithWebIdentity.html)
instead of stored keys, and can make [passes that last up to 12 hours](https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys-generate.html).
So the idea behind option A should carry over, though Amazon's side needs its own setup, code and tests. We have not
tried it, and Amazon still blocks the account.

## What option A would take

1. **Done, free, offline:** the step that asks for a pass is built and tested with canned replies, including a wrong
   server, a pass that is too long or too wide, a slow answer and other programs asking. A wrong workspace can only be
   tested live, because Anthropic's reply does not name the workspace. The protected handoff now fetches the pass
   itself, only for an approval that names these exact identifiers, and refuses a pasted key. The installed programs
   [passed a full online rehearsal](../architecture/agent-source-mapping.md#a-10-minute-anthropic-pass-with-no-stored-key--2-january-2027)
   on 2 January 2027 with canned replies, after it exposed and we fixed one fault in saving the answer.
2. **Owner, free:** in the Claude Console, create the CashlessIQ workspace and its monthly limit, then connect the
   server's Google identity under "Workload identity". This needs the admin role. It accepts one exact server identity,
   with passes limited to 10 minutes and to the permission `workspace:inference`. The product refuses a pass that is
   longer or can do more, such as the `workspace:developer` permission shown in Anthropic's example.
3. **Paid, needs its own approval:** upgrade the preview, start the server for a short window and test it live. A
   separate quote will give the cost, duration and stop plan.

Step 1 does not commit the owner to steps 2 or 3.

## Technical notes

- The preview server `ciq-private-test` already has its own attached identity,
  `ciq-preview-runtime@cashlessiq-dev-rush.iam.gserviceaccount.com`. The separate history server has none and needs none.
- Google identity token audience: `https://api.anthropic.com`. Match both `sub` (the identity's numeric ID) and `email`.
  Exchange at `POST https://api.anthropic.com/v1/oauth/token`, with `token_lifetime_seconds` 600.
  See [Workload Identity Federation](https://platform.claude.com/docs/en/manage-claude/workload-identity-federation).
- The result is sent as `Authorization: Bearer`, as the connection does today.
  [Ordinary API keys may be sent the same way](https://platform.claude.com/docs/en/manage-claude/api-keys), so B and C
  need no new header. An earlier note said they did; that was wrong and is corrected. We have not tried one live.
- The pass must be obtained in the protected root step and handed over as `provider_token`. The child process that
  calls the model must not reach Google's metadata address. Secret Manager is not enabled on the project today.
