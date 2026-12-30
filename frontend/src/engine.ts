import type {
  Claim,
  ClaimStatus,
  Coverage,
  Decision,
  DraftEmail,
  ExtractedFact,
  Facts,
  Outcome,
  Peril,
  Policy,
  WeatherStation,
} from './types'

export const RULE_VERSION = 'rules-v1'
export const PROMPT_VERSION = 'extract-v1'
export const MODEL_ID = 'stub/extract-v1'
export const CONFIDENCE_MIN = 0.85
export const HIGH_VALUE_AMOUNT = 50000

const MONTHS: Record<string, string> = {
  january: '01',
  february: '02',
  march: '03',
  april: '04',
  may: '05',
  june: '06',
  july: '07',
  august: '08',
  september: '09',
  october: '10',
  november: '11',
  december: '12',
}

const STOP_WORDS = new Set(['in', 'at', 'the', 'of', 'on', 'and', 'de', 'near'])

function tokens(text: string): string[] {
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9\s]/g, ' ')
    .split(/\s+/)
    .filter((word) => word.length > 1 && !STOP_WORDS.has(word))
}

function sentences(text: string): string[] {
  return text
    .split(/(?<=[.!?])\s+/)
    .map((part) => part.trim())
    .filter(Boolean)
}

function sentenceWith(text: string, needle: string): string {
  const lower = needle.toLowerCase()
  return sentences(text).find((part) => part.toLowerCase().includes(lower)) ?? text.trim()
}

function emptyFact<T>(): ExtractedFact<T> {
  return { value: null, confidence: 0, evidenceQuote: '' }
}

function fact<T>(value: T, evidenceQuote: string): ExtractedFact<T> {
  return { value, confidence: 0.95, evidenceQuote }
}

function venueCandidates(policy: Policy): string[] {
  return [policy.venue.name, ...policy.venue.aliases]
}

export function venueMatches(policy: Policy, body: string): boolean {
  const words = new Set(tokens(body))
  return venueCandidates(policy).some((candidate) => {
    const candidateTokens = tokens(candidate)
    return candidateTokens.length > 0 && candidateTokens.every((word) => words.has(word))
  })
}

function extractVenue(body: string, policies: Policy[]): ExtractedFact<string> {
  let best: { label: string; score: number } | null = null
  for (const policy of policies) {
    for (const candidate of venueCandidates(policy)) {
      const candidateTokens = tokens(candidate)
      const words = new Set(tokens(body))
      if (candidateTokens.length > 0 && candidateTokens.every((word) => words.has(word))) {
        if (!best || candidateTokens.length > best.score) {
          best = { label: candidate, score: candidateTokens.length }
        }
      }
    }
  }
  if (!best) return emptyFact<string>()
  return fact(best.label, sentenceWith(body, tokens(best.label)[0]))
}

function extractDate(body: string): ExtractedFact<string> {
  const named = body.match(
    /\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})\b/i,
  )
  if (named) {
    const day = named[1].padStart(2, '0')
    const month = MONTHS[named[2].toLowerCase()]
    const value = `${named[3]}-${month}-${day}`
    return fact(value, sentenceWith(body, named[0]))
  }
  const iso = body.match(/\b(\d{4}-\d{2}-\d{2})\b/)
  if (iso) return fact(iso[1], sentenceWith(body, iso[0]))
  return emptyFact<string>()
}

function extractAmount(body: string): ExtractedFact<number> {
  const match = body.match(/€\s*(\d[\d,]*(?:\.\d+)?)/)
  if (!match) return emptyFact<number>()
  const value = Number(match[1].replace(/,/g, ''))
  if (!Number.isFinite(value)) return emptyFact<number>()
  return fact(value, sentenceWith(body, match[0]))
}

