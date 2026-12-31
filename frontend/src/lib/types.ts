export type Severity = 'low' | 'medium' | 'high' | 'critical'
export type Role = 'admin' | 'police' | 'forensic' | 'org_officer' | 'legal' | 'analyst'
export type Origin = 'demo' | 'live' | 'simulation' | 'test' | 'synthetic' | 'public' | 'feed'
export type Phase = 'containment' | 'evidence' | 'notification' | 'investigation' | 'recovery' | 'closure'

export interface Org { id: string; name: string; kind: string; state: string; city: string; is_demo: boolean; generated?: boolean; active?: boolean; users?: number; incidents?: number; contact_email?: string }
export interface Person { id: string; name: string; title: string; role: Role; role_label: string; org: string; org_id: string; is_demo: boolean; can_lead?: boolean }
export interface Me extends Person { email: string; organization: Org; permissions: string[]; onboarded: boolean; must_change_password: boolean; public_key: string }
export interface Account extends Person { email: string; active: boolean; created_at: string; must_change_password: boolean; google: boolean }

export interface Incident {
  id: string | null; reference: string; title: string; category: string; severity: Severity; status: string; visibility?: string
  state: string; city: string; lat: number; lng: number; org: { id: string | null; name: string; kind: string }; assignee: Person | null
  origin: Origin; occurred_at: string; created_at?: string; redacted: boolean
}
export interface Indicator { id?: string; type: string; value: string }
export interface Reason { kind: string; type?: string; value?: string; text: string }
export interface Task { id: string; phase: Phase; title: string; detail: string; status: 'pending' | 'in_progress' | 'done'; org: Org | null; assignee: Person | null; completed_by: Person | null; completed_at: string | null; incident?: Incident }
export interface Progress { done: number; total: number; percent: number }
export interface TimelineItem { id: number | string; kind: string; text: string; user: Person; created_at: string }
export interface IncidentDetail extends Incident {
  id: string; description: string; reporter: Person; campaign: { id: string; name: string; description: string } | null
  indicators: Indicator[]; events: TimelineItem[]; can_edit: boolean; related: { incident: Incident; strength: number; reasons: Reason[] }[]
  risk: { score: number; parts: { label: string; points: number }[] }; dataset_id: string | null
  plan: { assessment: string; teams: string[]; engine: string; uses_ai: boolean; created_at: string } | null
  tasks: Task[]; progress: Progress; investigations: { id: string; reference: string; title: string; status: string }[]
  rooms: { id: string; reference: string; name: string; status: string }[]
}

export interface LedgerInfo { mode: string | null; label: string; is_blockchain: boolean; tx: string | null; block: number | null }
export interface Evidence {
  id: string; reference: string; filename: string; kind: string; description: string; source: string; collected_at: string; size: number; sha256: string
  uploader: Person; custodian: Person; status: 'unverified' | 'verified' | 'mismatch'; last_verified_at: string | null; origin: Origin; created_at: string
  ledger: LedgerInfo; investigation: { id: string; reference: string; title: string; status: string } | null
}
export interface CustodyEvent {
  id: string; evidence_id: string; number: number; user_name: string; user_role: string; org_name: string; action: string; detail: string; created_at: string
  previous_hash: string; event_hash: string; signature: string; public_key: string; ledger: LedgerInfo; evidence_reference?: string; filename?: string
}
export interface Verification { id: string; method: string; submitted_name: string; computed_sha256: string | null; recorded_sha256: string; ledger_sha256: string | null; registry_sha256: string | null; outcome: 'verified' | 'tampered' | 'not_registered' | 'error' | null; result: 'pass' | 'fail' | 'unconfirmed'; explanation: string; user: Person; created_at: string }
export interface Transfer { id: string; evidence: { id: string; reference: string; filename: string }; from: Person; to: Person; reason: string; status: string; created_at: string; decided_at: string | null }
export interface EvidenceDetail extends Evidence {
  custody: CustodyEvent[]; custody_check: { status: 'intact' | 'waiting' | 'tampered' | 'unchecked'; recorded: number; problem: string | null }
  verifications: Verification[]; pending_transfer: Transfer | null; transfer_recipients: Person[]; can: { open: boolean; verify: boolean; transfer: boolean }
}

