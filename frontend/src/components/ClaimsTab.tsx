import { useState } from 'react'
import type { Claim, Decision } from '../types'
import { currentDecision, currentDraft, useAppState } from '../mockApi'

const FACT_LABELS: Record<string, string> = {
  claimedAmount: 'Claimed amount (EUR)',
  payoutAmount: 'Payout amount (EUR)',
  limit: 'Policy limit (EUR)',
  eventDate: 'Event date',
  peril: 'Peril',
  policyId: 'Policy',
  coverageId: 'Coverage',
  window: 'Event window',
  timezone: 'Event time zone',
  observedValue: 'Observed value',
  threshold: 'Trigger threshold',
  comparator: 'Comparator',
  unit: 'Unit',
  stationId: 'Weather station',
  distanceKm: 'Station distance (km)',
  duplicateOf: 'Duplicate of',
  originalOutcome: 'Original outcome',
  missingFields: 'Missing fields',
  candidatePolicyIds: 'Candidate policies',
  coveredPeril: 'Covered peril',
}

function formatValue(key: string, value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (Array.isArray(value)) {
    if (key === 'hourlyValues') return value.map((v) => (v === null ? 'null' : v)).join(', ')
    return value.join(', ')
  }
  if (typeof value === 'boolean') return value ? 'yes' : 'no'
  return String(value)
}

function outcomeLabel(outcome: string): string {
  return outcome.replace(/_/g, ' ')
}

