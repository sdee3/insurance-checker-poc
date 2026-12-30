import { useSyncExternalStore } from 'react'
import { applyAnalystOverride, assessClaim } from './engine'
import type {
  AppState,
  Claim,
  ClaimInput,
  Decision,
  DraftEmail,
  Outcome,
  Policy,
  RequestLog,
  WeatherStation,
} from './types'
import policiesJson from '../../fixtures/policies.json'
import weatherJson from '../../fixtures/weather.json'
import claimsJson from '../../fixtures/claims.json'
import expectedJson from '../../fixtures/expected-decisions.json'

export const POLICIES = policiesJson.policies as unknown as Policy[]
export const STATIONS = weatherJson.stations as unknown as WeatherStation[]
export const SAMPLE_CLAIMS = claimsJson.claims as unknown as (ClaimInput & { claimId: string })[]
export const EXPECTED_DECISIONS = expectedJson.expected as unknown as {
  claimId: string
  outcome: Outcome
  primaryReason?: string
  primaryReasonCode?: string
}[]

let state: AppState = { claims: [], decisions: [], drafts: [], requests: [] }
let requestCounter = 1
const listeners = new Set<() => void>()

export function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function getSnapshot(): AppState {
  return state
}

export function useAppState(): AppState {
  return useSyncExternalStore(subscribe, getSnapshot)
}

function setState(next: AppState): void {
  state = next
  for (const listener of listeners) listener()
}

function logRequest(
  method: string,
  path: string,
  requestBody: unknown,
  status: number,
  responseBody: unknown,
): void {
  const entry: RequestLog = {
    id: requestCounter++,
    method,
    path,
    requestBody,
    status,
    responseBody,
    at: new Date().toISOString(),
  }
  setState({ ...state, requests: [entry, ...state.requests].slice(0, 25) })
}

function nextClaimId(): string {
  const max = state.claims.reduce((highest, claim) => {
    const number = Number(claim.claimId.split('-').pop())
    return Number.isFinite(number) && number > highest ? number : highest
  }, 0)
  return `CLM-2026-${String(max + 1).padStart(3, '0')}`
}

// POST /claims
export function postClaim(input: ClaimInput): Claim {
  const existingByMessage =
    input.messageId !== undefined
      ? state.claims.find((claim) => claim.messageId === input.messageId)
      : undefined
  if (existingByMessage) {
    logRequest('POST', '/claims', input, 200, {
      claimId: existingByMessage.claimId,
      status: existingByMessage.status,
      idempotentReplay: true,
    })
    return existingByMessage
  }

  const claimId = input.claimId ?? nextClaimId()
  const receivedAt = input.receivedAt ?? new Date().toISOString()
  const messageId = input.messageId ?? `web-${receivedAt.slice(0, 10)}-${claimId.slice(-3)}`
  const baseClaim: Claim = {
    claimId,
    channel: input.channel,
    messageId,
    receivedAt,
    sender: input.sender,
    subject: input.subject ?? null,
    body: input.body,
    status: 'processing',
    facts: null,
    policyId: null,
    coverageId: null,
    decisionId: null,
    duplicateOf: null,
    draftEmailKey: null,
    processingError: null,
  }

  const assessment = assessClaim(baseClaim, {
    policies: POLICIES,
    stations: STATIONS,
    existingClaims: state.claims,
    existingDecisions: state.decisions,
  })
  const claim: Claim = { ...baseClaim, ...assessment.claimPatch }
  const nextState: AppState = {
    ...state,
    claims: [...state.claims, claim],
    decisions: [...state.decisions, assessment.decision],
    drafts: [...state.drafts, assessment.draft],
  }
  setState(nextState)
  logRequest('POST', '/claims', input, 202, {
    claimId: claim.claimId,
    status: claim.status,
    decisionId: assessment.decision.decisionId,
    outcome: assessment.decision.outcome,
    primaryReasonCode: assessment.decision.primaryReasonCode,
  })
  return claim
}

// POST /analyst/claims/{claimId}/review
export function postReview(
  claimId: string,
  body: {
    action: 'approve' | 'override'
    note?: string
    outcome?: Outcome
    draftBody?: string
  },
): Decision | null {
  const claim = state.claims.find((item) => item.claimId === claimId)
  const original = state.decisions.find((item) => item.decisionId === claim?.decisionId)
  if (!claim || !original) {
    logRequest('POST', `/analyst/claims/${claimId}/review`, body, 404, {
      error: 'claim not found',
    })
    return null
  }
  const result = applyAnalystOverride(
    original,
    body.action,
    body.note ?? '',
    body.outcome,
    claim,
    state.decisions,
  )
  const decisions = state.decisions.map((item) =>
    item.decisionId === original.decisionId ? result.updatedOriginal : item,
  )
  let drafts: DraftEmail[] = state.drafts.map((draft) => {
    if (draft.decisionId !== original.decisionId) return draft
    return {
      ...draft,
      body: body.draftBody ?? draft.body,
      status: body.action === 'approve' ? 'approved' : 'superseded',
    } as DraftEmail
  })
  let finalDecision = result.decision
  if (body.action === 'override' && result.draft) {
    drafts = [...drafts, result.draft]
  }
  const claims = state.claims.map((item) =>
    item.claimId === claimId
      ? {
          ...item,
          status: 'approved' as const,
          decisionId: finalDecision.decisionId,
          draftEmailKey: finalDecision.draftEmailKey,
        }
      : item,
  )
  setState({
    ...state,
    claims,
    decisions: [...decisions, ...(body.action === 'override' ? [finalDecision] : [])],
    drafts,
  })
  logRequest('POST', `/analyst/claims/${claimId}/review`, body, 200, {
    claimId,
    decisionId: finalDecision.decisionId,
    outcome: finalDecision.outcome,
    review: finalDecision.review,
  })
  return finalDecision
}

export function currentDecision(appState: AppState, claim: Claim): Decision | null {
  return appState.decisions.find((item) => item.decisionId === claim.decisionId) ?? null
}

export function currentDraft(appState: AppState, claim: Claim): DraftEmail | null {
  return appState.drafts.find((item) => item.s3Key === claim.draftEmailKey) ?? null
}

export function resetMockApi(): void {
  state = { claims: [], decisions: [], drafts: [], requests: [] }
  requestCounter = 1
  for (const listener of listeners) listener()
}
