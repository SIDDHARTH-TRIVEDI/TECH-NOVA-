# Test report of SENTINEL DATA LAB

Date: 26 December 2026. All checks ran on a separate copy of the platform, so no existing records were used or changed.

## Summary

| Check | Environment | Result |
|---|---|---|
| Automated Test Centre | Docker: PostgreSQL, Hyperledger Besu, built-in rules | 30 of 30 passed |
| Backend tests | SQLite, development ledger | 180 of 180 passed |
| Backend tests | PostgreSQL, Hyperledger Besu | 180 of 180 passed |
| Website unit tests | | 15 of 15 passed |
| Flows in Google Chrome | Docker: PostgreSQL, Hyperledger Besu | 15 of 15 passed |
| Blockchain node switched off | Docker | No test failed. The 5 tests that need the node were PENDING. Evidence was accepted, and recorded after the node returned |
| Largest dataset: 150 incidents, 20 organizations, 20 files | SQLite, development ledger | Made in 4 seconds, removed in under 1 second |
| Six AI analysis tests | Local Ollama model qwen3:4b, own temporary database | 6 of 6 passed. The model itself answered each time, in 4 to 23 seconds |

## Not tested

- URLhaus and PhishTank with a real key. Simulated answers were used.
- The complete original files of CIC-IDS2017 and UNSW-NB15. Small files in their layout were used.
- A computer without any internet connection.

## Every test of the test centre

Run RUN-0003. The original files are [TEST_REPORT.pdf](TEST_REPORT.pdf) and [TEST_REPORT.csv](TEST_REPORT.csv).

| ID | Test | What happened | Result | Time |
|---|---|---|---|---|
| A1 | Sign-in | Unknown account: 401. Correct password: 200 | PASS | 152 ms |
| A2 | Protected addresses | 5 protected addresses answered 401 | PASS | 21 ms |
| A3 | Roles | 4 actions outside the role were refused with 403 | PASS | 33 ms |
| A4 | Changed session token | A changed token and a token of an ended session were refused with 401 | PASS | 15 ms |
| B1 | Private incident | Owner: 200. 2 other organizations: 404 for reading and for changing | PASS | 127 ms |
| B2 | Evidence outside the case | Assigned investigator: 200. Three people outside the case: 404 | PASS | 120 ms |
| B3 | Search | Owner: 1 result. Another organization: no result | PASS | 76 ms |
| C1 | Valid report | INC-0066 was saved with every field unchanged and 1 indicator | PASS | 103 ms |
| C2 | Faulty reports | 5 of 5 faulty reports were refused with 422 | PASS | 33 ms |
| D1 | Valid and invalid indicators | 6 valid indicators were stored in one spelling, 7 invalid ones were refused | PASS | 0 ms |
| D2 | Same indicator, two spellings | Two spellings of a link became one, and 3 different indicators were found | PASS | 0 ms |
| E1 | Shared indicator | Linked with strength 65/100 through shared-102502351250.example. This does not prove the same attacker. | PASS | 65 ms |
| E2 | Nothing in common | Two reports without anything in common were not linked | PASS | 61 ms |
| F1 | Upload | EV-2026-0037: 57 bytes stored encrypted, the path in the file name was removed | PASS | 35 ms |
| F2 | Unsuitable files | 5 unsuitable files were refused, one of them for its size | PASS | 0 ms |
| G1 | Published hash | SHA-256 of “abc” is ba7816bf8f01cfea…, as published by NIST, before and after storage | PASS | 0 ms |
| G2 | Original and one changed bit | Original: PASS. Changed copy: MISMATCH (fe80b44db83b… vs fb79508fb046…). Recorded on: Hyperledger Besu (permissioned network) | PASS | 3086 ms |
| H1 | Three kinds of change | 3 changed copies were detected, an exact copy was accepted, and the original stayed the same | PASS | 3549 ms |
| I1 | New record on the blockchain | Transaction 0xfda95b588c27e5ba… in block 147 | PASS | 4563 ms |
| I2 | Reading the contract | The contract returned the same SHA-256 for EV-2026-0040, recorded in block 147 | PASS | 11 ms |
| J1 | Hand-over | 6 signed events are in order, and the ledger is still confirming them: Hyperledger Besu (permissioned network) | PASS | 3527 ms |
| J2 | All stored histories | 26 histories are complete and signed. The ledger confirms 26 of them | PASS | 231 ms |
| K1 | Life of a case | Opened, noted, refused to close without a conclusion, closed, and locked afterwards | PASS | 102 ms |
| L1 | Response plan | 15 of 15 tasks finished, progress 100% | PASS | 44 ms |
| M1 | Import report | 8 rows, 2 valid, 2 missing, 3 invalid, 1 duplicates | PASS | 2 ms |
| M2 | Unusable files | 4 unusable files were refused with an explanation | PASS | 29 ms |
| M3 | Labels and unknown columns | The sample is recognized as SYNTHETIC, other files as PUBLIC_DATASET. 4 unknown columns are kept but not used | PASS | 2 ms |
| N1 | Answers of the API | 11 of 11 addresses answered 200. The slowest was /api/tasks with 174 ms | PASS | 545 ms |
| N2 | Error answers | 4 faulty requests got a clear answer without internal details | PASS | 32 ms |
| N3 | Data quality | 5 datasets passed 55 of 55 data rules | PASS | 104 ms |
