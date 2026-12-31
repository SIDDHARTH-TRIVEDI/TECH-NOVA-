import {
  Activity, ArrowRightLeft, Bell, Blocks, Bot, Bug, Building2, ChartNoAxesCombined, Clapperboard, ClipboardCheck, Database, FileCode2, FileInput, FileLock2, FlaskConical, Fingerprint, LayoutDashboard, Link2, ListChecks, Map as MapIcon, Microscope,
  Network, Presentation, ScrollText, Settings, Share2, Siren, SquareStack, WandSparkles, type LucideIcon,
} from 'lucide-react'

export interface NavItem { to: string; label: string; icon: LucideIcon; need?: string; about: string }
export interface NavGroup { label: string; items: NavItem[] }

/** The menu. `need` only hides what a role cannot use: the API checks every request itself. */
export const NAV: NavGroup[] = [
  { label: 'Situation', items: [
    { to: '/app', label: 'Overview', icon: LayoutDashboard, about: 'Your starting point' },
    { to: '/app/radar', label: 'National Threat Radar', icon: MapIcon, about: 'Incidents on the map of India' },
    { to: '/app/vulnerabilities', label: 'Live Vulnerability Feed', icon: Bug, about: 'Security holes attackers use now' },
    { to: '/app/early-warning', label: 'Early Warning Centre', icon: Bell, need: 'alert.view', about: 'Patterns across reports' },
    { to: '/app/analytics', label: 'Analytics', icon: ChartNoAxesCombined, need: 'analytics.view', about: 'Trends and response times' },
  ] },
  { label: 'Intelligence', items: [
    { to: '/app/copilot', label: 'AI Intelligence Copilot', icon: Bot, need: 'copilot.use', about: 'Analyse a link, email, address or report' },
    { to: '/app/graph', label: 'Threat Relationship Graph', icon: Network, need: 'alert.view', about: 'See how incidents are connected' },
    { to: '/app/sharing', label: 'Intelligence Sharing', icon: Share2, about: 'Share with other organizations' },
  ] },
  { label: 'Response', items: [
    { to: '/app/incidents', label: 'Incident Management', icon: Activity, about: 'Report and follow incidents' },
    { to: '/app/response', label: 'Incident Response Copilot', icon: ClipboardCheck, need: 'room.view', about: 'Plans and tasks' },
    { to: '/app/emergency', label: 'Emergency Coordination', icon: Siren, need: 'room.view', about: 'Rooms for several organizations' },
  ] },
  { label: 'Evidence', items: [
    { to: '/app/evidence', label: 'Evidence Vault', icon: FileLock2, need: 'evidence.view', about: 'Encrypted digital evidence' },
    { to: '/app/custody', label: 'Chain of Custody', icon: Link2, need: 'evidence.view', about: 'Who held what, and when' },
    { to: '/app/investigations', label: 'Forensic Investigation Room', icon: Microscope, need: 'investigation.view', about: 'Cases, notes and reports' },
    { to: '/app/integrity-lab', label: 'Tamper Detection Lab', icon: Fingerprint, about: 'Change a copy and see it fail' },
  ] },
  { label: 'Blockchain & Wallet', items: [
    { to: '/app/blockchain', label: 'Wallet Overview', icon: Blocks, about: 'Connect MetaMask and see the network' },
    { to: '/app/blockchain/transactions', label: 'Transactions', icon: ArrowRightLeft, about: 'What was signed, and its result' },
    { to: '/app/blockchain/contracts', label: 'Smart Contracts', icon: FileCode2, about: 'Addresses, versions and functions' },
  ] },
  { label: 'Practice', items: [
    { to: '/app/twin', label: 'Attack Digital Twin', icon: SquareStack, about: 'Play a simulated attack' },
    { to: '/app/demo', label: 'Demo & Testing Centre', icon: FlaskConical, need: 'demo.run', about: 'Run the six built-in tests' },
  ] },
  { label: 'Data Lab', items: [
    { to: '/app/data-lab', label: 'Data Lab Dashboard', icon: Database, need: 'datalab.use', about: 'Practice data and what it contains' },
    { to: '/app/data-lab/generate', label: 'Dataset Generator', icon: WandSparkles, need: 'datalab.use', about: 'Make synthetic incidents and evidence' },
    { to: '/app/data-lab/scenarios', label: 'Demo Scenarios', icon: Clapperboard, need: 'datalab.use', about: 'Four complete cases in one click' },
    { to: '/app/data-lab/import', label: 'Dataset Importer', icon: FileInput, need: 'datalab.use', about: 'Read public research data' },
    { to: '/app/data-lab/tests', label: 'Automated Test Centre', icon: ListChecks, need: 'datalab.use', about: 'Real checks of every function' },
    { to: '/app/data-lab/judge', label: 'Judge Mode', icon: Presentation, need: 'datalab.use', about: 'A guided demonstration in six minutes' },
  ] },
  { label: 'Administration', items: [
    { to: '/app/organizations', label: 'Organizations', icon: Building2, need: 'org.manage', about: 'Members and accounts' },
    { to: '/app/audit', label: 'Audit Logs', icon: ScrollText, need: 'audit.view', about: 'Everything that happened' },
    { to: '/app/settings', label: 'Settings', icon: Settings, about: 'Your account and the system' },
  ] },
]

export function navFor(permissions: string[]): NavGroup[] {
  return NAV.map((group) => ({ ...group, items: group.items.filter((item) => !item.need || permissions.includes(item.need)) })).filter((group) => group.items.length)
}

/** The permission a page needs, found from its address. */
export function neededFor(path: string): string | undefined {
  const items = NAV.flatMap((group) => group.items).filter((item) => path === item.to || path.startsWith(`${item.to}/`))
  return items.sort((a, b) => b.to.length - a.to.length)[0]?.need
}
