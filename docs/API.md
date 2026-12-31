# API

The API describes itself at <http://localhost:8080/api/docs> (or <http://127.0.0.1:8000/api/docs> without Docker). You can try every endpoint there: select **Authorize** and sign in. That page loads its viewer from the internet. The description itself is at `/api/openapi.json`.

- The website uses a cookie. Other programs can get a token from `POST /api/auth/token` and send it as `Authorization: Bearer <token>`.
- Errors have the form `{"detail": "message"}`. Invalid input gives status 422 and adds `fields`, with one message per field.
- Status 403 means that the role may not do this. Status 404 is also used for records that are not shared with you.
- Status 429 means too many requests.

## Sign-in

| Method | Address | Purpose |
|---|---|---|
| POST | `/api/auth/login` | Login |
| GET | `/api/auth/google` | Sign in with Google: sends the browser to Google |
| GET | `/api/auth/google/callback` | Sign in with Google: the browser returns here |
| POST | `/api/auth/token` | Sign in for the API documentation page |
| POST | `/api/auth/logout` | Logout |
| GET | `/api/auth/me` | Me |
| POST | `/api/auth/password` | Change Password |
| POST | `/api/auth/onboarded` | Finish Onboarding |
| GET | `/api/auth/site` | What the public pages need to know: demo mode, whether the first setup is open, and the address for Google sign-in |
| POST | `/api/auth/setup` | Create the first administrator. Works once, on an empty system |
| GET | `/api/auth/demo-accounts` | Demo sign-ins. Empty unless DEMO_MODE is on |

## Overview and analytics

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/overview` | Overview |
| GET | `/api/radar` | Incidents for the map. Those not shared with you show category, severity and state only |
| GET | `/api/analytics` | Analytics |
| GET | `/api/activity` | Latest actions you are allowed to see, newest first |
| GET | `/api/notifications` | Notifications |
| POST | `/api/notifications/read` | Mark one notification, or all, as read |
| GET | `/api/search` | Search |
| GET | `/api/health` | Health |

## Live threat feed

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/vulnerabilities` | Vulnerabilities that attackers are known to use, newest first. `q`, `ransomware`, `offset` and `limit` filter the list |
| GET | `/api/vulnerabilities/latest` | The newest entries, for the public start page |

## Incidents and response

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/incidents/options` | Choices for the incident forms |
| GET | `/api/incidents` | List Incidents |
| POST | `/api/incidents` | Create Incident |
| GET | `/api/incidents/export.csv` | Export |
| GET | `/api/incidents/{incident_id}` | Read Incident |
| PATCH | `/api/incidents/{incident_id}` | Update Incident |
| POST | `/api/incidents/{incident_id}/notes` | Add Note |
| POST | `/api/incidents/{incident_id}/indicators` | Add Indicators |
| GET | `/api/incidents/{incident_id}/people` | People who can be given work on this incident |
| POST | `/api/incidents/{incident_id}/plan` | Generate the response plan |
| POST | `/api/incidents/{incident_id}/tasks` | Add Task |
| GET | `/api/tasks` | Response tasks you can see |
| PATCH | `/api/tasks/{task_id}` | Update Task |

## Threat intelligence

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/copilot/engine` | Which engine analyses text |
| GET | `/api/copilot/analyses` | List Analyses |
| POST | `/api/copilot/analyses` | Analyze |
| GET | `/api/copilot/analyses/{analysis_id}/report.pdf` | Analysis Report |
| GET | `/api/graph` | Organizations, incidents, indicators and campaigns, with their connections |
| POST | `/api/intel/redact` | Preview what recipients would see |
| GET | `/api/intel` | List Intel |
| POST | `/api/intel` | Share Intel |
| POST | `/api/intel/{intel_id}/open` | Read an item. Other organizations' access is recorded |
| POST | `/api/intel/{intel_id}/revoke` | End future access. Copies already made cannot be recalled |
| GET | `/api/alerts` | List Alerts |
| POST | `/api/alerts/scan` | Look for patterns now |
| POST | `/api/alerts/{alert_id}/acknowledge` | Acknowledge |
| POST | `/api/copilot/analyses/{analysis_id}/attach` | Add an analysis' indicators to an incident |

