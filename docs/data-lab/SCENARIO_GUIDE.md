# Scenario guide

A scenario is one complete case. Select **Data Lab > Demo Scenarios > Create this scenario**, and the organizations, reports, indicators, investigation, evidence and response tasks are made within a few seconds. The seed is fixed at 2027, so the story and the files are the same every time. The dates move with the calendar, so the case always looks recent.

| | A: Coordinated phishing campaign | B: Hospital data breach | C: Ransomware incident | D: Suspicious insider activity |
|---|---|---|---|---|
| Organizations | Bank, hospital, university | Hospital, logistics company | Logistics company, bank | University |
| Incidents | 5 | 4 | 3 | 3 |
| Evidence files | 5 | 5 | 5 | 4 |
| What connects them | Domain, sender, address and file | One address | One file and one address | One account and one address |
| Time to show | 6 minutes | 5 minutes | 5 minutes | 4 minutes |

All organizations are invented and carry "(Synthetic)" in their name.

## What to show in each

**A. Coordinated phishing campaign.** Three organizations report the same false benefit message. Show the shared indicators and the relationship graph, then the common investigation. [Judge Mode](JUDGE_DEMO_GUIDE.md) walks through this one.

**B. Hospital data breach.** A supplier account exports appointment records at night, and a sample appears online. Show the sign-in records in the evidence tab: two failed attempts, then a success from an unknown address.

**C. Ransomware incident.** Six computers show a ransom note. Show the response plan, which starts with containment, and the partner company that stopped the same file. No file is encrypted and no program is run.

**D. Suspicious insider activity.** An account copies files outside its project. Show the note in the investigation: unusual activity is not proof of intent, and somebody else may have used the account.

## The page of a scenario

- **The case:** the story, and **Analyse now**, which sends the message to the Intelligence Copilot. The result says `AI_MODEL` or `RULE_BASED_DEMO`, depending on what answered.
- **Incidents, Organizations, Indicators, Investigations:** the records, with links to their normal pages.
- **Evidence:** the files, a tamper test, and the chain of custody with its ledger entries.
- **Data quality:** the rules and their results.

You can create the same scenario more than once. Copies share their indicators, so the platform also links the copies with each other. Delete the old copy before a presentation.

## Things to say correctly

- Shared indicators suggest a connection. They do not prove that the same attacker is responsible.
- The campaign name "Copper Orchid" groups similar reports. It does not name an attacker.
- The records are synthetic, but the hashing, encryption, signatures, comparison and blockchain transactions are real.
