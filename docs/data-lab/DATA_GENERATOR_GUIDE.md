# Data generator guide

SENTINEL DATA LAB makes practice data for SENTINEL CORE, imports research datasets, and tests the platform. It is a part of the platform, not a second system: it uses the same database, the same accounts and the same services.

It exists only in **demo mode** (`DEMO_MODE=true`). In live mode the pages are hidden and the API refuses every request.

## Who may use it

| Action | Administrator | Police investigator | Analyst | Others |
|---|---|---|---|---|
| Generate, import, export, run tests | Yes | Yes | Yes | No |
| See the evidence files of a dataset | Yes | Yes, in cases they belong to | No | Through their normal pages |
| Delete datasets | Yes | No | No | No |

## Generate a dataset

1. Open **Data Lab > Dataset Generator**.
2. Choose a size, or type your own numbers.

   | Size | Organizations | Incidents | Evidence files | Days |
   |---|---|---|---|---|
   | Small | 3 | 10 | 3 | 14 |
   | Medium | 6 | 40 | 8 | 30 |
   | Large | 12 | 120 | 15 | 60 |
   | Limit | 20 | 150 | 20 | 365 |

3. Set the types of incident with the sliders. Zero leaves a type out.
4. Leave severity as it is, or choose the shares yourself.
5. Select **Generate dataset**. The page of the new dataset opens.

Only one job runs at a time, so a large job cannot overload the computer.

### The same data again

The same seed, choices and last day always give the same organizations, incidents, indicators and file contents. References such as INC-0031, record IDs and signatures are new each time. If you leave **Last day** empty, today is used, so write down the date from the export when you want to repeat a dataset later.

## Evidence samples

**Dataset Generator > Evidence samples** makes one case that holds the files you choose: a suspicious email (EML), a security log (LOG), sign-in records (CSV), collection metadata (JSON), an investigation document (TXT) and an incident report (PDF).

Every file says inside that it is synthetic. The server calculates its SHA-256 from the real bytes, encrypts it and starts its chain of custody.

## Where the records appear

Everything becomes a normal record with the label SYNTHETIC. You find it under Incident Management, the Threat Relationship Graph, the Threat Radar, Analytics, Early Warning, the Evidence Vault, Chain of Custody, Investigations, response tasks and Organizations.

Generated organizations have no usable accounts. Reports need a reporter, so each organization has one account that is switched off and has a random password that nobody knows.

## How the risk score is calculated

| Part | Points |
|---|---|
| Severity | low 15, medium 35, high 60, critical 80 |
| Indicators | 2 for each, at most 10 |
| Possibly related incidents | 3 for each, at most 9 |
| Status | contained −10, resolved or closed −30 |

The result stays between 0 and 100. It orders work. It is not the probability of an attack. Select a score on the page to see its parts.

## Data quality

Each dataset is checked right after it is made, and again when you select **Data quality > Check again**. The rules cover unique references, links between records, valid indicators, reserved addresses, the order of times, file hashes, custody histories, labels, empty records, duplicates and switched-off accounts. A failed rule names the first record that breaks it.

## Delete datasets

**Data Lab > Reset Demo Environment** lists all datasets. Tick the ones to delete and type RESET.

- Only the ticked datasets are deleted.
- If somebody added their own evidence to a generated case, nothing is deleted and the page says which file it is.
- Hashes that were written to the blockchain stay there. They contain no readable data.

**Demo & Testing Centre > Reset demo data** is different: it deletes everything, including every dataset.

## Safety

- IP addresses come from the ranges that are reserved for documentation (192.0.2.0/24, 198.51.100.0/24 and 203.0.113.0/24).
- Domains end in `.example`, `.test` or `.invalid`. These endings can never be registered.
- File hashes are the real SHA-256 values of harmless text files.
- Names of organizations and places are invented and marked "(Synthetic)".
- Nothing is attacked, encrypted, sent or executed. Ransomware and similar events are written text.
