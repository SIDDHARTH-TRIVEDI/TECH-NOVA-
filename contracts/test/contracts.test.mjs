// Tests the compiled files that the backend deploys. Run: npm test
import assert from 'node:assert/strict'
import { before, describe, it } from 'node:test'
import { id, Wallet, ZeroAddress, ZeroHash } from 'ethers'
import { deploy } from './chain.mjs'

const [EVIDENCE, UNKNOWN, HASH] = [id('EV-1'), id('EV-2'), id('content of the file')]
const [admin, investigator, second, stranger] = Array.from({ length: 4 }, () => Wallet.createRandom().address)
let access, evidence, custody, incidents, intel
let counter = 0
const fresh = (text = 'item') => id(`${text} ${++counter}`)

/** The call must fail with exactly this contract error. */
async function refused(call, contract, name) {
  await assert.rejects(call, (error) => {
    assert.equal(contract.interface.parseError(error.data)?.name, name, error.message)
    return true
  })
}

before(async () => {
  access = await deploy('SentinelAccess', admin, admin)
  evidence = await deploy('EvidenceRegistryV2', admin, access.target)
  custody = await deploy('ChainOfCustody', admin, access.target, evidence.target)
  incidents = await deploy('IncidentRegistry', admin, access.target)
  intel = await deploy('ThreatIntelligenceRegistry', admin, access.target)
  for (const person of [investigator, second]) await access.setWalletRoles(person, true, true, true, true)
})

describe('SentinelAccess', () => {
  it('lets only the administrator change roles', async () => {
    await refused(access.connect(investigator).setWalletRoles(stranger, true, true, true, true), access, 'AccessControlUnauthorizedAccount')
    await refused(access.connect(stranger).grantRole(await access.EVIDENCE_ROLE(), stranger), access, 'AccessControlUnauthorizedAccount')
    await refused(access.setWalletRoles(ZeroAddress, true, true, true, true), access, 'InvalidWallet')
  })
  it('gives exactly the chosen roles and takes them back', async () => {
    const roles = ['EVIDENCE_ROLE', 'CUSTODY_ROLE', 'INCIDENT_ROLE', 'INTEL_ROLE']
    const current = async () => Promise.all(roles.map(async (role) => access.hasRole(await access[role](), stranger)))
    const events = await access.setWalletRoles(stranger, false, false, true, true)
    assert.equal(events.at(-1).name, 'WalletRolesSet')
    assert.deepEqual(await current(), [false, false, true, true])
    await access.setWalletRoles(stranger, false, false, false, false)
    assert.deepEqual(await current(), [false, false, false, false])
  })
  it('refuses contracts without an access contract', async () => {
    await assert.rejects(deploy('EvidenceRegistryV2', admin, stranger))
  })
})

describe('EvidenceRegistryV2', () => {
  it('stores the hash, the wallet and the time', async () => {
    assert.equal(await evidence.isEvidenceRegistered(EVIDENCE), false)
    const [event] = await evidence.connect(investigator).registerEvidence(EVIDENCE, HASH)
    assert.deepEqual([event.name, event.evidenceId, event.sha256Hash, event.registeredBy], ['EvidenceRegistered', EVIDENCE, HASH, investigator])
    const item = await evidence.getEvidence(EVIDENCE)
    assert.deepEqual([item.sha256Hash, item.registeredBy, item.registeredAt], [HASH, investigator, event.registeredAt])
    assert.equal(await evidence.isEvidenceRegistered(EVIDENCE), true)
  })
  it('tells a match, a changed file and an unknown item apart', async () => {
    assert.deepEqual([...(await evidence.verifyEvidence(EVIDENCE, HASH))], [true, true])
    assert.deepEqual([...(await evidence.verifyEvidence(EVIDENCE, id('changed')))], [true, false])
    assert.deepEqual([...(await evidence.verifyEvidence(fresh(), ZeroHash))], [false, false])
  })
  it('never registers an item twice, also not from another wallet', async () => {
    await refused(evidence.connect(investigator).registerEvidence(EVIDENCE, HASH), evidence, 'AlreadyRegistered')
    await refused(evidence.connect(second).registerEvidence(EVIDENCE, id('other')), evidence, 'AlreadyRegistered')
    assert.equal((await evidence.getEvidence(EVIDENCE)).sha256Hash, HASH)
  })
  it('refuses strangers, the administrator and empty values', async () => {
    await refused(evidence.connect(stranger).registerEvidence(fresh(), HASH), evidence, 'NotAuthorized')
    await refused(evidence.connect(admin).registerEvidence(fresh(), HASH), evidence, 'NotAuthorized')
    await refused(evidence.connect(investigator).registerEvidence(ZeroHash, HASH), evidence, 'EmptyValue')
    await refused(evidence.connect(investigator).registerEvidence(fresh(), ZeroHash), evidence, 'EmptyValue')
  })
  it('stops a wallet as soon as its roles are withdrawn', async () => {
    await access.setWalletRoles(second, false, true, true, true)
    await refused(evidence.connect(second).registerEvidence(fresh(), HASH), evidence, 'NotAuthorized')
    await access.setWalletRoles(second, true, true, true, true)
    await evidence.connect(second).registerEvidence(fresh(), HASH)
  })
  it('does not accept money', async () => {
    await assert.rejects(evidence.connect(investigator).pay(1n))
  })
})

