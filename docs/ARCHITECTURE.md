# Architecture

```mermaid
flowchart LR
  B[Browser<br>React] -->|HTTPS or localhost| W[nginx<br>website and /api proxy]
  W --> A[FastAPI<br>one process]
  A --> P[(PostgreSQL or Cloudflare D1<br>records)]
  A --> V[(Evidence vault<br>AES-256-GCM files)]
  A -->|hashes only| L[Hyperledger Besu<br>4 validators, 6 contracts]
  B -.->|asks for a signature| X[MetaMask]
  X -->|signed transaction| L
  A -.->|optional| M[Gemini or Ollama]
```

`DATABASE_BACKEND` in `.env` chooses the database. How D1 is used is described in [Cloudflare D1](D1.md).

Without Docker, SQLite replaces PostgreSQL and a signed development ledger replaces Besu. The rest of the code is the same.

| Part | Technology | Folder |
|---|---|---|
| Website | React, TypeScript, Vite, Tailwind CSS, Radix (shadcn/ui style), Framer Motion, Recharts, React Flow, Leaflet | `frontend/` |
| API | FastAPI, SQLAlchemy, Alembic, Argon2id, JWT, `cryptography` | `backend/app/` |
| Blockchain | Six Solidity contracts on a permissioned Besu network (QBFT, four validators) | `contracts/`, `infra/besu/` |
| Block explorer (optional) | Blockscout 9.0.2 (GPL v3), read-only and without internet access | `infra/explorer/` |

## Backend

| Module | Responsibility |
|---|---|
| `permissions.py` | The six roles and what each may do. The only place permissions are defined. |
| `access.py` | Which records a person may see. Organization isolation lives here. |
| `routers/` | HTTP endpoints: validate input, check permission, call a service |
| `services/` | Correlation, early warning, custody, evidence, playbooks, digital twin, PDF reports, vulnerability feed, demo tests |
| `ai/` | Indicator extraction, the rule engine, and optional AI models |
| `datalab/` | SENTINEL DATA LAB: generator, scenarios, importer, live sources, data quality and the automated tests |
| `chain/` | Wallet records: contracts, linked wallets, prepared transactions, and the worker that checks every receipt |
| `d1/` | Cloudflare D1: calls, local copy, migrations, moving data, backup ([details](D1.md)) |
| `audit.py` | The security audit log: who did what to which record, previous and new values, and the hash chain |
| `logs.py` | Application logs: one JSON line per event, with a level and a request ID |
| `ledger/` | One interface with two versions: `dev` and `besu` |
| `crypto.py` | File encryption, hashing, and signing keys |
| `out.py` | The shape of every JSON answer, including what is hidden from whom |
| `seed.py` | The fictional scenario, loaded only in demo mode |
| `setup.py` | The first administrator, from the website or the command line |

The menu hides what a role cannot use, but that is only for convenience. The API checks every request itself.

## Data model

The schema has 45 tables, created by the Alembic migrations in `backend/migrations/versions/`, or with Cloudflare D1 by the files in `backend/migrations/d1/`. They run when the API starts.

- **People:** roles, organizations, users
- **Incidents:** incidents, incident events, indicators, incident indicators, relationships, campaigns
- **Response:** response plans, response tasks, emergency rooms, room members, room updates
- **Intelligence:** analyses, shared intelligence, recipients, accesses, alerts, known vulnerabilities
- **Evidence:** evidence, verifications, custody events, custody transfers, lab copies, development ledger blocks
- **Blockchain:** wallets, wallet challenges, deployed contracts, transactions, and the snapshots behind each hash
- **Investigations:** investigations, members, linked incidents, notes, forensic reports
- **System:** notifications, audit logs, twin runs, demo test runs, settings
- **Data Lab:** datasets, dataset indicators, imported rows, automated test runs. Organizations, incidents, investigations and evidence made by the Data Lab name their dataset, so exactly those can be removed

Every incident has an origin: `demo`, `live`, `simulation`, `test`, `synthetic`, `public` or `feed`. The last three come from the Data Lab. The interface labels everything that is not `live`.

## Main flows

### A new incident
1. The report is saved, and indicators in its text (domains, links, addresses, hashes, senders, payment IDs) are extracted.
2. It is compared with other incidents. Shared indicators, similar wording, attack type and timing each add to a strength from 0 to 100, and each is shown as a reason. Attack type and timing alone never create a link.
3. A response plan is built from a playbook. People assign and finish its tasks. The platform never changes other systems.
4. Early warnings are calculated again from the last 30 days.

### New evidence
1. The file type and size are checked. The file is hashed with SHA-256 while it is encrypted with its own AES-256-GCM key.
2. Custody events are created. Each contains the hash of the previous event and is signed with the acting person's Ed25519 key.
3. The file's hash and each event's hash are recorded on the ledger. Besu needs a few seconds, so this happens in the background and is repeated until it succeeds. Until then the app says "Waiting for ledger".
4. A verification decrypts the stored file, hashes it again, and compares it with both the database and the ledger.

### A wallet record
1. The website asks the API to prepare it. The API checks the role, the wallet and duplicates, and tries the call on the node.
2. MetaMask shows the transaction. The person approves or declines it.
3. The website reports only the transaction hash. It cannot mark anything as confirmed.
4. The worker reads the receipt and compares sender, contract, input and event with what was prepared, then reads the value back from the contract. Only then the status is confirmed.
5. If a report gets lost, the worker finds the transaction on the blockchain by itself.

### An analysis
1. The rule engine always runs. It returns findings, each with the text that caused it.
2. If an AI model is configured, it adds an opinion that is checked against a fixed format. It cannot lower the score or add indicators. When the rules find little in a message, link, address or hash, it cannot raise the score above medium (40), and the page says that the two disagree.
3. The result names the engine that produced it. Links are read as text and never opened.

### A dataset
1. The generator turns the options and a seed into a plan. The same input gives the same plan, and nothing is stored yet.
2. The plan is carried out by the services that people use: reports, correlation, response plans, cases, evidence and custody. If a step fails, everything already made is removed.
3. The data quality rules check the stored records, and the result stays with the dataset.
4. An import works the same way, starting from the valid rows of a file. Columns that were not chosen are kept and never used as indicators.

The guides are in [data-lab/](data-lab/DATA_GENERATOR_GUIDE.md).

## Design decisions

- **Two records instead of one.** The automatic record works for everybody, also without a wallet. The wallet record adds a signature that the platform cannot make.
- **Only hashes go on the blockchain.** Files and personal data can never be removed from a chain, so they never go there.
- **One API process.** Rate limits and blockchain transaction numbers are kept in memory. Running several copies needs a shared store, such as Redis, and one dedicated recorder.
- **Local encrypted storage instead of MinIO.** The files are already encrypted by the application, so object storage would add a service without adding protection for a prototype.
