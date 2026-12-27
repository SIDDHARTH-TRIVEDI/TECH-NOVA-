import type { Severity } from './types'

export const CATEGORIES: Record<string, string> = {
  phishing: 'Phishing', ransomware: 'Ransomware', malware: 'Malware', data_breach: 'Data breach', financial_fraud: 'Financial fraud',
  ddos: 'Denial of service', account_compromise: 'Account takeover', suspicious_login: 'Suspicious login', unauthorized_access: 'Unauthorized access',
  insider_threat: 'Insider threat', suspicious_network: 'Suspicious network activity', other: 'Other',
}
export const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low']
export const SEVERITY_COLOR: Record<Severity, string> = { critical: '#ff6474', high: '#ff9f59', medium: '#f0cb55', low: '#7fb0ff' }
export const STATUSES: Record<string, string> = { open: 'Open', investigating: 'Investigating', contained: 'Contained', resolved: 'Resolved', closed: 'Closed' }
export const VISIBILITY: Record<string, string> = {
  organization: 'My organization and the command centre', investigators: 'Also police investigators and analysts', shared: 'Every member organization',
}
export const ORG_KINDS: Record<string, string> = {
  government: 'Government', police: 'Police cyber unit', forensic_lab: 'Forensic laboratory', bank: 'Bank', hospital: 'Hospital', education: 'Education', private: 'Private company', judiciary: 'Court or legal',
}
export const PHASES: Record<string, string> = {
  containment: 'Containment', evidence: 'Evidence collection', notification: 'Teams to notify', investigation: 'Investigation', recovery: 'Recovery', closure: 'Closure checklist',
}
export const INDICATORS: Record<string, string> = { domain: 'Domain', url: 'Link', ip: 'IP address', hash: 'File hash', email: 'Email address', upi: 'UPI ID' }

export const words = (value: string) => {
  const text = value.replaceAll('_', ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}
/** count(1, 'task') gives "1 task", count(3, 'task') gives "3 tasks". */
export const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? '' : 's'}`
export const fileKind = (kind: string) => (['pdf', 'csv', 'json'].includes(kind) ? kind.toUpperCase() : words(kind))
const dateTime = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false })
const dateOnly = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
export const formatTime = (value: string) => (value.length <= 10 ? dateOnly : dateTime).format(new Date(value))
export const formatDate = (value: string) => dateOnly.format(new Date(value))

const relative = new Intl.RelativeTimeFormat('en', { numeric: 'auto', style: 'short' })
export function ago(value: string): string {
  const seconds = (new Date(value).getTime() - Date.now()) / 1000
  for (const [unit, size] of [['day', 86400], ['hour', 3600], ['minute', 60]] as const)
    if (Math.abs(seconds) >= size) return relative.format(Math.round(seconds / size), unit)
  return 'just now'
}
export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} bytes`
  return bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(1)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`
}
export const shortHash = (hash: string, size = 10) => `${hash.slice(0, size)}…${hash.slice(-6)}`

/** The value a datetime-local input expects, in local time. */
export function localInput(date = new Date()): string {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}
/** Makes a harmful address unclickable. */
/** The same for a whole message: only addresses and links change, full stops stay. */
export const defangText = (text: string) => text.replace(/\b(?:https?:\/\/)?[\w-]+(?:\.[\w-]+)+/gi, defang)
export const defang = (value: string) => value.replaceAll('.', '[.]').replace(/^http/i, 'hxxp')