function ClaimDetail({ claim, decision }: { claim: Claim; decision: Decision }) {
  const appState = useAppState()
  const draft = currentDraft(appState, claim)
  const history = appState.decisions
    .filter((item) => item.claimId === claim.claimId)
    .sort((a, b) => a.createdAt.localeCompare(b.createdAt))

  return (
    <div className="detail-stack">
      <div className="detail-head">
        <div>
          <h2>{claim.claimId}</h2>
          <p className="hint">
            {claim.channel} · received {claim.receivedAt} · from {claim.sender.name} &lt;
            {claim.sender.email}&gt;
          </p>
        </div>
        <span className={`badge outcome-${decision.outcome}`}>
          {outcomeLabel(decision.outcome)}
        </span>
      </div>

      <div className="detail-section">
        <h3>Decision explanation</h3>
        <p className="explanation">{decision.explanation}</p>
        <p className="hint">
          Primary reason <code>{decision.primaryReasonCode}</code>
          {decision.reasonCodes.length > 1 && (
            <>
              {' '}
              · all reasons:{' '}
              {decision.reasonCodes.map((code) => (
                <code key={code} className="reason-chip">
                  {code}
                </code>
              ))}
            </>
          )}
        </p>
      </div>

      <div className="detail-section">
        <h3>Decision facts</h3>
        <dl className="facts-grid">
          {Object.entries(decision.facts).map(([key, value]) => (
            <div key={key} className="fact">
              <dt>{FACT_LABELS[key] ?? key}</dt>
              <dd>{formatValue(key, value)}</dd>
            </div>
          ))}
        </dl>
      </div>

      <div className="detail-section">
        <h3>Evidence</h3>
        {decision.evidenceRefs.length === 0 ? (
          <p className="hint">No evidence references.</p>
        ) : (
          <ul className="evidence-list">
            {decision.evidenceRefs.map((ref) => (
              <li key={ref.label}>
                <code>{ref.label}</code> {ref.detail}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="detail-section">
        <h3>Draft email (analyst queue only)</h3>
        {draft ? (
          <div className="draft-preview">
            <p>
              <strong>To:</strong> {draft.to}
            </p>
            <p>
              <strong>Subject:</strong> {draft.subject}
            </p>
            <pre className="draft-body">{draft.body}</pre>
            <p className="hint">
              Key {draft.s3Key} · status {draft.status} · rendered by {draft.renderedBy}
            </p>
          </div>
        ) : (
          <p className="hint">No draft found for the current decision.</p>
        )}
      </div>

      <div className="detail-section">
        <h3>Audit record</h3>
        <dl className="facts-grid">
          <div className="fact">
            <dt>Decision ID</dt>
            <dd>{decision.decisionId}</dd>
          </div>
          <div className="fact">
            <dt>Origin</dt>
            <dd>{decision.origin}</dd>
          </div>
          <div className="fact">
            <dt>Policy version</dt>
            <dd>{decision.policyVersion ?? '—'}</dd>
          </div>
          <div className="fact">
            <dt>Rule version</dt>
            <dd>{decision.ruleVersion}</dd>
          </div>
          <div className="fact">
            <dt>Prompt version</dt>
            <dd>{decision.promptVersion}</dd>
          </div>
          <div className="fact">
            <dt>Model ID</dt>
            <dd>{decision.modelId}</dd>
          </div>
          <div className="fact">
            <dt>Weather response key</dt>
            <dd>{decision.weatherRawResponseKey ?? '—'}</dd>
          </div>
          <div className="fact">
            <dt>Review</dt>
            <dd>
              {decision.review
                ? `${decision.review.status} by ${decision.review.analystId}${
                    decision.review.note ? ` — ${decision.review.note}` : ''
                  }`
                : 'pending'}
            </dd>
          </div>
        </dl>
        {history.length > 1 && (
          <p className="hint">
            Decision history:{' '}
            {history
              .map(
                (item) =>
                  `${item.decisionId} (${item.origin}, ${item.outcome})${
                    item.supersedesDecisionId ? ` supersedes ${item.supersedesDecisionId}` : ''
                  }`,
              )
              .join(' → ')}
          </p>
        )}
      </div>

      <div className="detail-section">
        <h3>Source claim</h3>
        <p>
          <strong>{claim.subject ?? '(no subject)'}</strong>
        </p>
        <p className="claim-body">{claim.body}</p>
        {claim.facts && (
          <details>
            <summary>Extracted facts</summary>
            <pre className="json-block">{JSON.stringify(claim.facts, null, 2)}</pre>
          </details>
        )}
      </div>
    </div>
  )
}

export function ClaimsTab() {
  const appState = useAppState()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const selectedClaim =
    appState.claims.find((claim) => claim.claimId === selectedId) ??
    appState.claims[appState.claims.length - 1] ??
    null
  const selectedDecision = selectedClaim ? currentDecision(appState, selectedClaim) : null

  if (appState.claims.length === 0) {
    return (
      <section className="card">
        <h2>Claims</h2>
        <p className="hint">No claims yet. Submit a claim or load all sample claims.</p>
      </section>
    )
  }

  return (
    <div className="claims-layout">
      <section className="card claims-list-card">
        <div className="card-header">
          <h2>Claims ({appState.claims.length})</h2>
        </div>
        <div className="claims-list">
          {appState.claims.map((claim) => {
            const decision = currentDecision(appState, claim)
            return (
              <button
                type="button"
                key={claim.claimId}
                className={`claim-row ${selectedClaim?.claimId === claim.claimId ? 'active' : ''}`}
                onClick={() => setSelectedId(claim.claimId)}
              >
                <span className="claim-id">{claim.claimId}</span>
                <span className="claim-sender">{claim.sender.name}</span>
                <span className="claim-meta">
                  {claim.policyId ?? 'no policy'} · {claim.channel}
                </span>
                {decision && (
                  <span className={`badge outcome-${decision.outcome}`}>
                    {outcomeLabel(decision.outcome)}
                  </span>
                )}
                <span className="claim-reason">{decision?.primaryReasonCode ?? '—'}</span>
              </button>
            )
          })}
        </div>
      </section>

      <section className="card claims-detail-card">
        {selectedClaim && selectedDecision ? (
          <ClaimDetail claim={selectedClaim} decision={selectedDecision} />
        ) : (
          <p className="hint">Select a claim to see the decision.</p>
        )}
      </section>
    </div>
  )
}
