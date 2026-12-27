# Testing guide

**Data Lab > Automated Test Centre** runs 30 tests against the running platform. Each one sends real requests or uses the real services, with test records of its own. Test records are marked `test`, stay out of the normal pages and are deleted later.

## Results

| Result | Meaning |
|---|---|
| PASS | The platform did what was expected |
| FAIL | It did not. The row shows what happened and the error |
| SKIPPED | The test does not apply here. Without a blockchain node, the two blockchain tests are skipped |
| PENDING | No answer yet. This is shown when the blockchain node cannot be reached |

SKIPPED and PENDING never count as passed.

## The tests

| Category | Tests |
|---|---|
| A Authentication and Authorization | A1 sign-in, A2 protected addresses, A3 roles, A4 changed session token |
| B Organization Isolation | B1 private incident, B2 evidence outside the case, B3 search |
| C Incident Creation | C1 valid report, C2 faulty reports |
| D Indicator Validation | D1 valid and invalid indicators, D2 same indicator in two spellings |
| E Correlation | E1 shared indicator, E2 nothing in common |
| F Evidence Upload | F1 upload, F2 unsuitable files |
| G SHA-256 Verification | G1 value published by NIST, G2 original and one changed bit |
| H Tampering Detection | H1 three kinds of change |
| I Blockchain Registration | I1 new record with a confirmed transaction, I2 reading the contract |
| J Custody Verification | J1 hand-over, J2 all stored histories |
| K Investigation Management | K1 life of a case |
| L Incident Response | L1 response plan |
| M Dataset Import Validation | M1 import report, M2 unusable files, M3 labels and unknown columns |
| N API Reliability | N1 answers of the API, N2 error answers, N3 data quality |

Open a row to see what the test checks, what was expected, what happened, how long it took and when.

## Reports

**Report as PDF** and **Report as CSV** contain every result, the environment (database, ledger and analysis engine) and any problem. [TEST_REPORT.md](TEST_REPORT.md) is the record of the checks that were run when the Data Lab was built.

## Analysis tests

The second tab asks the Intelligence Copilot six prepared questions: a suspicious email, a harmless link, two connected incidents, a severity, an explanation and response advice. Each has a property that the answer must have.

- `AI_MODEL`: the configured model took part in the answer.
- `RULE_BASED_DEMO`: the built-in rules answered, because no model is set up or it did not reply.

A model can answer differently each time, so an analysis test can fail once and pass the next time. The page shows the real answer either way.

## Automated tests for developers

```bash
cd backend && python -m pytest tests/test_datalab.py     # generator, importer, connectors, removal, permissions
cd frontend && npm run e2e -- "data lab"                 # three flows in a real browser
```

The browser flows create and delete datasets. The full `npm run e2e` also resets the demo data. See [Testing](../TESTING.md).
