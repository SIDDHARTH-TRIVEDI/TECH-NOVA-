# Judge demonstration guide

**TECH INNOVEXA EXPO 2027 — LIVE DEMONSTRATION MODE** is under **Data Lab > Judge Mode**. It leads through the phishing scenario in seven steps and six minutes. Everything on the screen comes from the running platform.

## The day before

1. Start the demo with Docker, so the blockchain is real: `docker compose up -d --wait`.
2. Sign in as `admin@sentinel.demo`. The administrator can show every step and delete the data afterwards.
3. Open **Judge Mode** and look at **What is available today**. The blockchain should say "online".
4. Go through all seven steps once.
5. If a local AI model is set up, analyse the message once. The first answer takes longer, because the model has to load.

## Just before the judges come

1. Delete the old copy of the scenario with **Reset Demo Environment**.
2. Select **Prepare and start**. The clock starts with the first step.
3. Set the browser zoom to 110 to 125 percent on a projector.

## The seven steps

| Time | Step | Do | Say |
|---|---|---|---|
| 0:00 | Three organizations report | Point to the three names | "A bank, a hospital and a university each see only their own problem. The records are synthetic, the system is real." |
| 0:45 | Read the message | **Analyse now** | "It explains every reason. The badge says whether an AI model or the built-in rules answered." |
| 1:45 | Find the connection | Point to a value that several incidents name | "The same domain, sender and file. That connects the reports. It does not prove who did it." |
| 2:30 | Respond together | Tick one task | "The platform recommends. People decide and do the work." |
| 3:15 | Protect the evidence | Open **Show proof** on one event | "Each file is hashed and encrypted. Only the hash goes onto the blockchain." |
| 4:15 | Try to tamper | **Change a copy and compare** | "One byte is different, and the whole hash changes. The original is untouched." |
| 5:15 | Prove that it works | **Run all tests** | "Thirty tests against this system, right now." |

If you have only three minutes, show steps 3, 5 and 6. You can select any step on the left.

## Show the same record in an independent explorer

Optional, about one minute. Start it beforehand: see "Block explorer" in the [README](../../README.md).

1. In the evidence step of Judge Mode, copy the transaction of a file.
2. Open <http://localhost:8083>, paste the number into the search field and press Enter.
3. Select **View details**. `sha256Hash` is the same SHA-256 as in SENTINEL CORE.
4. Select **EvidenceRegistry**, then **Contract**: "Contract Source Code Verified".

It also works on any evidence page: **Show proof** next to a custody event shows its transaction. There, `sha256Hash` is the hash of the event, not of the file.

Say: "Blockscout is a separate program that we did not write. It reads our private Besu network directly." The network is private and has one node, so the record is not on public Ethereum.

## Questions you may hear

**Is this real data?** No. Everything with the label SYNTHETIC was made by the Data Lab. The hashes, signatures, encryption and blockchain transactions are real.

**Does it change the evidence when you tamper?** No. The original is only read. The change is made to a copy in memory, and the page checks the original again.

**Why are some tests skipped?** Because this computer has no blockchain node running. The platform says so instead of showing a pass.

**Did an AI write these results?** Look at the badge. `RULE_BASED_DEMO` means that no AI model was used.

**Can it use real datasets?** Yes. **Dataset Importer** reads CIC-IDS2017, UNSW-NB15 and lists of phishing links. They get the label PUBLIC DATASET and are not shown as attacks on anyone here.

## Afterwards

Select **Reset demo data** in the last step, tick the datasets and type RESET. Your other records stay.

## If something fails

| Problem | What to do |
|---|---|
| "Waiting for ledger" | Wait a few seconds. Records are sent in the background |
| The blockchain is offline | Go on. The page says that records are pending. `docker compose restart besu` starts it again |
| The analysis is slow | The local model is loading. Go to the next step and come back |
| "Another Data Lab job is still running" | Somebody else is generating data. Wait a few seconds |
| No internet | Everything works without it, except live sources |