function extractPeril(body: string): ExtractedFact<Peril> {
  const rain = body.match(/\b(rain|rained|raining|rainfall)\b/i)
  const wind = body.match(/\b(wind|windy|gusts?)\b/i)
  const candidates = [rain, wind].filter((match): match is RegExpMatchArray => match !== null)
  if (candidates.length === 0) return emptyFact<Peril>()
  candidates.sort((a, b) => (a.index ?? 0) - (b.index ?? 0))
  const first = candidates[0]
  const peril: Peril = /rain/i.test(first[0]) ? 'rain' : 'wind_gust'
  return fact(peril, sentenceWith(body, first[0]))
}

export function extractFacts(body: string, policies: Policy[]): Facts {
  const policyNumber = body.match(/\bFW-\d{4}-\d{3}\b/i)
  return {
    policyNumber: policyNumber
      ? fact(policyNumber[0].toUpperCase(), sentenceWith(body, policyNumber[0]))
      : emptyFact<string>(),
    venue: extractVenue(body, policies),
    eventDate: extractDate(body),
    peril: extractPeril(body),
    claimedAmount: extractAmount(body),
  }
}

function domainOf(email: string): string {
  return email.split('@')[1]?.toLowerCase() ?? ''
}

function policyDomains(policy: Policy): string[] {
  const domains = new Set<string>()
  if (policy.policyholder.emailDomain) domains.add(policy.policyholder.emailDomain.toLowerCase())
  for (const contact of policy.policyholder.authorizedContacts) {
    if (contact.includes('@')) domains.add(domainOf(contact))
  }
  if (policy.broker) {
    domains.add(policy.broker.emailDomain.toLowerCase())
    for (const contact of policy.broker.authorizedContacts) {
      if (contact.includes('@')) domains.add(domainOf(contact))
    }
  }
  return [...domains]
}

function listedContacts(policy: Policy): string[] {
  return [
    ...policy.policyholder.authorizedContacts,
    ...(policy.broker?.authorizedContacts ?? []),
  ].map((contact) => contact.toLowerCase())
}

export type PolicyResolution =
  | { kind: 'policy'; policy: Policy }
  | { kind: 'ambiguous'; candidates: Policy[] }
  | { kind: 'not_found' }
  | { kind: 'conflict'; policy: Policy }

export function resolvePolicy(
  facts: Facts,
  senderEmail: string,
  policies: Policy[],
): PolicyResolution {
  const statedNumber = facts.policyNumber.value
  if (statedNumber) {
    const policy = policies.find((item) => item.policyId === statedNumber)
    if (policy) {
      const venueConflict =
        facts.venue.value !== null && !venueMatches(policy, facts.venue.evidenceQuote)
      const date = facts.eventDate.value
      const dateConflict =
        date !== null && (date < policy.event.startDate || date > policy.event.endDate)
      if (venueConflict || dateConflict) return { kind: 'conflict', policy }
      return { kind: 'policy', policy }
    }
  }

  const email = senderEmail.toLowerCase()
  const domain = domainOf(email)
  const date = facts.eventDate.value
  const candidates = policies.filter((policy) => {
    const listed = listedContacts(policy).includes(email)
    if (listed) return true
    const signals = [
      policyDomains(policy).includes(domain),
      venueMatches(policy, facts.venue.evidenceQuote || ''),
      date !== null && date >= policy.event.startDate && date <= policy.event.endDate,
    ].filter(Boolean).length
    return signals >= 2
  })

  if (candidates.length === 0) return { kind: 'not_found' }
  if (candidates.length > 1) return { kind: 'ambiguous', candidates }
  return { kind: 'policy', policy: candidates[0] }
}

function pickCoverage(policy: Policy, peril: Peril | null): Coverage | null {
  if (policy.coverages.length === 1) return policy.coverages[0]
  if (peril) return policy.coverages.find((coverage) => coverage.peril === peril) ?? null
  return null
}

function haversineKm(
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number,
): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180
  const dLat = toRad(lat2 - lat1)
  const dLon = toRad(lon2 - lon1)
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2
  return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
}