## Evidence and custody

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/evidence` | List Evidence |
| POST | `/api/evidence` | Upload |
| GET | `/api/evidence/{evidence_id}` | Read Evidence |
| POST | `/api/evidence/{evidence_id}/verify` | Hash the stored original again and compare |
| POST | `/api/evidence/{evidence_id}/verify-file` | Compare a file you have with the recorded hash |
| POST | `/api/evidence/{evidence_id}/open` | Get the file. The access is recorded first |
| POST | `/api/evidence/{evidence_id}/transfer` | Transfer |
| GET | `/api/custody/transfers` | Transfers you sent or received |
| POST | `/api/custody/transfers/{transfer_id}` | Decide |
| GET | `/api/custody/events` | Latest custody events you can see |

## Blockchain and wallets

Every `prepare` address answers with the transaction for the wallet, or with a clear reason why it is not possible. Only the server sets a transaction to confirmed.

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/chain` | The network, your wallet and the totals |
| GET | `/api/chain/contracts` | Addresses, versions and functions of the smart contracts |
| GET | `/api/chain/transactions` | Your transactions. Administrators see all of them |
| GET | `/api/chain/transactions/{tx_id}` | Read Transaction |
| GET | `/api/chain/lookup/{tx_hash}` | Any transaction, read from the blockchain now |
| POST | `/api/chain/transactions/{tx_id}/submitted` | The wallet sent it. The server checks what really happened |
| POST | `/api/chain/transactions/{tx_id}/not-sent` | The wallet did not send it, for example because it was declined |
| GET | `/api/chain/evidence/{evidence_id}` | Registration and signed custody events of evidence, read from the contracts |
| POST | `/api/chain/evidence/{evidence_id}/prepare` | Prepare the registration of an evidence hash |
| POST | `/api/chain/evidence/{evidence_id}/custody/prepare` | Prepare signing your own custody events |
| GET | `/api/chain/incidents/{incident_id}` | Registered versions of an incident, checked against the contract |
| POST | `/api/chain/incidents/{incident_id}/prepare` | Prepare the registration of an incident, or of its newest version |
| GET | `/api/chain/intel/{intel_id}` | Whether a threat report is still the registered one, and how it was shared |
| POST | `/api/chain/intel/{intel_id}/prepare` | Prepare the registration of a threat report |
| POST | `/api/chain/intel/{intel_id}/sharing/prepare` | Prepare recording that a report was shared, or that access ended |
| POST | `/api/wallets/challenge` | A text to sign, to prove that you control a wallet |
| GET | `/api/wallets` | All linked wallets |
| POST | `/api/wallets` | Link the wallet that signed the text. An administrator has to approve it |
| POST | `/api/wallets/{wallet_id}/{decision}` | Approve, reject or remove a wallet |

## Tamper detection lab

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/lab` | Your lab files |
| POST | `/api/lab` | Register an original file, or the built-in sample |
| POST | `/api/lab/{evidence_id}/copies` | Make a modified copy. The original is only read |
| POST | `/api/lab/{evidence_id}/copies/{copy_id}/verify` | Verify a copy against the original's record |
| POST | `/api/lab/{evidence_id}/copies/{copy_id}/download` | Download Copy |

## Investigations

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/investigations` | List Investigations |
| POST | `/api/investigations` | Create |
| GET | `/api/investigations/people` | People who can be assigned to investigations |
| GET | `/api/investigations/{investigation_id}` | Read |
| PATCH | `/api/investigations/{investigation_id}` | Update |
| POST | `/api/investigations/{investigation_id}/notes` | Add Note |
| POST | `/api/investigations/{investigation_id}/members/{user_id}` | Add Member |
| DELETE | `/api/investigations/{investigation_id}/members/{user_id}` | Remove Member |
| POST | `/api/investigations/{investigation_id}/incidents/{incident_id}` | Add Incident |
| POST | `/api/investigations/{investigation_id}/reports` | Write Report |
| POST | `/api/investigations/reports/{report_id}/finalize` | Sign a report. It can no longer be changed |
| DELETE | `/api/investigations/reports/{report_id}` | Delete Draft |
| POST | `/api/investigations/{investigation_id}/report.pdf` | Final investigation report. Generating it is recorded |

