// The compiler settings, shared by the build, the tests and the explorer check.
export const optimizer = { enabled: true, runs: 200 }
export const evmVersion = 'london' // must match the forks enabled in infra/besu/network-config.json
export const NAMES = [
  'EvidenceRegistry', // the first contract. It must stay exactly as it is: it holds the platform's automatic records
  'sentinel/SentinelAccess',
  'sentinel/EvidenceRegistryV2',
  'sentinel/ChainOfCustody',
  'sentinel/IncidentRegistry',
  'sentinel/ThreatIntelligenceRegistry',
]