function meetsComparator(value: number, comparator: Coverage['comparator'], threshold: number): boolean {
  if (comparator === '>') return value > threshold
  if (comparator === '>=') return value >= threshold
  if (comparator === '<') return value < threshold
  return value <= threshold
}

function hourlyWindow(window: { start: string; end: string }): { date: string; hours: number[] } {
  const startHour = Number(window.start.slice(11, 13))
  const endHour = Number(window.end.slice(11, 13))
  const date = window.start.slice(0, 10)
  const hours: number[] = []
  for (let hour = startHour; hour < endHour; hour += 1) hours.push(hour)
  return { date, hours }
}

function textSimilarity(a: string, b: string): number {
  const setA = new Set(tokens(a))
  const setB = new Set(tokens(b))
  if (setA.size === 0 || setB.size === 0) return 0
  let shared = 0
  for (const word of setA) if (setB.has(word)) shared += 1
  return shared / (setA.size + setB.size - shared)
}

function missingFields(policy: Policy, facts: Facts): string[] {
  const missing: string[] = []
  const check = (name: string, value: ExtractedFact<unknown>) => {
    if (value.value === null || value.confidence < CONFIDENCE_MIN) missing.push(name)
  }
  check('claimedAmount', facts.claimedAmount)
  if (policy.event.startDate !== policy.event.endDate) check('eventDate', facts.eventDate)
  if (policy.coverages.length > 1) check('peril', facts.peril)
  return missing
}

export type AssessmentContext = {
  policies: Policy[]
  stations: WeatherStation[]
  existingClaims: Claim[]
  existingDecisions: Decision[]
}

export type Assessment = {
  decision: Decision
  draft: DraftEmail
  claimPatch: Pick<
    Claim,
    'facts' | 'policyId' | 'coverageId' | 'decisionId' | 'duplicateOf' | 'draftEmailKey' | 'status'
  >
}

