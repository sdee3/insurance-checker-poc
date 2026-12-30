# Risks and open questions

## Risks

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Synthetic weather differs from the trusted source | Fixture outcomes may not reflect real records. | Keep the provider adapter. Build the gold set from real historical observations. Label fixture results as synthetic. |
| Station microclimate or distance | A station far from the venue may not represent conditions at the venue. | The policy names the station and maximum distance. A station outside the limit goes to an analyst. Confirm the station basis in policy wording. |
| OpenWeather History API fields | The documented hourly response has `wind.speed` and `wind.deg`, not `wind.gust`. Some records return `rain.3h` instead of `rain.1h`. | Treat a missing gust or a 3-hour-only rain value as a data gap and refer to an analyst. Confirm the live response fields with the API key before the pilot. |
| Policy wording ambiguity | Threshold, aggregation, or window may be unclear. | Encode terms per policy with a version. Legal review of the term mapping. Do not parse terms from claim text. |
| Missing policy number and broker identity | Fallback match may link a claim to the wrong policy. | Require two signals or one strong identity signal. Ambiguous matches go to an analyst. Confirm broker mandates. |
| Duplicate false positives | A resend with new facts could close as duplicate. | Close only when no new fact exists. Link related claims. Refer a repeat with new facts to an analyst when the original is paid. |
| Prompt injection in claim email | An email could try to change rules or force approval. | Treat claim text as data. The agent has no tools and no decision power. The rules engine never reads free text. Schema-check output and verify quotes. |
| Personal data sent to LLM providers | Claim text may contain personal data. | Confirm an EU data processing agreement and no-training setting. Minimize text. OpenRouter routes to third-party providers, so get explicit approval before sending real claim data. |
| Automated decision rules and human accountability | Regulators and customers expect a human owner for claim decisions. | Every PoC decision goes to the analyst queue. The system drafts. The analyst owns the final decision. Complete a legal review before the pilot. |
| Payout model mismatch | Fairweather may pay actual loss up to a limit, not a fixed payout. | Confirm the payout model. Update the amount rule and fixtures if the model differs. |
| Language coverage | Claim emails may arrive in local languages across Europe. | PoC is English only. Validate model language coverage before rollout. |
| Multi-day event window errors | Measuring the wrong day can change the result. | The claim selects one covered window. Fixtures test day 2 only. Show the selected window and time zone in the decision. |
| Email channel failure | SES receipt rule or parse error may lose a claim. | Keep the raw email in S3. Use an SQS dead-letter queue. Requeue or refer failed messages to an analyst. |
| IAM gap hidden by the emulator | The emulator does not evaluate IAM, so an over-permissive policy may pass local tests. | Terraform creates real roles and policies. Run negative IAM tests on a real AWS account before production. |

## Open questions for Fairweather

Each question has a default assumption for the PoC. Confirm it or change it before the pilot.

| ID | Question | PoC default |
| --- | --- | --- |
| Q1 | Which licensed weather source and station set does Fairweather use today? Does it provide historical hourly observations with a stable station ID and a licence for claims? | A station-based historical API behind one adapter. Fixtures use synthetic values. |
| Q2 | What is the payout model? Fixed payout per trigger, or indemnity up to the policy limit? | Fixed payout per trigger. The claim amount must equal the payout and stay within the limit. |
| Q3 | Where do policies live, and what export format can the system consume? What is the policy version identifier? | Structured policy export with a version per policy. |
| Q4 | Which senders are authorized for a corporate policyholder? Is the finance team authorized by default? | Only listed contacts and broker contacts. Same-domain senders need confirmation. |
| Q5 | Which documents count as a valid claim? Do attachments or PDF claim forms need extraction? | Email body and form text only. Attachments are stored but not read. |
| Q6 | What is the notice deadline, and is late notice a rejection or an analyst decision? | Policy value, default 60 days. Late notice goes to an analyst. |
| Q7 | What approval threshold requires an analyst even when all checks pass? | Claims above €50,000 go to an analyst. |
| Q8 | What languages do claims arrive in, and which languages must the reply cover? | English only for the PoC. |
| Q9 | Which LLM providers are approved for real claim text? Is OpenRouter approved for local and PoC runs with a dedicated key? Which Bedrock model and Region on AWS? | Bedrock on AWS. OpenRouter for local and PoC with the provided key. Stub for tests. |
| Q10 | Who owns the SES domain identity and the claims mailbox? Which domain and reply address should the system use? | Claims domain in `ses_domain`. Outbound sending after analyst approval. |
| Q11 | Who sends the draft email to the claimant, and from which mailbox? | Analyst approves in the review page. Sending integration is a later step. |
| Q12 | Does the analyst work in the new review page or in an existing claims system? Is an integration needed? | Review page behind API Gateway for the PoC. |
| Q13 | What is the retention period for raw emails, source documents, drafts, and decisions? | Set with Fairweather before the pilot. No default assumed. |
| Q14 | Who signs off the gold set labels and the acceptance gate? | Senior analyst labels, claims lead resolves disputes, client signs the gate. |
| Q15 | What claim volume and peak daily intake should the PoC handle? | Low volume for the pilot. DynamoDB on-demand and Lambda scale without tuning. |
