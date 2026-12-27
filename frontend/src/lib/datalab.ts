import type { Analysis, Count, CustodyEvent, EvidenceDetail, Severity, Verification } from './types'

export type DataLabel = 'SYNTHETIC' | 'PUBLIC_DATASET' | 'LIVE_FEED'
export const LABELS: Record<DataLabel, { text: string; tone: 'medium' | 'low' | 'cyan'; about: string }> = {
  SYNTHETIC: { text: 'SYNTHETIC', tone: 'medium', about: 'Made by the Data Lab. No real event, person or organization.' },
  PUBLIC_DATASET: { text: 'PUBLIC DATASET', tone: 'low', about: 'Records from a published research dataset. They do not describe attacks on anyone here.' },
  LIVE_FEED: { text: 'LIVE FEED', tone: 'cyan', about: 'Downloaded from a public threat feed. Not checked by this platform.' },
}
export const KINDS: Record<string, string> = { generated: 'Generated', scenario: 'Scenario', evidence: 'Evidence samples', import: 'Import', feed: 'Live source' }

export interface Counts { organizations: number; incidents: number; indicators: number; evidence: number; investigations: number; custody_events: number; records: number }
export interface Dataset {
  id: string; reference: string; name: string; kind: string; label: DataLabel; status: string; scenario: string | null; seed: number | null
  options: { story?: string[]; analysis?: [string, string]; minutes?: number; adapter?: string; file?: string } & Record<string, unknown>
  source: { name: string; url: string; licence: string; retrieved_at: string } | null; created_by: string; created_at: string; counts: Counts; quality: { passed: number; total: number } | null
}
export interface Rule { key: string; name: string; passed: boolean; checked: number; detail: string }
export interface Quality { passed: number; total: number; checked_at: string; rules: Rule[] }
export interface LabIncident {
  id: string; reference: string; title: string; description: string; organization: string; category: string; severity: Severity; status: string; detected_at: string; reported_at: string
  resolved_at: string | null; assigned_to: string | null; indicators: number; related: number; risk: { score: number; parts: { label: string; points: number }[] }; label: DataLabel
}
export interface LabIndicator {
  id: string; type: string; value: string; category: string; severity: Severity; confidence: number; first_seen: string; last_seen: string; source: string; explanation: string; incidents: { id: string; reference: string }[]
}
export interface LabEvidence {
  id: string; reference: string; filename: string; kind: string; size: number; sha256: string; status: string; custodian: string; collected_at: string; ledger: { mode: string | null; tx: string | null; block: number | null }
}
export interface LabOrg { id: string; name: string; kind: string; city: string; state: string; created_at: string; department?: string; contact_role?: string; risk_level?: string; risk_factors?: string[] }
export interface ImportReport {
  adapter: string; rows: number; valid: number; missing: number; invalid: number; duplicates: number; normal: number; problems: { row: number; outcome: string; problems: string[] }[]
  mapping: Record<string, string>; unused_columns: string[]; notes: string[]; stored_rows?: number; incidents?: number
}
export interface DatasetDetail extends Omit<Dataset, 'quality'> {
  organizations: LabOrg[]; incidents: LabIncident[]; indicators: LabIndicator[]; evidence: LabEvidence[]
  investigations: { id: string; reference: string; title: string; summary: string; status: string; lead: string; created_at: string }[]
  quality: Quality | null; report: ImportReport | null; blockers: string[]; sees_evidence: boolean; can_reset: boolean
}
export type LabAnalysis = Analysis & { mode: 'AI_MODEL' | 'RULE_BASED_DEMO' }
export interface CustodyView { evidence: (LabEvidence & { check: EvidenceDetail['custody_check']; events: CustodyEvent[] })[]; ledger: { label: string; is_blockchain: boolean; online: boolean; height: number | null; contract: string | null } }
export interface Tamper {
  evidence: { id: string; reference: string; filename: string }; change: string; changed_bytes: number; original: Verification; copy: Verification; detected: boolean; original_unchanged: boolean
}

export interface ScenarioInfo { key: string; letter: string; title: string; about: string; minutes: number }
export interface Environment { mode: string; database: string; ledger: string; is_blockchain: boolean; ledger_online: boolean; ai: string; uses_ai: boolean }
export interface Preset { organizations: number; incidents: number; evidence_files: number; days: number }
export interface LabOverview {
  totals: Counts & { datasets: number; test_runs: number }; datasets: Dataset[]; distribution: { categories: Count[]; severities: Count[] }; last_run: TestRun | null; environment: Environment
  presets: Record<string, Preset>; limits: Preset; can_reset: boolean; scenarios: ScenarioInfo[]; file_kinds: Record<string, string>; staff: string
}

export type Result = 'PASS' | 'FAIL' | 'SKIPPED' | 'PENDING'
export interface TestResult { code: string; category: string; name: string; about: string; expected: string; actual: string; status: Result; error: string; duration_ms: number; at: string }
export interface TestRun {
  id: string; reference: string; planned: number; results: TestResult[]; totals: Record<Result, number>; environment: Environment; user: string; created_at: string; finished_at: string | null; next: string | null
}

/** "8 passed, 1 skipped": only what is there. */
export function totalsText(totals: Record<Result, number>): string {
  const names: Record<Result, string> = { PASS: 'passed', FAIL: 'failed', SKIPPED: 'skipped', PENDING: 'pending' }
  return (Object.keys(names) as Result[]).filter((k) => totals[k]).map((k) => `${totals[k]} ${names[k]}`).join(', ') || 'No results yet'
}