function buildExplanation(
  outcome: Outcome,
  reasonCodes: string[],
  policy: Policy | null,
  details: Record<string, unknown>,
): string {
  const policyId = policy?.policyId ?? 'none'
  const payout = typeof details.payoutAmount === 'number' ? details.payoutAmount : null
  const observed = typeof details.observedValue === 'number' ? details.observedValue : null
  const threshold = typeof details.threshold === 'number' ? details.threshold : null
  const unit = typeof details.unit === 'string' ? details.unit : ''
  const next = 'Next action: an analyst must review the draft email in the queue.'

  if (outcome === 'pay') {
    return `Outcome: pay. Policy ${policyId} pays EUR ${payout ?? 0}. The observed value ${observed} ${unit} meets the trigger ${details.comparator} ${threshold} ${unit}. ${next}`
  }
  if (outcome === 'duplicate') {
    return `Outcome: duplicate. This submission repeats claim ${details.duplicateOf} with no new fact. ${next}`
  }
  if (outcome === 'request_information') {
    const fields = Array.isArray(details.missingFields)
      ? (details.missingFields as string[]).join(', ')
      : ''
    if (reasonCodes[0] === 'sender_not_verified') {
      return `Outcome: request information. The sender domain matches policy ${policyId}, but the address is not a listed contact. Ask for contact confirmation. ${next}`
    }
    if (reasonCodes[0] === 'policy_not_identified') {
      return `Outcome: request information. No single policy matches the claim. Ask for the policy number or more event details. ${next}`
    }
    return `Outcome: request information. The claim is missing material fields: ${fields || 'none listed'}. ${next}`
  }
  if (outcome === 'reject') {
    if (reasonCodes[0] === 'trigger_not_met') {
      return `Outcome: reject. The observed value ${observed} ${unit} does not meet the trigger ${details.comparator} ${threshold} ${unit} on policy ${policyId}. ${next}`
    }
    if (reasonCodes[0] === 'peril_not_covered') {
      return `Outcome: reject. Policy ${policyId} does not cover the claimed peril. Covered peril: ${details.coveredPeril}. ${next}`
    }
    if (reasonCodes[0] === 'event_not_covered') {
      return `Outcome: reject. The claim date ${details.eventDate} is outside the policy period or event dates for policy ${policyId}. ${next}`
    }
    if (reasonCodes[0] === 'outside_event_window') {
      return `Outcome: reject. The claimed date ${details.eventDate} has no covered event window on policy ${policyId}. ${next}`
    }
    return `Outcome: reject. Reason: ${reasonCodes[0]}. ${next}`
  }
  const checks: Record<string, string> = {
    amount_exceeds_limit: `The claimed amount EUR ${details.claimedAmount} is above the policy limit EUR ${details.limit}.`,
    high_value_claim: `The claimed amount EUR ${details.claimedAmount} is above EUR ${HIGH_VALUE_AMOUNT}.`,
    sender_not_verified: 'The sender address is not a listed contact.',
    ambiguous_policy_match: 'More than one active policy matches the venue and date.',
    policy_conflict: 'The policy number conflicts with the venue or event date.',
    sender_unknown: 'The sender domain does not match the policy or broker.',
    venue_mismatch: 'The stated venue clearly differs from the policy venue.',
    late_notification: 'The claim arrived after the notice deadline.',
    amount_mismatch: 'The claimed amount differs from the coverage payout amount.',
    conflicting_evidence: 'Two sources conflict on a material fact.',
    weather_data_incomplete: 'The weather record has missing hourly values in the event window.',
    weather_station_too_far: 'The weather station is outside the policy maximum distance.',
    conflicting_weather: 'Weather sources conflict or units do not match.',
    processing_error: 'A system failure prevented a safe decision.',
  }
  const reasons = reasonCodes
    .map((code) => checks[code] ?? `Reason: ${code}.`)
    .join(' ')
  return `Outcome: refer to analyst. Policy ${policyId}. ${reasons} ${next}`
}

function renderDraft(
  claim: Claim,
  decisionId: string,
  outcome: Outcome,
  explanation: string,
): DraftEmail {
  const subjectPrefix: Record<Outcome, string> = {
    pay: 'Claim accepted for payment review',
    reject: 'Claim decision',
    request_information: 'More information needed for your claim',
    refer_to_analyst: 'Claim under review',
    duplicate: 'Claim already received',
  }
  const baseSubject = claim.subject ? claim.subject.replace(/^(re:\s*)/i, '') : 'Your claim'
  const subject = `${subjectPrefix[outcome]}: ${baseSubject}`
  const body = [
    `Dear ${claim.sender.name},`,
    '',
    `We refer to your claim (${claim.claimId}).`,
    '',
    explanation,
    '',
    'Fairweather Insurance claims team',
  ].join('\n')
  return {
    draftId: `DRF-${claim.claimId}-${decisionId}`,
    claimId: claim.claimId,
    decisionId,
    templateId: 'decision-email-v1',
    to: claim.sender.email,
    subject,
    body,
    s3Key: `drafts/${claim.claimId}/${decisionId}.json`,
    status: 'draft',
    renderedBy: 'template',
  }
}

