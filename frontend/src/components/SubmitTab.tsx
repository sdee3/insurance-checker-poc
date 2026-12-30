import { useState } from 'react'
import type { Channel, Claim } from '../types'
import {
  EXPECTED_DECISIONS,
  SAMPLE_CLAIMS,
  postClaim,
  useAppState,
} from '../api'
import { JsonBlock } from './JsonBlock'

type FormState = {
  claimId: string
  messageId: string
  receivedAt: string
  channel: Channel
  senderName: string
  senderEmail: string
  subject: string
  body: string
}

const EMPTY_FORM: FormState = {
  claimId: '',
  messageId: '',
  receivedAt: '',
  channel: 'web_form',
  senderName: '',
  senderEmail: '',
  subject: '',
  body: '',
}

function formFromSample(index: number): FormState {
  const sample = SAMPLE_CLAIMS[index]
  return {
    claimId: sample.claimId,
    messageId: sample.messageId ?? '',
    receivedAt: sample.receivedAt ?? '',
    channel: sample.channel,
    senderName: sample.sender.name,
    senderEmail: sample.sender.email,
    subject: sample.subject ?? '',
    body: sample.body,
  }
}

function outcomeLabel(outcome: string): string {
  return outcome.replace(/_/g, ' ')
}

export function SubmitTab() {
  const appState = useAppState()
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [lastClaim, setLastClaim] = useState<Claim | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const setField = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((current) => ({ ...current, [key]: value }))
  }

  const submit = async () => {
    if (!form.senderEmail.trim() || !form.body.trim()) {
      setError('Sender email and claim body are required.')
      return
    }
    setError('')
    setBusy(true)
    try {
      const claim = await postClaim({
        claimId: form.claimId || undefined,
        messageId: form.messageId || undefined,
        receivedAt: form.receivedAt || undefined,
        channel: form.channel,
        sender: { name: form.senderName || form.senderEmail, email: form.senderEmail.trim() },
        subject: form.subject || undefined,
        body: form.body.trim(),
      })
      setLastClaim(claim)
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : String(submitError))
    } finally {
      setBusy(false)
    }
  }

  const loadAllSamples = async () => {
    setError('')
    setBusy(true)
    try {
      // Send 001-007 first so the duplicate check for 008 sees claim 007.
      const first = await Promise.all(SAMPLE_CLAIMS.slice(0, 7).map((sample) => postClaim(sample)))
      const rest = await Promise.all(SAMPLE_CLAIMS.slice(7).map((sample) => postClaim(sample)))
      setLastClaim(rest[rest.length - 1] ?? first[first.length - 1] ?? null)
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : String(loadError))
    } finally {
      setBusy(false)
    }
  }

  const lastDecision = lastClaim
    ? appState.decisions.find((item) => item.decisionId === lastClaim.decisionId)
    : null
  const expected = lastClaim
    ? EXPECTED_DECISIONS.find((item) => item.claimId === lastClaim.claimId)
    : undefined
  const expectedReason = expected?.primaryReason ?? expected?.primaryReasonCode

  return (
    <div className="tab-grid">
      <section className="card">
        <div className="card-header">
          <h2>Send a claim request</h2>
          <button type="button" className="secondary" onClick={loadAllSamples} disabled={busy}>
            {busy ? 'Processing…' : 'Process all 10 sample claims'}
          </button>
        </div>
        <p className="hint">
          Calls <code>POST /claims</code> on the local AWS Emulator API Gateway. Step Functions runs
          the agent, policy, weather, trigger, and decision Tasks against the emulator resources.
        </p>

        <label className="field">
          <span>Load a sample claim</span>
          <select
            value=""
            onChange={(event) => {
              const index = Number(event.target.value)
              if (Number.isFinite(index) && event.target.value !== '') {
                setForm(formFromSample(index))
                setLastClaim(null)
              }
            }}
          >
            <option value="">Choose a fixture claim…</option>
            {SAMPLE_CLAIMS.map((sample, index) => {
              const expectation = EXPECTED_DECISIONS.find(
                (item) => item.claimId === sample.claimId,
              )
              const reason = expectation?.primaryReason ?? expectation?.primaryReasonCode
              return (
                <option key={sample.claimId} value={index}>
                  {sample.claimId} — {sample.channel} — expected {expectation?.outcome ?? 'n/a'}{' '}
                  ({reason ?? 'n/a'})
                </option>
              )
            })}
          </select>
        </label>

        <div className="field-row">
          <label className="field">
            <span>Channel</span>
            <select
              value={form.channel}
              onChange={(event) => setField('channel', event.target.value as Channel)}
            >
              <option value="web_form">web_form</option>
              <option value="email">email</option>
              <option value="broker_email">broker_email</option>
            </select>
          </label>
          <label className="field">
            <span>Sender name</span>
            <input
              value={form.senderName}
              onChange={(event) => setField('senderName', event.target.value)}
              placeholder="Elena Rossi"
            />
          </label>
          <label className="field">
            <span>Sender email</span>
            <input
              value={form.senderEmail}
              onChange={(event) => setField('senderEmail', event.target.value)}
              placeholder="elena.rossi@example.org"
            />
          </label>
        </div>

        <label className="field">
          <span>Subject</span>
          <input
            value={form.subject}
            onChange={(event) => setField('subject', event.target.value)}
            placeholder="Wedding claim"
          />
        </label>

        <label className="field">
          <span>Claim body</span>
          <textarea
            rows={5}
            value={form.body}
            onChange={(event) => setField('body', event.target.value)}
            placeholder="Describe the event, venue, date, peril, and claimed amount."
          />
        </label>

        {error && <p className="error">{error}</p>}

        <div className="actions">
          <button type="button" onClick={submit} disabled={busy}>
            Send POST /claims
          </button>
          <button
            type="button"
            className="secondary"
            onClick={() => {
              setForm(EMPTY_FORM)
              setLastClaim(null)
              setError('')
            }}
          >
            Clear form
          </button>
        </div>

        {lastClaim && lastDecision && (
          <div className="result-box">
            <h3>
              Response: {lastClaim.claimId} →{' '}
              <span className={`badge outcome-${lastDecision.outcome}`}>
                {outcomeLabel(lastDecision.outcome)}
              </span>
            </h3>
            <p className="hint">
              Primary reason <code>{lastDecision.primaryReasonCode}</code>
              {lastDecision.reasonCodes.length > 1 &&
                ` · supporting ${lastDecision.reasonCodes.slice(1).join(', ')}`}
            </p>
            <p>{lastDecision.explanation}</p>
            {expected ? (
              <p className={expected.outcome === lastDecision.outcome ? 'match-ok' : 'match-bad'}>
                Fixture expectation: {expected.outcome} ({expectedReason ?? 'n/a'}).{' '}
                {expected.outcome === lastDecision.outcome
                  ? 'Outcome matches.'
                  : 'Outcome differs from expectation.'}
              </p>
            ) : (
              <p className="hint">Custom submission. No fixture expectation.</p>
            )}
          </div>
        )}
      </section>

      <section className="card">
        <h2>API request log</h2>
        <p className="hint">Most recent 25 API Gateway calls.</p>
        {appState.requests.length === 0 && (
          <p className="hint">No requests yet. Send a claim to start.</p>
        )}
        <div className="request-log">
          {appState.requests.map((request) => (
            <details key={request.id} className="request-item">
              <summary>
                <span className={`method method-${request.method}`}>{request.method}</span>{' '}
                <code>{request.path}</code>{' '}
                <span className={`status status-${request.status}`}>{request.status}</span>{' '}
                <span className="request-time">{request.at.slice(11, 19)}</span>
              </summary>
              <div className="request-body">
                <div>
                  <h4>Request</h4>
                  <JsonBlock value={request.requestBody} maxHeight={220} />
                </div>
                <div>
                  <h4>Response</h4>
                  <JsonBlock value={request.responseBody} maxHeight={220} />
                </div>
              </div>
            </details>
          ))}
        </div>
      </section>
    </div>
  )
}