describe('ChainOfCustody', () => {
  it('links every event to the one before it', async () => {
    const [first, next] = [fresh('event'), fresh('event')]
    const [a] = await custody.connect(investigator).recordCustodyEvent(EVIDENCE, 0, first)
    const [b] = await custody.connect(second).recordCustodyEvent(EVIDENCE, 4, next)
    assert.deepEqual([a.previousEventHash, b.previousEventHash], [ZeroHash, first])
    const history = await custody.getCustodyHistory(EVIDENCE)
    assert.deepEqual(history.map((e) => [e.eventHash, e.recordedBy, e.eventType]), [[first, investigator, 0n], [next, second, 4n]])
  })
  it('records several events with one signature, or none of them', async () => {
    const hashes = [fresh('event'), fresh('event'), fresh('event')]
    const events = await custody.connect(investigator).recordCustodyEvents(EVIDENCE, [1, 2, 3], hashes)
    assert.deepEqual(events.slice(1).map((e) => e.previousEventHash), hashes.slice(0, 2))
    const before = (await custody.getCustodyHistory(EVIDENCE)).length
    await refused(custody.connect(investigator).recordCustodyEvents(EVIDENCE, [1, 1], [fresh('event'), hashes[0]]), custody, 'AlreadyRecorded')
    assert.equal((await custody.getCustodyHistory(EVIDENCE)).length, before)
  })
  it('refuses unknown evidence, repeated events, strangers and bad batches', async () => {
    const used = fresh('event')
    await custody.connect(investigator).recordCustodyEvent(EVIDENCE, 1, used)
    await refused(custody.connect(investigator).recordCustodyEvent(EVIDENCE, 1, used), custody, 'AlreadyRecorded')
    await refused(custody.connect(investigator).recordCustodyEvent(UNKNOWN, 1, fresh('event')), custody, 'EvidenceNotRegistered')
    await refused(custody.connect(stranger).recordCustodyEvent(EVIDENCE, 1, fresh('event')), custody, 'NotAuthorized')
    await refused(custody.connect(investigator).recordCustodyEvents(EVIDENCE, [], []), custody, 'InvalidBatch')
    await refused(custody.connect(investigator).recordCustodyEvents(EVIDENCE, [1], [fresh('event'), fresh('event')]), custody, 'InvalidBatch')
    await refused(custody.connect(investigator).recordCustodyEvents(EVIDENCE, Array(51).fill(1), Array.from({ length: 51 }, () => fresh('event'))), custody, 'InvalidBatch')
    await assert.rejects(custody.connect(investigator).recordCustodyEvent(EVIDENCE, 6, fresh('event')))
  })
})

describe('IncidentRegistry', () => {
  it('adds versions and keeps the earlier ones', async () => {
    const [incident, one, two] = [fresh(), fresh('snapshot'), fresh('snapshot')]
    await incidents.connect(investigator).registerIncident(incident, one)
    const [event] = await incidents.connect(second).recordIncidentUpdate(incident, two)
    assert.deepEqual([event.name, event.version, event.previousHash], ['IncidentUpdated', 2n, one])
    const history = await incidents.getIncidentHistory(incident)
    assert.deepEqual(history.map((v) => [v.snapshotHash, v.recordedBy]), [[one, investigator], [two, second]])
    await refused(incidents.connect(investigator).registerIncident(incident, two), incidents, 'AlreadyRegistered')
    await refused(incidents.connect(investigator).recordIncidentUpdate(incident, two), incidents, 'NothingChanged')
  })
  it('refuses unknown incidents, strangers and empty values', async () => {
    await refused(incidents.connect(investigator).recordIncidentUpdate(fresh(), HASH), incidents, 'IncidentNotRegistered')
    await refused(incidents.connect(stranger).registerIncident(fresh(), HASH), incidents, 'NotAuthorized')
    await refused(incidents.connect(investigator).registerIncident(fresh(), ZeroHash), incidents, 'EmptyValue')
  })
})

describe('ThreatIntelligenceRegistry', () => {
  it('registers a report once, verifies it and records sharing by its owner', async () => {
    const [report, detail] = [fresh(), fresh('sharing')]
    await intel.connect(investigator).registerThreatReport(report, HASH)
    assert.deepEqual([...(await intel.verifyThreatReport(report, HASH))], [true, true])
    assert.deepEqual([...(await intel.verifyThreatReport(report, id('changed')))], [true, false])
    assert.deepEqual([...(await intel.verifyThreatReport(fresh(), HASH))], [false, false])
    assert.equal((await intel.getThreatReport(report)).registeredBy, investigator)
    await intel.connect(investigator).recordSharingEvent(report, 0, detail)
    assert.deepEqual((await intel.getSharingHistory(report)).map((e) => [e.detailHash, e.sharingType]), [[detail, 0n]])
    await refused(intel.connect(second).registerThreatReport(report, HASH), intel, 'AlreadyRegistered')
    await refused(intel.connect(investigator).recordSharingEvent(report, 0, detail), intel, 'AlreadyRecorded')
    await refused(intel.connect(second).recordSharingEvent(report, 1, fresh('sharing')), intel, 'NotReportOwner')
    await refused(intel.connect(investigator).recordSharingEvent(fresh(), 0, fresh('sharing')), intel, 'ReportNotRegistered')
    await refused(intel.connect(stranger).registerThreatReport(fresh(), HASH), intel, 'NotAuthorized')
  })
})
