# Security and limits

## What the platform proves, and what it does not

- **A SHA-256 hash proves that a file matches a previously recorded hash.** It does not independently prove that the file was genuine when it was originally collected.
- **A blockchain record supports a tamper-evident history.** It does not automatically guarantee legal admissibility or the truthfulness of the original evidence.
- **A shared indicator suggests a connection.** It does not prove that the same attacker is responsible.
- **An early warning describes a pattern in past reports.** It does not predict or confirm an attack.
- **A risk score measures how many warning signs were found.** It is not a probability, and a low score does not prove that something is safe.

The records may help a legal process, but this prototype has not been assessed for any court or law.

## Protection

| Area | Measure |
|---|---|
| Passwords | Argon2id, and limited sign-in attempts |
| Sessions | Signed token in an `HttpOnly`, `SameSite=Strict` cookie. Changing a password ends other sessions. |
| Permissions | Checked by the API on every request, for the role and for the record |
| Isolation | An organization sees its own incidents and those shared with it. Hidden and missing records give the same answer. |
| Evidence | AES-256-GCM with one key per file, wrapped by `MASTER_KEY`. Originals are never modified. |
| Custody | Hash-linked events, Ed25519 signatures, and hashes on the ledger |
| Audit log | Hash-linked. The administrator can check that no earlier entry was changed. |
| Shared intelligence | Phone numbers, email addresses and ID numbers are removed first. Access can be ended and every opening is recorded. |
| Untrusted text | Links are never opened. AI answers are validated and cannot change the evidence behind a score. |
| Vulnerability feed | One fixed HTTPS address. Every entry is checked before it is stored, and a failed download keeps the last good list. |
| Data Lab | Only in demo mode, with its own permissions. One job at a time, limited sizes, and only CSV and JSON are read. A reset deletes only the chosen datasets and stops when somebody added their own evidence. |
| Live sources | Fixed HTTPS addresses. Keys stay in `.env` and never appear in answers or logs. Links are stored as text. |
| Browser | A strict Content Security Policy, with no scripts from other sites |

The digital twin only calculates a timeline. It contains no malware, exploits or network scanning.

## Known limits

- **One blockchain validator.** Whoever controls this server could rewrite the chain. A real deployment needs at least four validators run by independent organizations.
- **Signing keys are held by the server.** A signature shows which account acted, but someone with full control of the server could sign for others. Real use needs keys held by each person, for example on a smart card.
- **`.env` holds the secrets.** Use a secret manager in production. If the project folder syncs to a cloud drive, so does `.env`.
- **Uploaded files are not scanned for malware.** Treat downloaded evidence as dangerous and open it on an isolated computer.
- **Ending access does not recall copies** that recipients already made.
- **HTTPS is not included.** Put a reverse proxy with a certificate in front and set `COOKIE_SECURE=true`. All ports are open to this computer only. The optional `tunnel` service is the exception: it makes the site public while it runs.
- **Demo mode publishes its passwords.** Never use it with real information. Outside demo mode, the demo accounts cannot sign in.
- **The first visitor to an empty platform becomes its administrator.** Do the first setup before other computers can reach the site. It works only once.
- **There is no second sign-in factor and no password reset by email.** An administrator sets a new password.