## Emergency coordination

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/rooms` | List Rooms |
| POST | `/api/rooms` | Open Room |
| GET | `/api/rooms/{room_id}` | Read Room |
| POST | `/api/rooms/{room_id}/updates` | Post Update |
| PUT | `/api/rooms/{room_id}/members` | Add an organization or change its responsibility |
| DELETE | `/api/rooms/{room_id}/members/{org_id}` | Remove Member |
| POST | `/api/rooms/{room_id}/close` | Close Room |

## Attack digital twin

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/twin/scenario` | Scenario |
| POST | `/api/twin/runs` | Start |
| POST | `/api/twin/runs/{run_id}/step` | Step |
| POST | `/api/twin/runs/{run_id}/reset` | Reset Run |
| POST | `/api/twin/runs/{run_id}/incident` | Save the finished simulation as an incident marked SIMULATION |

## Demo and testing

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/demo/tests` | Tests |
| POST | `/api/demo/tests/{key}` | Run one test |
| POST | `/api/demo/reset` | Delete every case record and load the demo scenario again |

## Data Lab

Only in demo mode, for administrators, police investigators and analysts. Deleting needs an administrator.

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/data-lab` | Totals, all counted from stored records |
| POST | `/api/data-lab/datasets` | Generate a dataset from options and a seed |
| POST | `/api/data-lab/scenarios/{key}` | Create one of the four complete scenarios |
| POST | `/api/data-lab/evidence-samples` | Create sample evidence files in a case of their own |
| GET | `/api/data-lab/datasets/{dataset_id}` | Read |
| GET | `/api/data-lab/datasets/{dataset_id}/records` | Imported rows as they were read |
| GET | `/api/data-lab/datasets/{dataset_id}/export` | Download a dataset. Evidence files are listed with their hash, not included |
| POST | `/api/data-lab/datasets/{dataset_id}/quality` | Check the data quality rules again |
| POST | `/api/data-lab/datasets/{dataset_id}/analyze` | Analyse the scenario's message with the platform's copilot |
| GET | `/api/data-lab/datasets/{dataset_id}/custody` | Every evidence file with its history, checked now |
| POST | `/api/data-lab/datasets/{dataset_id}/tamper` | Change a copy in memory and compare it. The original is only read |
| GET | `/api/data-lab/imports` | Supported datasets, sample files and limits |
| POST | `/api/data-lab/imports` | Import the valid rows |
| GET | `/api/data-lab/imports/samples/{name}` | Sample |
| POST | `/api/data-lab/imports/preview` | Read a file and suggest a mapping. Nothing is stored |
| POST | `/api/data-lab/imports/check` | Validate every row with the chosen columns. Nothing is stored |
| GET | `/api/data-lab/connectors` | List Connectors |
| POST | `/api/data-lab/connectors/{key}/fetch` | Download the newest entries of a live feed |
| GET | `/api/data-lab/ai-checks` | List Ai Checks |
| POST | `/api/data-lab/ai-checks/{key}` | Ask the copilot one prepared question |
| GET | `/api/data-lab/tests` | All tests and the latest runs |
| POST | `/api/data-lab/runs` | Start a run. Each test is then executed with /next |
| POST | `/api/data-lab/runs/{run_id}/next` | Execute the next test of a run |
| GET | `/api/data-lab/runs/{run_id}` | Read Run |
| GET | `/api/data-lab/runs/{run_id}/report.csv` | Run Csv |
| GET | `/api/data-lab/runs/{run_id}/report.pdf` | Run Pdf |
| POST | `/api/data-lab/reset` | Delete the selected datasets, and nothing else |

## Administration

| Method | Address | Purpose |
|---|---|---|
| GET | `/api/organizations` | List Orgs |
| POST | `/api/organizations` | Create Org |
| PATCH | `/api/organizations/{org_id}` | Update Org |
| GET | `/api/users` | List Users |
| POST | `/api/users` | Create User |
| PATCH | `/api/users/{user_id}` | Update User |
| GET | `/api/roles` | Roles |
| GET | `/api/audit` | Audit Log |
| GET | `/api/audit/check` | Check that no earlier entry was changed or removed |
| GET | `/api/audit/export.csv` | Audit Export |
| GET | `/api/settings` | Read Settings |
| PATCH | `/api/settings` | Update Settings |

