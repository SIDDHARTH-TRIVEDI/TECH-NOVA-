# SENTINEL CORE

**Unified Cyber Threat Intelligence & Digital Evidence Management System**
Detect. Connect. Investigate. Defend.

SENTINEL CORE is a hackathon prototype that brings incident reports, threat intelligence, emergency response and digital evidence into one place. Organizations report incidents, the platform finds what they have in common, and investigators keep evidence with a history that shows any change.

It starts **empty, with real data only**: records come from the people who use it, and a live feed shows the vulnerabilities that attackers are using now. An optional demo mode adds a fictional scenario for presentations.

> This is a prototype. It has no connection to CERT-In, the police, courts or any government network.

## Start it

### With Docker (full setup, with the blockchain)

You need Docker with Compose, and about 4 GB of free memory. On Debian, see [docs/DEBIAN.md](docs/DEBIAN.md).

```bash
sh scripts/setup.sh              # Windows: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
docker compose up -d --build --wait
```

Open <http://localhost:8080>. The first start builds the images and creates the private blockchain, so it takes a few minutes. On the first visit, select **Set up your platform** and create your administrator account. Then add organizations and people under **Organizations**.

### Without Docker (quick look)

You need Python 3.12 or newer and Node.js 22.12 or newer. This uses SQLite and a **development ledger, which is not a blockchain**. The app says so wherever it shows a ledger record.

```bash
sh scripts/start-local.sh        # Windows: powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1
```

Open <http://127.0.0.1:5173>. Data is stored in `.sentinel-core-data` in your home folder, outside the project.

## Live and demo

| | Live mode (default) | Demo mode |
|---|---|---|
| `DEMO_MODE` in `.env` | `false` | `true` |
| Starts with | Nothing. You create the first administrator. | Fictional organizations, people and incidents, labelled DEMO DATA |
| Vulnerability feed | Real | Real |
| Sample texts, Demo & Testing Centre, Data Lab | Hidden | Available |

Give each mode a database of its own, so fictional and real records never mix. The project name does that. To switch, run `docker compose down` first (it keeps the data), change **both** lines in `.env`, and run `docker compose up -d --build --wait`:

```bash
COMPOSE_PROJECT_NAME=sentinel-core-live       # demo: sentinel-core-platform
DEMO_MODE=false                               # demo: true
```

The Attack Digital Twin is a training simulation in both modes and is labelled SIMULATION.

### Share the demo with a temporary public link

This opens the site on your computer to anyone who has the link, through a free [Cloudflare quick tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/). It needs no account. Use it only in demo mode, and set `COOKIE_SECURE=true` in `.env` first.

```bash
docker compose --profile share up -d tunnel      # start sharing
docker compose --profile share logs tunnel       # shows the link: use the last trycloudflare.com address
docker compose --profile share stop tunnel       # stop sharing
```

The link works while your computer and Docker are running, and it changes at every start. The demo password is public, so anyone with the link can sign in, also as the administrator. Stop sharing when you are done.

### Where the live data comes from

The feed is the [Known Exploited Vulnerabilities catalogue](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) published by CISA, the US cybersecurity agency, under CC0 1.0. It is free and needs no key. The server downloads it every six hours and sends nothing about you. CISA does not endorse this project. Set `THREAT_FEED=false` to turn it off.

## Demo accounts

These work only in demo mode. Choose a role on the sign-in page, or use the password `Sentinel@Demo2026`.

| Role | Email | What to look at |
|---|---|---|
| National Command Centre Administrator | `admin@sentinel.demo` | National picture, organizations, audit log, demo reset |
| Police Investigator | `police@sentinel.demo` | Investigations, evidence, custody transfers |
| Forensic Expert | `forensic@sentinel.demo` | Assigned evidence, signed reports |
| Organization Security Officer | `officer@sentinel.demo` | Reporting, copilot, response tasks, sharing |
| Court / Legal Reviewer | `legal@sentinel.demo` | Read-only cases and custody history |
| General Authorized Analyst | `analyst@sentinel.demo` | Relationship graph, early warnings, analytics |

More accounts for other organizations: `hospital`, `campus`, `retail`, `power`, `police2` and `forensic2`, all `@sentinel.demo`.

## The 12 features, the Data Lab and the live feed