export function assessClaim(claim: Claim, ctx: AssessmentContext): Assessment {
  const facts = extractFacts(claim.body, ctx.policies)
  const resolution = resolvePolicy(facts, claim.sender.email, ctx.policies)

  const policy = 'policy' in resolution ? resolution.policy : null
  const reasonCodes: string[] = []
  let outcome: Outcome | null = null
  let coverage: Coverage | null = null
  const details: Record<string, unknown> = {
    claimedAmount: facts.claimedAmount.value,
    eventDate: facts.eventDate.value,
    peril: facts.peril.value,
  }
  const evidenceRefs: { label: string; detail: string }[] = []
  const addFactEvidence = (name: string, value: ExtractedFact<unknown>) => {
    if (value.value !== null) {
      evidenceRefs.push({
        label: `claim.${name}`,
        detail: `${String(value.value)} — "${value.evidenceQuote}" (confidence ${value.confidence})`,
      })
    }
  }
  addFactEvidence('claimedAmount', facts.claimedAmount)
  addFactEvidence('eventDate', facts.eventDate)
  addFactEvidence('peril', facts.peril)
  addFactEvidence('venue', facts.venue)
  addFactEvidence('policyNumber', facts.policyNumber)

  const finish = () => {
    if (!outcome) outcome = 'refer_to_analyst'
    const decisionId = `DEC-${claim.claimId}-auto`
    const primaryReasonCode = reasonCodes[0]
    const explanation = buildExplanation(outcome, reasonCodes, policy, details)
    const draft = renderDraft(claim, decisionId, outcome, explanation)
    const decision: Decision = {
      decisionId,
      claimId: claim.claimId,
      origin: 'auto',
      supersedesDecisionId: null,
      outcome,
      primaryReasonCode,
      reasonCodes: [...new Set(reasonCodes)],
      policyId: policy?.policyId ?? null,
      coverageId: coverage?.coverageId ?? null,
      policyVersion: policy?.policyVersion ?? null,
      facts: details,
      evidenceRefs,
      explanation,
      weatherRawResponseKey:
        typeof details.weatherRawResponseKey === 'string'
          ? details.weatherRawResponseKey
          : null,
      draftEmailKey: draft.s3Key,
      ruleVersion: RULE_VERSION,
      promptVersion: PROMPT_VERSION,
      modelId: MODEL_ID,
      createdAt: new Date().toISOString(),
      review: null,
    }
    const status: ClaimStatus =
      outcome === 'duplicate' ? 'duplicate' : 'awaiting_analyst_review'
    return {
      decision,
      draft,
      claimPatch: {
        facts,
        policyId: policy?.policyId ?? null,
        coverageId: coverage?.coverageId ?? null,
        decisionId: decision.decisionId,
        duplicateOf: typeof details.duplicateOf === 'string' ? details.duplicateOf : null,
        draftEmailKey: draft.s3Key,
        status,
      },
    }
  }

  if (resolution.kind === 'not_found') {
    reasonCodes.push('policy_not_identified')
    outcome = 'request_information'
    return finish()
  }
  if (resolution.kind === 'ambiguous') {
    reasonCodes.push('ambiguous_policy_match')
    outcome = 'refer_to_analyst'
    details.candidatePolicyIds = resolution.candidates.map((item) => item.policyId)
    details.limit = null
    return finish()
  }
  if (resolution.kind === 'conflict') {
    reasonCodes.push('policy_conflict')
    outcome = 'refer_to_analyst'
    return finish()
  }

  const matchedPolicy = resolution.policy
  details.policyId = matchedPolicy.policyId
  details.limit = matchedPolicy.limit

  if (matchedPolicy.status !== 'active') {
    reasonCodes.push('policy_inactive')
    outcome = 'reject'
    return finish()
  }

  coverage = pickCoverage(matchedPolicy, facts.peril.value)
  if (coverage) {
    details.coverageId = coverage.coverageId
    details.payoutAmount = coverage.payoutAmount
    details.threshold = coverage.threshold
    details.comparator = coverage.comparator
    details.unit = coverage.unit
  }

  const senderEmail = claim.sender.email.toLowerCase()
  const listed = listedContacts(matchedPolicy).includes(senderEmail)
  const knownDomain = policyDomains(matchedPolicy).includes(domainOf(senderEmail))

  // Step 1: duplicate submission with the same facts and no new information.
  const duplicateOf = ctx.existingClaims.find((existing) => {
    if (existing.claimId === claim.claimId || existing.duplicateOf) return false
    const existingDecision = ctx.existingDecisions.find(
      (item) => item.decisionId === existing.decisionId,
    )
    if (!existingDecision || existingDecision.outcome === 'duplicate') return false
    if (existingDecision.policyId !== matchedPolicy.policyId) return false
    if (existing.sender.email.toLowerCase() !== senderEmail) return false
    const sameFacts =
      existingDecision.facts.claimedAmount === facts.claimedAmount.value &&
      existingDecision.facts.eventDate === facts.eventDate.value &&
      existingDecision.facts.peril === facts.peril.value
    // Token overlap on short claim text; the semantic threshold is 0.90.
    return sameFacts && textSimilarity(existing.body, claim.body) >= 0.5
  })
  if (duplicateOf) {
    reasonCodes.push('duplicate_submission')
    outcome = 'duplicate'
    details.duplicateOf = duplicateOf.claimId
    details.originalOutcome =
      ctx.existingDecisions.find((item) => item.decisionId === duplicateOf.decisionId)?.outcome ??
      null
    return finish()
  }

  // Step 3: referral triggers.
  if (!knownDomain) {
    reasonCodes.push('sender_unknown')
  }
  if (facts.venue.value !== null && !venueMatches(matchedPolicy, claim.body)) {
    reasonCodes.push('venue_mismatch')
  }
  const eventEnd = new Date(`${matchedPolicy.event.endDate}T23:59:59Z`).getTime()
  const received = new Date(claim.receivedAt).getTime()
  const deadlineDays = (received - eventEnd) / 86400000
  if (Number.isFinite(deadlineDays) && deadlineDays > matchedPolicy.noticeDeadlineDays) {
    reasonCodes.push('late_notification')
  }
  const claimedAmount = facts.claimedAmount.value
  if (claimedAmount !== null) {
    if (claimedAmount > matchedPolicy.limit) {
      reasonCodes.push('amount_exceeds_limit')
    } else if (coverage && claimedAmount !== coverage.payoutAmount) {
      reasonCodes.push('amount_mismatch')
    }
    if (claimedAmount > HIGH_VALUE_AMOUNT) reasonCodes.push('high_value_claim')
  }
  const senderNotVerified = knownDomain && !listed
  if (senderNotVerified) reasonCodes.push('sender_not_verified')
  if (reasonCodes.length > 0) {
    outcome = 'refer_to_analyst'
    return finish()
  }

  // Step 4: completeness and sender check.
  const missing = missingFields(matchedPolicy, facts)
  if (missing.length > 0) {
    reasonCodes.push('missing_material_field')
    outcome = 'request_information'
    details.missingFields = missing
    return finish()
  }

  // Step 5: coverage checks.
  if (!coverage || (facts.peril.value !== null && coverage.peril !== facts.peril.value)) {
    reasonCodes.push('peril_not_covered')
    outcome = 'reject'
    details.coveredPeril = matchedPolicy.coverages.map((item) => item.peril).join(', ')
    return finish()
  }
  const eventDate = facts.eventDate.value ?? matchedPolicy.event.startDate
  details.eventDate = eventDate
  if (eventDate < matchedPolicy.event.startDate || eventDate > matchedPolicy.event.endDate) {
    reasonCodes.push('event_not_covered')
    outcome = 'reject'
    return finish()
  }
  const window = coverage.windows.find((item) => item.start.slice(0, 10) === eventDate)
  if (!window) {
    reasonCodes.push('outside_event_window')
    outcome = 'reject'
    return finish()
  }
  details.window = `${window.start.slice(11, 16)}–${window.end.slice(11, 16)} on ${eventDate}`
  details.timezone = matchedPolicy.event.timezone

  // Step 6: weather verification.
  details.weatherRawResponseKey = `weather-cache/${matchedPolicy.policyId}/${eventDate}.json`
  const station = ctx.stations.find((item) => item.stationId === coverage!.weather.stationId)
  if (!station) {
    reasonCodes.push('weather_data_incomplete')
    outcome = 'refer_to_analyst'
    return finish()
  }
  details.stationId = station.stationId
  const distanceKm = haversineKm(
    matchedPolicy.venue.latitude,
    matchedPolicy.venue.longitude,
    station.latitude,
    station.longitude,
  )
  details.distanceKm = Number(distanceKm.toFixed(1))
  if (distanceKm > coverage.weather.maxDistanceKm) {
    reasonCodes.push('weather_station_too_far')
    outcome = 'refer_to_analyst'
    return finish()
  }
  if (station.metric !== coverage.metric || station.unit !== coverage.unit) {
    reasonCodes.push('conflicting_weather')
    outcome = 'refer_to_analyst'
    return finish()
  }
  const { date, hours } = hourlyWindow(window)
  const dayValues = station.days[date]
  if (!dayValues) {
    reasonCodes.push('weather_data_incomplete')
    outcome = 'refer_to_analyst'
    return finish()
  }
  const hourly = hours.map((hour) => dayValues[hour] ?? null)
  details.hourlyValues = hourly
  if (hourly.some((value) => value === null)) {
    reasonCodes.push('weather_data_incomplete')
    outcome = 'refer_to_analyst'
    return finish()
  }
  const numbers = hourly as number[]
  const observed =
    coverage.aggregation === 'sum'
      ? numbers.reduce((total, value) => total + value, 0)
      : Math.max(...numbers)
  details.observedValue = Number(observed.toFixed(2))
  evidenceRefs.push({
    label: 'weather.observations',
    detail: `${station.stationId} hours ${hours[0]}:00–${hours[hours.length - 1]}:00: ${numbers.join(', ')}`,
  })
  evidenceRefs.push({
    label: 'weather.aggregate',
    detail: `${coverage.aggregation} = ${details.observedValue} ${coverage.unit}`,
  })

  // Step 7: trigger comparison.
  if (meetsComparator(observed, coverage.comparator, coverage.threshold)) {
    outcome = 'pay'
    reasonCodes.push('trigger_met')
    details.payoutAmount = coverage.payoutAmount
  } else {
    outcome = 'reject'
    reasonCodes.push('trigger_not_met')
    details.payoutAmount = 0
  }
  return finish()
}