export interface Investigation {
  id: string; reference: string; title: string; summary: string; status: string; lead: Person; origin: Origin; created_at: string; closed_at: string | null
  conclusion: string; members: Person[]; evidence_count: number; incident_count: number
}
export interface ForensicReport { id: string; title: string; methodology: string; findings: string; conclusion: string; status: 'draft' | 'final'; author: Person; created_at: string; finalized_at: string | null; content_hash: string | null; signature: string | null; evidence: { id: string; reference: string; filename: string } | null }
export interface InvestigationDetail extends Investigation {
  incidents: Incident[]; suggested_incidents: { incident: Incident; strength: number; reasons: Reason[]; through: string }[]; evidence: Evidence[]
  timeline: TimelineItem[]; reports: ForensicReport[]; can: { manage: boolean; note: boolean; upload: boolean; report: boolean }
}

export interface Finding { rule: string; label: string; evidence: string; weight: number; explanation: string }
export interface AnalysisResult {
  category: string; risk_score: number; risk_level: Severity; confidence: string; confidence_basis: string; summary: string; findings: Finding[]
  indicators: (Indicator & { defanged: string; sightings: { incidents: number; organizations: number } | null })[]; actions: string[]; ai_reasoning?: string[]; notice?: string
}
export interface Analysis { id: string; input_type: string; input_text: string; engine: string; uses_ai: boolean; result: AnalysisResult; incident_id: string | null; origin: Origin; created_at: string }
export interface Engine { provider: string; label: string; uses_ai: boolean; notice: string }

export interface GraphNode { id: string; type: 'organization' | 'incident' | 'indicator' | 'campaign'; label: string; data: Record<string, unknown> }
export interface GraphData { nodes: GraphNode[]; edges: { source: string; target: string; kind: string; label: string }[]; relationships: { source: string; target: string; a: string; b: string; strength: number; reasons: Reason[] }[] }

export interface Intel {
  id: string; title: string; summary: string; category: string; severity: Severity; tlp: string; scope: string; indicators: Indicator[]; redactions: number; origin: Origin
  created_at: string; revoked_at: string | null; own: boolean; org: { name: string; kind: string }; hide_source: boolean; shared_by?: Person
  recipients?: { org: Org; revoked_at: string | null }[]; accesses?: { user: Person; created_at: string }[]
}
export interface Alert {
  id: string; rule: string; title: string; observations: string[]; organizations: string[]; other_organizations: number; incident_count: number; confidence: string
  confidence_basis: string; recommendations: string[]; status: string; acknowledged_by: Person | null; created_at: string; updated_at: string; affects_you: boolean
}
export interface Room {
  id: string; reference: string; name: string; objective: string; status: string; incident: { id: string; reference: string; title: string; severity: Severity; status: string; origin: Origin }
  created_by: Person; created_at: string; closed_at: string | null; members: { org: Org; responsibility: string }[]; progress: Progress
}
export interface RoomDetail extends Room { tasks: Task[]; updates: TimelineItem[]; can_manage: boolean; can_post: boolean }

export interface Count { key: string; count: number }
export interface TrendPoint { date: string; incidents: number; critical: number }
export interface Overview {
  scope: string
  metrics: { incidents: number; critical: number; investigations: number | null; evidence: number | null; verified: number | null; pending_tasks: number; my_tasks: number; open_incidents: number }
  categories: Count[]; severities: Count[]; trend: TrendPoint[]; evidence_status: Count[] | null
  intel: { id: string; title: string; category: string; severity: Severity; tlp: string; origin: Origin; created_at: string }[]
  operations: (Incident & { progress: Progress })[]
}
export interface Activity { id: string; kind: string; created_at: string; user: string; text: string; reference: string; link: string }
export interface SystemInfo {
  general: { max_upload_mb: number; default_visibility: string; announcement: string; auto_response_plan?: boolean }; ai: Engine
  ledger: { mode: string; label: string; is_blockchain: boolean; online: boolean; height: number | null; contract: string | null }
  database: string; storage: string; demo_mode: boolean; session_hours: number
}

