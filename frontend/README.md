# Fairweather claims checker dashboard

React, Vite, and TypeScript demo frontend for the claims checker PoC.

The dashboard uses the synthetic fixtures in `../fixtures/`. A local mock API runs the deterministic decision rules in the browser. No request goes to AWS, email, or a payment provider.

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

1. Open **Submit claim** and select a fixture claim, or press **Process all 10 sample claims**.
2. Press **Send POST /claims** and read the decision outcome, primary reason, and fixture comparison.
3. Expand the request log to show the mock API request and response.
4. Open **Claims & decisions** to inspect facts, evidence quotes, the weather calculation, the draft email, and the audit record.
5. Open **Analyst queue** to approve the draft or override the outcome with a note. An override appends a new decision record.

## Files

| Path | Purpose |
| --- | --- |
| `src/engine.ts` | Deterministic rules, stub fact extraction, policy matching, weather check, trigger comparison, and draft email template. |
| `src/mockApi.ts` | In-memory mock API, request log, and fixture imports. |
| `src/types.ts` | Domain and API types from `docs/data-model.md`. |
| `src/components/` | Submit, claims, analyst queue, and JSON views. |

State stays in memory. A page reload clears all claims, decisions, and reviews.