| Feature | Where | What it does |
|---|---|---|
| National Cyber Threat Radar | National Threat Radar | Incidents on a map of India, with filters |
| AI Threat Intelligence Copilot | AI Intelligence Copilot | Scores an email, SMS, link, address, hash or report and shows the reason for every point |
| Cyber Attack Relationship Graph | Threat Relationship Graph | Shows which incidents share indicators, and why |
| AI Incident Response Copilot | Incident Response Copilot | Builds a response plan with tasks people assign and finish |
| Digital Evidence Vault | Evidence Vault | Encrypts, hashes and registers every file |
| Blockchain Chain of Custody | Chain of Custody | Signed, linked events recorded on Hyperledger Besu |
| Blockchain & Wallet | Blockchain & Wallet | People sign evidence, custody events, incidents and threat reports with their own MetaMask wallet |
| Evidence Tamper Detection Simulator | Tamper Detection Lab | Change one byte in a copy and see the check fail |
| Evidence Investigation Room | Forensic Investigation Room | Cases, teams, notes and signed forensic reports |
| Cyber Attack Digital Twin | Attack Digital Twin | Plays a simulated phishing attack, with and without defences |
| Secure Intelligence Sharing | Intelligence Sharing | Removes personal details, limits recipients and records who opened an item |
| Emergency Cyber Coordination Room | Emergency Coordination | One place for several organizations during a serious incident |
| Threat Intelligence Early Warning | Early Warning Centre | Finds patterns across reports, with the observations behind them |
| SENTINEL DATA LAB (demo mode) | Data Lab | Makes practice data and complete scenarios, imports research datasets, tests the platform, and guides a demonstration in Judge Mode |
| Live vulnerability feed | Live Vulnerability Feed | Real vulnerabilities that attackers use now, with search and advice |

## Settings

`scripts/setup` creates `.env` from [.env.example](.env.example), which explains every setting.

- **Keep a copy of `MASTER_KEY`.** Without it, stored evidence cannot be opened.
- **AI is optional.** By default a rule engine does the analysis, and the app says that no AI model is used. Set `AI_PROVIDER=gemini` with a free-tier `GEMINI_API_KEY`, or `AI_PROVIDER=ollama` for a model on your own computer. With Gemini, the text you analyse is sent to Google, so do not use it for confidential material.
- **Before other computers can reach the site**, finish the first setup, because whoever opens an empty platform first becomes its administrator. Then serve it over HTTPS and set `COOKIE_SECURE=true`.
- **Forgot the administrator password?** Run `docker compose exec api python -m app.create_admin` with the same email address.

Run `docker compose up -d` after a change.

## Sign in with Google (optional)

People can sign in with their own Google account instead of a password. It costs nothing. Until you set it up, the button does not appear.

