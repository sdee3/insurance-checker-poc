# Fairweather claims checker dashboard

React, Vite, and TypeScript demo frontend for the claims checker PoC.

The dashboard uses the synthetic fixtures in `../fixtures/`. It sends requests through the Vite `/api` proxy to the local AWS Emulator API Gateway. The emulator runs Step Functions, the Lambda tasks, DynamoDB, and S3. No request goes to AWS, email, or a payment provider.

## Commands

```bash
pnpm install
pnpm dev
```

Open the local URL that Vite prints.

```bash
pnpm build
pnpm lint
```

## What to demo

Start the emulator and apply Terraform as in `../docs/local-aws-emulator.md` before you start the dashboard.

1. Open **Submit claim** and select a fixture claim, or press **Process all 10 sample claims**.
2. Press **Send POST /claims** and read the decision outcome, primary reason, and fixture comparison.
3. Expand the request log to show the mock API request and response.
4. Open **Claims & decisions** to inspect facts, evidence quotes, the weather calculation, the draft email, and the audit record.
5. Open **Analyst queue** to approve the draft or override the outcome with a note. An override appends a new decision record.

## Files

| Path | Purpose |
| --- | --- |
| `src/api.ts` | Fetch client for the emulator API Gateway, polling, state store, request log, and fixture imports. |
| `src/engine.ts` | Reference copy of the deterministic rules ported to `service/engine.py`. |
| `src/types.ts` | Domain and API types from `docs/data-model.md`. |
| `src/components/` | Submit, claims, analyst queue, and JSON views. |

Dashboard state stays in browser memory. A page reload clears the page, not the emulator data. Restart the dev server after a change to `vite.config.ts`.
