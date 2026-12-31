# Hackathon presentation

A six-minute demo that follows one fictional phishing campaign from the first report to protected evidence.

The quickest way is **Data Lab > Judge Mode**, which leads through one case step by step: see the [judge demonstration guide](data-lab/JUDGE_DEMO_GUIDE.md). The story below uses the normal pages and several roles.

## Before you start

- Switch to demo mode, as described under **Live and demo** in the [README](../README.md). Live mode has no scenario to show.
- Start the Docker version, so the blockchain is real. The Chain of Custody page must say **Hyperledger Besu (permissioned network)**.
- Sign in as the administrator, open **Demo & Testing Centre** and select **Reset demo data**.
- Open two browser windows, one of them private, so you can use two roles without signing out.
- Set the browser zoom to 110 to 125 percent for a projector.

## The story

| Time | Role | Show | Say |
|---|---|---|---|
| 0:00 | none | The landing page. Change one character in the text under "Change one character". | "Banks, hospitals and universities are attacked by the same campaigns, but each sees only its own part. And digital evidence is only useful if you can show it was not changed." |
| 0:45 | Security officer | **AI Intelligence Copilot > Use a sample > Analyse** | "Every point in this score has a reason you can read. This domain was already reported by others." |
| 1:30 | Police | **Threat Relationship Graph**, then the first connection | "Three organizations, one domain, one sender, one file. The platform explains the link, and says that it does not prove who did it." |
| 2:15 | Police | **Emergency Coordination > Paper Lantern joint response** | "Four organizations share one plan, and everyone can see who does what." |
| 3:00 | Police | **Tamper Detection Lab**: use the sample file, verify it, change one byte, verify the copy | "One byte is different, and the whole fingerprint changes. The original is untouched." |
| 4:00 | Police | **Chain of Custody > Show proof** | "Every handover is signed, linked to the one before, and recorded on a private blockchain. Only hashes are stored there." |
| 4:45 | Police | **Attack Digital Twin**: play it, turn on multi-factor authentication, play it again | "Now we can see what one defence changes. This is only a calculation, so nothing is attacked." |
| 5:30 | Administrator | **Demo & Testing Centre > Run all tests** | "These six tests run the real code, right now." |

If you have little time, show the graph, the tamper lab and the test centre.

## Optional: MetaMask (two minutes)

Before the audience arrives, set up MetaMask for the police account as described in [BLOCKCHAIN.md](BLOCKCHAIN.md), and start the explorer.

1. **Evidence Vault > Add evidence** with `docs/wallet-test-data/evidence-original.csv`. Confirm in MetaMask. "The investigator signs with their own key. We never see it."
2. Select the transaction, then **Open in the block explorer**. "This is an independent program. It reads the same blockchain."
3. **Verify the original**: VERIFIED. **Check a file you have** with `evidence-changed.csv`: TAMPERED. "Two letters are different."

## Likely questions

**Why MetaMask, if the platform records everything anyway?** The platform could sign its own records wrongly. It cannot sign with a key that only the investigator has.

**Is this real money?** No. It is a private network. Its ETH has no value and transactions are free.

**Is this connected to CERT-In or the police?** No. It is a prototype with fictional data.

**Is it really AI?** By default it is a transparent rule engine, and the app says so. A Gemini or local Ollama model can add an opinion, which is always labelled.

**Why a blockchain?** A database administrator can change a database. Organizations that each run a validator can detect such a change together. The demo has four validators on one computer. One can fail, but they do not belong to different organizations yet, so it shows the method and not the full protection.

**Is the evidence admissible in court?** That is a legal decision. The platform shows that a file has not changed since it was recorded. It cannot show that the file was genuine when it was collected.

**What happens when the blockchain is offline?** Evidence is still accepted and marked "Waiting for ledger". Checks say "Not confirmed" instead of passing.

**What would you build next?** Validators at several organizations, hardware wallets for every investigator, malware scanning of uploads, and exchange in the STIX/TAXII standards.

## If something fails

- **No internet:** the app works offline once it is built. Only the API documentation page and Gemini need a connection.
- **Strange data:** reset the demo data. It takes a few seconds.
- **Docker does not start:** use `scripts/start-local`. Say that it uses the development ledger, not a blockchain.