1. Open the [Personal mode page](https://console.cloud.google.com/auth/overview/personal) of the Google Cloud Console. In this mode only your own Google account can sign in, and that cannot be changed later. For a team, use [Get started](https://console.cloud.google.com/auth/overview) with the audience **External**, then **Clients > Create client**.
2. Choose **Web application** and add this authorized redirect URI: `http://localhost:8080/api/auth/google/callback`
3. Copy the client ID and the client secret. Google shows the secret only once.
4. Put both in `.env`, as `GOOGLE_CLIENT_ID=` and `GOOGLE_CLIENT_SECRET=`, and run `docker compose up -d --wait`.
5. Sign in as the administrator, open **Organizations > Add person**, and enter the Google address and a role. Leave the password empty.
6. Sign out and choose **Sign in with Google**.

Google only confirms who somebody is. Nobody gets in without an account that an administrator created. If people open the site at another address, set `SITE_URL` in `.env` and use that address in step 2. `redirect_uri_mismatch` means that the two differ.

## MetaMask (optional)

People can sign evidence hashes, custody events, incidents and threat reports with their own [MetaMask](https://metamask.io) wallet. Open **Blockchain & Wallet** and follow the four steps. It costs nothing. [docs/BLOCKCHAIN.md](docs/BLOCKCHAIN.md) explains the setup, the smart contracts and the test plan.

**Do you have an installation from before this function?** Run `scripts/upgrade-network` once. It keeps every record.

## Block explorer (optional)

[Blockscout](https://github.com/blockscout/blockscout), an independent program, shows the blocks, transactions and contracts of the private Besu network at <http://localhost:8083>. It only reads the blockchain, has a database of its own and needs about 0.8 GB of memory.

```
docker compose --profile explorer up -d --wait explorer
npm --prefix contracts ci
node contracts/verify.mjs
```

The first command downloads about 0.5 GB once. The other two are needed once per network and after new contracts: Blockscout compiles the source code of all contracts and compares it with the blockchain. After that, everything works without internet.

To compare a record, open an evidence item, select **Show proof** next to a custody event and copy the transaction. Paste it into the search field of the explorer and select **View details**: `sha256Hash` is the hash of that event. In the evidence step of Judge Mode, the transaction belongs to the file, and `sha256Hash` is the SHA-256 of the file. Balances and contract code always show the current state, also for old blocks.

- Stop only the explorer: `docker compose --profile explorer stop explorer explorer-web explorer-api explorer-db`
- Stop everything while the explorer runs: `docker compose --profile explorer down`

## Troubleshooting

| Problem | Solution |
|---|---|
| `run scripts/setup first` | `.env` is missing. Run the setup script. |
| A port is already in use | Set `WEB_PORT`, `POSTGRES_PORT`, `BESU_PORT`, `BESU_WS_PORT` or `EXPLORER_PORT` in `.env`. |
| The API cannot sign in to PostgreSQL | `.env` was created again, but the database still has the old password. Restore the old `.env`. For demo data only, `docker compose down -v` **deletes everything** and starts fresh. |
| "Waiting for ledger" does not go away | Check `docker compose ps besu` and `docker compose logs besu`. Records are kept and sent once Besu is back. |
| `docker compose down` says "Resource is still in use" | The block explorer is running. Use `docker compose --profile explorer down`. |
| "The sign-in with Google did not work" | `docker compose logs api` shows the reason. `invalid_client` means that the client ID or secret in `.env` is wrong. |
| "Too many attempts" at sign-in | Wait a few minutes. Failed sign-ins are limited. |
| Evidence cannot be opened | `MASTER_KEY` is different from the one used when the file was added. |
| Windows blocks the script | Use the full command above, with `-ExecutionPolicy Bypass`. |
| Nobody can sign in or save, but pages open | With `DATABASE_BACKEND=d1` this means that Cloudflare D1 cannot be reached. Check the internet connection. See [Cloudflare D1](docs/D1.md#limits). |
| The vulnerability feed is empty | The server needs access to `www.cisa.gov`. It tries again every 10 minutes. |
| Your records disappeared after a change in `.env` | Check `COMPOSE_PROJECT_NAME`. Each name has a database of its own, and nothing is deleted. |
| Data looks wrong before a demo | Sign in as the administrator and use **Demo & Testing Centre > Reset demo data**. |

`docker compose logs api` shows what the API does, one JSON object per line. Every answer has a header `X-Request-ID`, which is also in the logs and in the audit log. `docker compose down` stops everything and keeps the data.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): parts, data model and main flows
- [Security and limits](docs/SECURITY.md): what the platform proves, and what it does not
- [Blockchain and MetaMask](docs/BLOCKCHAIN.md): the Besu network, wallets, smart contracts and the test plan
- [Cloudflare D1](docs/D1.md): using D1 as the database, moving records, backup and going back
- [API](docs/API.md): all endpoints
- [Testing](docs/TESTING.md): automated tests and a manual end-to-end check
- Data Lab: [generator](docs/data-lab/DATA_GENERATOR_GUIDE.md), [scenarios](docs/data-lab/SCENARIO_GUIDE.md), [dataset format and import](docs/data-lab/DATASET_FORMAT.md), [tests](docs/data-lab/TESTING_GUIDE.md) and [judge demonstration](docs/data-lab/JUDGE_DEMO_GUIDE.md)
- [Presentation](docs/PRESENTATION.md): a six-minute hackathon demo
- [Debian setup](docs/DEBIAN.md)

## Credits

State boundaries come from [DataMeet](https://github.com/datameet/maps) (CC BY 4.0) and were simplified. They are an illustration, not an official map. The map is drawn with [Leaflet](https://leafletjs.com), the graph with [React Flow](https://reactflow.dev), and the text is set in [Geist](https://vercel.com/font) (SIL Open Font License).
