# Testing

| Check | Command | Needs |
|---|---|---|
| API: unit and integration tests | `cd backend`, then `python -m pytest` | `pip install -r requirements-dev.txt` |
| Website: unit tests | `cd frontend`, then `npm test` | `npm ci` |
| Website: types, style and build | `npm run typecheck`, `npm run lint`, `npm run build` | |
| Whole app in a real browser | `npm run e2e` | The running app and Google Chrome |
| Smart contracts | `cd contracts`, then `npm test` | `npm ci` |
| MetaMask in a real browser | `npm run e2e:wallet` | See below |
| Live mode in a real browser | `npm run e2e:live` | An empty throwaway installation in live mode, and Google Chrome |
| Data Lab test centre | **Data Lab > Automated Test Centre > Run all tests** | The running app in demo mode |
| Built-in demonstration | **Demo & Testing Centre > Run all tests** | The running app |

## API tests on PostgreSQL and Besu

By default the API tests use SQLite and the development ledger. To test what Docker uses, start the services and give their addresses:

```bash
docker compose up -d --wait postgres besu besu-2 besu-3 besu-4
cd backend
TEST_POSTGRES_URL="postgresql+pg8000://sentinel:<POSTGRES_PASSWORD from .env>@127.0.0.1:5442/sentinel" \
TEST_BESU_URL=http://127.0.0.1:8555 python -m pytest
```

The tests create their own databases and their own contract. They do not touch the app's records.

Sign in with Google is tested against `tests/fake_google.py`, a local stand-in that checks the secret, the one-time code and PKCE and signs its answers. No internet or Google account is needed.

With `TEST_D1=1` the whole suite uses the code for Cloudflare D1, against a local stand-in. See [Cloudflare D1](D1.md#tests).

## Browser tests

These flows need demo mode (`DEMO_MODE=true`).

```bash
cd frontend
npm run e2e                                      # the app on http://127.0.0.1:5173
BASE_URL=http://localhost:8080 npm run e2e       # Docker
npm run e2e -- evidence                          # only flows with this word in the name
```

In PowerShell, set the address first: `$env:BASE_URL = 'http://localhost:8080'`.

**The last flow resets the demo data.** It deletes all cases, so never run this against records you want to keep.

The fifteen flows cover sign-in and search, reporting, the copilot, a genuine bank SMS, evidence and custody transfer, tamper detection, the digital twin, sharing, emergency rooms, the graph and map, forensic reports, the demo centre, and three flows through the Data Lab with Judge Mode. They also fail when a page logs an error.

### MetaMask

These tests drive the real MetaMask extension with a new wallet for every run. They add records, so use a test installation in demo mode. Download the Chrome version from the [MetaMask releases](https://github.com/MetaMask/metamask-extension/releases), unpack it, and install the browser once with `npx playwright-core install chromium`.

```bash
cd frontend
export METAMASK=/path/to/the/unpacked/extension BASE_URL=http://localhost:8090
npm run e2e:wallet -- investigator               # connect, network, link, evidence, verification, custody, explorer
npm run e2e:wallet -- officer                    # incidents, threat reports, wallets without rights
NODE_CONTAINER=sentinel-check-besu-2-1 npm run e2e:wallet -- outage      # stops and starts this container
```

`investigator` and `officer` can run at the same time. The full test plan is in [BLOCKCHAIN.md](BLOCKCHAIN.md#test-plan).

### Live mode

`e2e:live` starts at the very first visit: it creates the administrator, opens every page, adds an organization and a person, and reports an incident. It also fails when a page shows demo content. Because it creates records, use a separate installation:

```bash
sed 's/^DEMO_MODE=.*/DEMO_MODE=false/; /^COMPOSE_PROJECT_NAME=/d' .env > /tmp/check.env
printf 'WEB_PORT=8090\nPOSTGRES_PORT=5452\nBESU_PORT=8565\nBESU_WS_PORT=8566\n' >> /tmp/check.env
docker compose -p sentinel-check --env-file /tmp/check.env up -d --build --wait
(cd frontend && BASE_URL=http://localhost:8090 npm run e2e:live)
docker compose -p sentinel-check --env-file /tmp/check.env down -v    # deletes the throwaway installation
rm /tmp/check.env
```

## Data Lab

The 30 tests of the test centre and their results are described in the [testing guide of the Data Lab](data-lab/TESTING_GUIDE.md). The last recorded run is in the [test report](data-lab/TEST_REPORT.md).

## Manual end-to-end check

This uses the demo data.

1. **Security officer:** report an incident that mentions `secure-kyc-update.example`. Under **Related incidents**, the shared domain is named as the reason.
2. **Same person:** in **Response plan**, assign a task and finish it. The progress changes.
3. **Police investigator:** open investigation INV-0001 and add an evidence file. Select **Verify the original**: it passes.
4. **Same person:** select **Check a file you have** and choose a different file. The check fails and the two hash strips differ.
5. **Same person:** transfer the evidence to Dr. Meera Iyer.
6. **Forensic expert:** accept custody. The history shows both people and says "History intact".
7. **Legal reviewer:** open the same case. Reading works, but there is no button to add or change anything.
8. **Analyst:** open `/app/evidence` directly. The app says that your role cannot open the page.
9. **Administrator:** open **Audit Logs**. All these steps are listed.

To see how an outage is handled, run `docker compose stop besu` and verify evidence again. The result is "Not confirmed" and VERIFICATION ERROR instead of a false pass. Run `docker compose start besu`, and the waiting records are added.
