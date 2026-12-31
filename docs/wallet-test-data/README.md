# Synthetic files for the wallet tests

Everything here is invented. Nobody and nothing in these files is real.

| File | What it is for | SHA-256 |
|---|---|---|
| `evidence-original.csv` | Upload and register this one | `c8f17ec26a4d72e9783402d30f6512cc8774dce2e7bdd997155a669c38edb844` |
| `evidence-changed.csv` | The same file with two letters changed (`login_ok` became `login_no`). It has the same size | `53941cb9e8f35024a062321246584278e14f134d3bb508b86d1522165749af66` |

Check a hash yourself, without the website:

```
Get-FileHash docs\wallet-test-data\evidence-original.csv        # Windows PowerShell
sha256sum docs/wallet-test-data/evidence-original.csv           # Linux
```

Text for a test incident (**Incidents > Report incident**):

> SYNTHETIC TEST. A test user opened a link to kyc-check.example and entered a password. The address 203.0.113.24 used it nine minutes later. Nothing happened in reality.

Text for a test threat report (**Intelligence Sharing > Share intelligence**):

> SYNTHETIC TEST. Block kyc-check.example and 203.0.113.24. Both are reserved for documentation and do not exist.