export interface Vulnerability { cve: string; vendor: string; product: string; name: string; description: string; action: string; links: string[]; date_added: string; due_date: string | null; ransomware: boolean }
export interface Feed { enabled: boolean; total: number; updated_at: string | null; error: string | null; source: { name: string; url: string; licence: string } }

export interface ChainNetwork { name: string; currency: string; chain_id: number; genesis: string; rpc_url: string; ws_url: string; explorer_url: string | null; height: number; block_time: number }
export interface LinkedWallet {
  id: string; address: string; status: 'pending' | 'approved' | 'revoked'; roles: string[]; ready: boolean; user: Person; created_at: string
  decided_at: string | null; decided_by: Person | null; access_tx: string | null; funding_tx: string | null
}
export type TxKind = 'evidence' | 'custody' | 'incident' | 'intel' | 'intel_sharing'
export type TxStatus = 'prepared' | 'submitted' | 'confirmed' | 'rejected' | 'failed'
export interface ChainOverview {
  available: boolean; problem: string | null; network: ChainNetwork | null; contracts_ready?: boolean; wallet: LinkedWallet | null; may_link: boolean; signs: string[]
  totals: Record<TxKind | 'verified_evidence', number>
}
export interface WalletRequest { from: string; to: string; data: string; value: string; gas: string }
export interface ChainTx {
  id: string; kind: TxKind; kind_label: string; status: TxStatus; label: string; link: string; user: { id: string; name: string }; mine: boolean; from: string; to: string
  contract_name: string; method: string; chain_id: number; tx_hash: string | null; block: number | null; time: string | null; gas_used: number | null; error: string | null
  created_at: string; submitted_at: string | null; finished_at: string | null; records: { version: number; content_hash: string; key: string }[]; request?: WalletRequest | null
}
export interface ChainLookup {
  tx_hash: string; from: string; to: string | null; contract_name: string | null; method: string | null; value_wei: string; nonce: number; input: string; chain_id: number; block: number | null
  block_hash: string | null; gas_used: number | null; status: 'pending' | 'success' | 'failed'; time: string | null; confirmations: number; logs: number; from_platform: boolean; explorer_url: string | null
}
export interface ChainContract {
  name: string; purpose: string; version: string; compiler: string | null; address: string | null; status: 'deployed' | 'missing'; tx: string | null; block: number | null; deployed_at: string | null
  transactions: number | null; operations: { name: string; inputs: { name: string; type: string }[]; writes: boolean }[]
}
export interface TxBrief { id: string; status: TxStatus; tx_hash: string | null; block: number | null; time: string | null; user: string; user_id: string }
export interface Signer { address: string; name: string | null }
interface OnChain { available: boolean; problem: string | null }
export interface ChainEvidence extends OnChain {
  status: 'registered' | 'pending' | 'not_registered' | 'mismatch' | 'error'; registration: { sha256: string; at: number; by: Signer } | null; transaction: TxBrief | null; can_register: boolean
  custody: { number: number | null; event_hash: string; type: string; by: Signer; at: number; previous: string | null }[]
  events: Record<string, { type: string; recorded: boolean; transaction: TxBrief | null; can_sign: boolean }>
}
export interface ChainIncident extends OnChain {
  status: 'verified' | 'tampered' | 'not_registered' | 'error'; changed: string[]; broken: number[]; pending: TxBrief | null; can_register: boolean; evidence: { id: string; reference: string }[]
  versions: { version: number; hash: string; at: number; by: Signer; transaction: TxBrief | null; intact: boolean; status: string | null; severity: string | null; evidence: number | null }[]
}
export interface ChainIntel extends OnChain {
  status: 'verified' | 'tampered' | 'not_registered' | 'error'; registration: { hash: string; at: number; by: Signer | null } | null; current_hash: string | null; transaction: TxBrief | null; can_register: boolean
  sharing: { type: string; at: number; detail_hash: string }[]; events: { subject_id: string; version: number; type: string; at: string; text: string; transaction: TxBrief | null; can_record: boolean }[]
}