export function applyAnalystOverride(
  original: Decision,
  action: 'approve' | 'override',
  note: string,
  overrideOutcome: Outcome | undefined,
  claim: Claim,
  existingDecisions: Decision[],
): { decision: Decision; draft: DraftEmail | null; updatedOriginal: Decision } {
  const now = new Date().toISOString()
  if (action === 'approve') {
    return {
      decision: original,
      draft: null,
      updatedOriginal: {
        ...original,
        review: { status: 'approved', analystId: 'analyst-1', note, decidedAt: now },
      },
    }
  }
  const outcome = overrideOutcome ?? original.outcome
  const nextNumber = existingDecisions.filter((item) => item.origin === 'analyst').length + 1
  const decisionId = `DEC-${claim.claimId}-analyst-${nextNumber}`
  const explanation = `Outcome: ${outcome}. Analyst override of ${original.decisionId}. Note: ${note || 'No note given.'}`
  const draft = renderDraft(claim, decisionId, outcome, explanation)
  const decision: Decision = {
    ...original,
    decisionId,
    origin: 'analyst',
    supersedesDecisionId: original.decisionId,
    outcome,
    primaryReasonCode: 'analyst_override',
    reasonCodes: ['analyst_override', ...original.reasonCodes],
    explanation,
    draftEmailKey: draft.s3Key,
    createdAt: now,
    review: { status: 'overridden', analystId: 'analyst-1', note, decidedAt: now },
  }
  return {
    decision,
    draft,
    updatedOriginal: {
      ...original,
      review: { status: 'overridden', analystId: 'analyst-1', note, decidedAt: now },
    },
  }
}
