export type Channel = 'web_form' | 'email' | 'broker_email'

export type Outcome =
  | 'pay'
  | 'reject'
  | 'request_information'
  | 'refer_to_analyst'
  | 'duplicate'

export type Peril = 'rain' | 'wind_gust'
export type Metric = 'rainfall_mm' | 'max_wind_gust_kmh'
export type Aggregation = 'sum' | 'max'
export type Comparator = '>' | '>=' | '<' | '<='
export type ClaimStatus =
  | 'received'
  | 'processing'
  | 'awaiting_analyst_review'
  | 'approved'
  | 'sent'
  | 'duplicate'
  | 'failed'

export type Coverage = {
  coverageId: string
  peril: Peril
  metric: Metric
  aggregation: Aggregation
  comparator: Comparator
  threshold: number
  unit: string
  payoutAmount: number
  windows: { start: string; end: string }[]
  weather: { stationId: string; maxDistanceKm: number }
}

export type Policy = {
  policyId: string
  policyVersion: string
  status: 'active' | 'cancelled'
  policyholder: {
    name: string
    emailDomain?: string
    authorizedContacts: string[]
  }
  broker: {
    name: string
    emailDomain: string
    authorizedContacts: string[]
  } | null
  venue: {
    name: string
    address: string
    latitude: number
    longitude: number
    aliases: string[]
  }
  event: {
    name: string
    startDate: string
    endDate: string
    timezone: string
  }
  policyPeriod: { startDate: string; endDate: string }
  noticeDeadlineDays: number
  currency: string
  limit: number
  coverages: Coverage[]
}

export type WeatherStation = {
  stationId: string
  stationName: string
  latitude: number
  longitude: number
  timezone: string
  metric: Metric
  unit: string
  days: Record<string, (number | null)[]>
}

export type ExtractedFact<T> = {
  value: T | null
  confidence: number
  evidenceQuote: string
}

export type Facts = {
  policyNumber: ExtractedFact<string>
  venue: ExtractedFact<string>
  eventDate: ExtractedFact<string>
  peril: ExtractedFact<Peril>
  claimedAmount: ExtractedFact<number>
}

export type ClaimInput = {
  claimId?: string
  channel: Channel
  messageId?: string
  receivedAt?: string
  sender: { name: string; email: string }
  subject?: string
  body: string
}

export type Claim = {
  claimId: string
  channel: Channel
  messageId: string
  receivedAt: string
  sender: { name: string; email: string }
  subject: string | null
  body: string
  status: ClaimStatus
  facts: Facts | null
  policyId: string | null
  coverageId: string | null
  decisionId: string | null
  duplicateOf: string | null
  draftEmailKey: string | null
  processingError: string | null
}

export type Review = {
  status: 'approved' | 'overridden'
  analystId: string
  note: string
  decidedAt: string
}

export type Decision = {
  decisionId: string
  claimId: string
  origin: 'auto' | 'analyst'
  supersedesDecisionId: string | null
  outcome: Outcome
  primaryReasonCode: string
  reasonCodes: string[]
  policyId: string | null
  coverageId: string | null
  policyVersion: string | null
  facts: Record<string, unknown>
  evidenceRefs: { label: string; detail: string }[]
  explanation: string
  weatherRawResponseKey: string | null
  draftEmailKey: string | null
  ruleVersion: string
  promptVersion: string
  modelId: string
  createdAt: string
  review: Review | null
}

export type DraftEmail = {
  draftId: string
  claimId: string
  decisionId: string
  templateId: string
  to: string
  subject: string
  body: string
  s3Key: string
  status: 'draft' | 'approved' | 'sent' | 'superseded'
  renderedBy: 'template'
}

export type RequestLog = {
  id: number
  method: string
  path: string
  requestBody: unknown
  status: number
  responseBody: unknown
  at: string
}

export type AppState = {
  claims: Claim[]
  decisions: Decision[]
  drafts: DraftEmail[]
  requests: RequestLog[]
}
