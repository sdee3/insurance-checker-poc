import { useState } from 'react'
import { useAppState } from './api'
import { SubmitTab } from './components/SubmitTab'
import { ClaimsTab } from './components/ClaimsTab'
import { QueueTab } from './components/QueueTab'

type Tab = 'submit' | 'claims' | 'queue'

const OUTCOME_KEYS = ['pay', 'reject', 'request_information', 'refer_to_analyst', 'duplicate']

export default function App() {
  const appState = useAppState()
  const [tab, setTab] = useState<Tab>('submit')

  const latestDecisions = appState.claims
    .map((claim) => appState.decisions.find((item) => item.decisionId === claim.decisionId))
    .filter((decision): decision is NonNullable<typeof decision> => decision !== undefined)

  const queueCount = appState.claims.filter(
    (claim) => claim.status === 'awaiting_analyst_review',
  ).length

  const outcomeCounts = OUTCOME_KEYS.map((outcome) => ({
    outcome,
    count: latestDecisions.filter((decision) => decision.outcome === outcome).length,
  }))

  return (
    <div className="app">
      <header className="app-header">
        <div>
          <p className="eyebrow">Fairweather Insurance · Proof of concept</p>
          <h1>Claims checker dashboard</h1>
          <p className="subtitle">
            Send synthetic claims and inspect each deterministic decision, evidence record, and
            draft email.
          </p>
        </div>
        <div className="stats">
          <div className="stat">
            <span className="stat-value">{appState.claims.length}</span>
            <span className="stat-label">Claims processed</span>
          </div>
          <div className="stat">
            <span className="stat-value">{queueCount}</span>
            <span className="stat-label">Awaiting review</span>
          </div>
          <div className="stat">
            <span className="stat-value">
              {outcomeCounts.find((item) => item.outcome === 'pay')?.count ?? 0}
            </span>
            <span className="stat-label">Pay</span>
          </div>
          <div className="stat">
            <span className="stat-value">
              {outcomeCounts.find((item) => item.outcome === 'reject')?.count ?? 0}
            </span>
            <span className="stat-label">Reject</span>
          </div>
        </div>
      </header>

      <nav className="tabs" aria-label="Dashboard sections">
        <button
          type="button"
          className={tab === 'submit' ? 'active' : ''}
          onClick={() => setTab('submit')}
        >
          Submit claim
        </button>
        <button
          type="button"
          className={tab === 'claims' ? 'active' : ''}
          onClick={() => setTab('claims')}
        >
          Claims & decisions ({appState.claims.length})
        </button>
        <button
          type="button"
          className={tab === 'queue' ? 'active' : ''}
          onClick={() => setTab('queue')}
        >
          Analyst queue ({queueCount})
        </button>
      </nav>

      <main>
        {tab === 'submit' && <SubmitTab />}
        {tab === 'claims' && <ClaimsTab />}
        {tab === 'queue' && <QueueTab />}
      </main>

      <footer className="app-footer">
        Connected to the local AWS Emulator. Fixtures and rule thresholds are synthetic. No email or
        payment leaves the app.
      </footer>
    </div>
  )
}
