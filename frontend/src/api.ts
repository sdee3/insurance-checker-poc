import { useSyncExternalStore } from 'react'
import type {
  AppState,
  Claim,
  ClaimInput,
  Decision,
  DraftEmail,
  Outcome,
  RequestLog,
} from './types'
import claimsJson from '../../fixtures/claims.json'
import expectedJson from '../../fixtures/expected-decisions.json'

export const SAMPLE_CLAIMS = claimsJson.claims as unknown as (ClaimInput & { claimId: string })[]
export const EXPECTED_DECISIONS = expectedJson.expected as unknown as {
  claimId: string
  outcome: Outcome
  primaryReason?: string
  primaryReasonCode?: string
}[]

type ClaimPayload = {
  claim: Claim
  decision: Decision | null
  decisions: Decision[]
  drafts: DraftEmail[]
}

let state: AppState = { claims: [], decisions: [], drafts: [], requests: [] }
let requestCounter = 1
const listeners = new Set<() => void>()

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

function getSnapshot(): AppState {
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

function upsert<T>(items: T[], incoming: T[], same: (a: T, b: T) => boolean): T[] {
  const next = [...items]
  for (const item of incoming) {
    const index = next.findIndex((existing) => same(existing, item))
    if (index >= 0) next[index] = item
    else next.push(item)
  }
  return next
}

function mergePayload(payload: Partial<ClaimPayload>): void {
  const decisions = payload.decisions ?? (payload.decision ? [payload.decision] : [])
  const drafts = payload.drafts ?? []
  setState({
    ...state,
    claims: payload.claim
      ? upsert(state.claims, [payload.claim], (a, b) => a.claimId === b.claimId)
      : state.claims,
    decisions: upsert(state.decisions, decisions, (a, b) => a.decisionId === b.decisionId),
    drafts: upsert(state.drafts, drafts, (a, b) => a.s3Key === b.s3Key),
  })
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  extraHeaders?: Record<string, string>,
  log = true,
): Promise<{ status: number; body: T }> {
  const headers: Record<string, string> = { ...(extraHeaders ?? {}) }
  if (body !== undefined) headers['content-type'] = 'application/json'
  const response = await fetch(`/api${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const text = await response.text()
  let parsed: unknown = null
  if (text) {
    try {
      parsed = JSON.parse(text)
    } catch {
      parsed = text
    }
  }
  if (log) logRequest(method, path, body ?? null, response.status, parsed)
  return { status: response.status, body: parsed as T }
}

async function waitForClaim(claimId: string): Promise<Claim> {
  const deadline = Date.now() + 45000
  while (Date.now() < deadline) {
    const { status, body } = await request<ClaimPayload>('GET', `/claims/${claimId}`, undefined, undefined, false)
    if (status === 200 && body?.claim) {
      const claim = body.claim
      if (claim.status !== 'received' && claim.status !== 'processing') {
        logRequest('GET', `/claims/${claimId}`, null, status, body)
        mergePayload(body)
        return claim
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 300))
  }
  throw new Error(`Timed out waiting for claim ${claimId}`)
}

// POST /claims
export async function postClaim(input: ClaimInput): Promise<Claim> {
  const messageId =
    input.messageId ??
    `web-${new Date().toISOString().slice(0, 10)}-${Math.random().toString(36).slice(2, 8)}`
  const response = await request<{ claimId?: string; error?: string }>(
    'POST',
    '/claims',
    { ...input, messageId },
    { 'Idempotency-Key': messageId },
  )
  if (response.status >= 400 || !response.body?.claimId) {
    throw new Error(response.body?.error ?? `POST /claims failed with HTTP ${response.status}`)
  }
  return waitForClaim(response.body.claimId)
}

// POST /analyst/claims/{claimId}/review
export async function postReview(
  claimId: string,
  body: {
    action: 'approve' | 'override'
    note?: string
    outcome?: Outcome
    draftBody?: string
  },
): Promise<Decision | null> {
  const response = await request<ClaimPayload & { error?: string }>(
    'POST',
    `/analyst/claims/${claimId}/review`,
    body,
  )
  if (response.status >= 400 || !response.body?.claim) return null
  mergePayload(response.body)
  return response.body.decision ?? null
}

export function currentDecision(appState: AppState, claim: Claim): Decision | null {
  return appState.decisions.find((item) => item.decisionId === claim.decisionId) ?? null
}

export function currentDraft(appState: AppState, claim: Claim): DraftEmail | null {
  return appState.drafts.find((item) => item.s3Key === claim.draftEmailKey) ?? null
}

export function resetApi(): void {
  state = { claims: [], decisions: [], drafts: [], requests: [] }
  requestCounter = 1
  for (const listener of listeners) listener()
}
