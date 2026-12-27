# Dataset format

## Labels

| Label | Meaning | Origin in the database |
|---|---|---|
| `SYNTHETIC` | Made by the Data Lab. It never happened. | `synthetic` |
| `PUBLIC_DATASET` | Imported from a published dataset. It does not describe an attack on anyone here. | `public` |
| `LIVE_FEED` | Really downloaded from a live source, with the time of the download. | `feed` |

A file gets the label `SYNTHETIC` on import only when its rows carry that label themselves. Every other file becomes `PUBLIC_DATASET`. Public and live records stay off the map of India, because the datasets name no place.

## JSON export

```json
{
  "format": "sentinel-dataset",
  "version": 1,
  "label": "SYNTHETIC",
  "notice": "SYNTHETIC DATA - ...",
  "dataset": {"reference": "DS-0002", "name": "...", "kind": "generated", "seed": 2027, "options": {}, "source": null, "created_at": "..."},
  "organizations": [], "incidents": [], "indicators": [], "investigations": [], "evidence": [], "records": []
}
```

| List | Fields |
|---|---|
| `organizations` | id, name, kind, city, state, created_at, department, contact_role, risk_level, risk_factors, label |
| `incidents` | id, reference, title, description, organization, category, severity, status, detected_at, reported_at, resolved_at, assigned_to, indicators, related, risk, label |
| `indicators` | id, type, value, category, severity, confidence, first_seen, last_seen, source, explanation, incidents |
| `evidence` | id, reference, filename, kind, size, sha256, status, custodian, collected_at, ledger, label |
| `investigations` | id, reference, title, summary, status, lead, created_at |
| `records` | the imported rows, as they were read |

The export contains only what the person who exports may see. Evidence files are listed with their hash, and the files themselves are not included. An export can be imported again as an **Incident list**.

The CSV export is a zip file with one table for each list. Cells that a spreadsheet would run as a formula start with an apostrophe.

## Import

CSV or JSON, up to 10 MB and 20,000 rows. Up to 2,000 rows are stored and at most 150 incidents are made from them. For a large dataset, cut out the first few thousand rows.

| Kind | Needed columns | What is made |
|---|---|---|
| CIC-IDS2017 | `Label` | One incident for each attack label |
| UNSW-NB15 | `attack_cat` | One incident for each attack family |
| Phishing link list | `url` | One incident with up to 100 of the links |
| Incident list | title, description, category, date | One incident for each row |

You can choose other column names on the page. Columns that the importer does not know are kept with the row and are never treated as threat indicators. Normal traffic is counted and not imported.

Every row gets one result: valid, missing values, invalid, duplicate or normal traffic. The report gives the reason for each row that was left out.

In PhiUSIIL, `1` means genuine and `0` means phishing, the opposite of most lists. The importer notices this and fills in `0` as the value that means phishing.

## Public datasets and their terms

The platform does not include these datasets. Download them from the publisher and check the current terms yourself.

| Dataset | Source | Terms, as checked in December 2026 |
|---|---|---|
| CIC-IDS2017 | [University of New Brunswick](https://www.unb.ca/cic/datasets/ids-2017.html) | Available for researchers. Cite Sharafaldin, Lashkari and Ghorbani, 2018 |
| UNSW-NB15 | [UNSW Canberra](https://research.unsw.edu.au/projects/unsw-nb15-dataset) | Free for academic research. Ask the authors before commercial use. The project page could not be opened when this was written, so check it |
| PhiUSIIL | [UCI Repository](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset) | CC BY 4.0 |

## Live sources (optional)

| Source | Setting in `.env` | Limit used here |
|---|---|---|
| [URLhaus](https://urlhaus.abuse.ch/api/) | `URLHAUS_AUTH_KEY` | One download in 5 minutes |
| [PhishTank](https://phishtank.org/developer_info.php) | `PHISHTANK_APP_KEY` | One download in 60 minutes |

Each download takes the newest 50 entries. The links are stored as text and never opened. The key stays on the server and appears in no answer or log. When a source cannot be reached, nothing is imported and everything else keeps working.

These two connectors were tested with simulated answers. They have not been tested with a real key.

OpenPhish is not included, because its terms do not allow use in a threat intelligence platform.

## Samples

[samples/](samples/) holds four small files to import and one exported dataset. All of them are synthetic.
