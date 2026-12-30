import { useState } from 'react'
import type { Claim, Decision, Outcome } from '../types'
import { currentDecision, currentDraft, postReview, useAppState } from '../api'

const OUTCOMES: Outcome[] = [
  'pay',
  'reject',
  'request_information',
  'refer_to_analyst',
  'duplicate',
]

function outcomeLabel(outcome: string): string {
  return outcome.replace(/_/g, ' ')
}

function QueueItem({ claim, decision }: { claim: Claim; decision: Decision }) {
  const appState = useAppState()
  const draft = currentDraft(appState, claim)
  const [draftBody, setDraftBody] = useState(draft?.body ?? '')
  const [note, setNote] = useState('')
  const [overrideOutcome, setOverrideOutcome] = useState<Outcome>(decision.outcome)

  const approve = async () => {
    await postReview(claim.claimId, { action: 'approve', note, draftBody })
    setNote('')
  }

  const override = async () => {
    if (!note.trim()) return
    await postReview(claim.claimId, {
      action: 'override',
      note: note.trim(),
      outcome: overrideOutcome,
    })
    setNote('')
  }

  return (
    <article className="queue-item">
      <div className="queue-head">
        <div>
          <h3>
            {claim.claimId}{' '}
            <span className={`badge outcome-${decision.outcome}`}>
              {outcomeLabel(decision.outcome)}
            </span>
          </h3>
          <p className="hint">
            {claim.policyId ?? 'no policy'} · {claim.sender.name} &lt;{claim.sender.email}&gt; ·{' '}
            {decision.primaryReasonCode}
          </p>
        </div>
      </div>

      <p className="explanation">{decision.explanation}</p>

      <label className="field">
        <span>Draft email to claimant (held until approval)</span>
        <textarea
          rows={6}
          value={draftBody}
          onChange={(event) => setDraftBody(event.target.value)}
        />
      </label>

      <label className="field">
        <span>Review note (required for an override)</span>
        <input
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder="Reason for approval or override"
        />
      </label>

      <div className="actions">
        <button type="button" onClick={approve}>
          Approve and queue email
        </button>
        <select
          value={overrideOutcome}
          onChange={(event) => setOverrideOutcome(event.target.value as Outcome)}
        >
          {OUTCOMES.map((outcome) => (
            <option key={outcome} value={outcome}>
              {outcomeLabel(outcome)}
            </option>
          ))}
        </select>
        <button type="button" className="secondary" onClick={override} disabled={!note.trim()}>
          Override outcome
        </button>
      </div>
    </article>
  )
}

export function QueueTab() {
  const appState = useAppState()
  const queue = appState.claims
    .filter((claim) => claim.status === 'awaiting_analyst_review')
    .map((claim) => ({ claim, decision: currentDecision(appState, claim) }))
    .filter(
      (item): item is { claim: Claim; decision: Decision } => item.decision !== null,
    )
  const reviewed = appState.claims.filter((claim) => claim.status === 'approved')

  return (
    <div className="tab-grid single">
      <section className="card">
        <h2>Analyst queue ({queue.length})</h2>
        <p className="hint">
          Every decision waits here. Approve the draft, or override the outcome with a note. An
          override appends a new decision record and keeps the automatic record unchanged.
        </p>
        {queue.length === 0 && (
          <p className="hint">No claims await review. Submit a claim first.</p>
        )}
        <div className="queue-list">
          {queue.map(({ claim, decision }) => (
            <QueueItem key={`${claim.claimId}-${decision.decisionId}`} claim={claim} decision={decision} />
          ))}
        </div>
      </section>

      {reviewed.length > 0 && (
        <section className="card">
          <h2>Reviewed claims ({reviewed.length})</h2>
          <ul className="reviewed-list">
            {reviewed.map((claim) => {
              const decision = currentDecision(appState, claim)
              return (
                <li key={claim.claimId}>
                  <code>{claim.claimId}</code> · {decision?.outcome ?? 'n/a'} ·{' '}
                  {decision?.review?.status ?? 'reviewed'}
                  {decision?.review?.note ? ` — ${decision.review.note}` : ''}
                </li>
              )
            })}
          </ul>
        </section>
      )}
    </div>
  )
}
