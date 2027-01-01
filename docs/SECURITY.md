# Security and limits

## What the platform proves, and what it does not

- **A SHA-256 hash proves that a file matches a previously recorded hash.** It does not independently prove that the file was genuine when it was originally collected.
- **A blockchain record supports a tamper-evident history.** It does not automatically guarantee legal admissibility or the truthfulness of the original evidence.
- **A wallet signature proves control of a wallet.** It does not prove by itself who the person is. An administrator links the two.
- **A shared indicator suggests a connection.** It does not prove that the same attacker is responsible.
- **An early warning describes a pattern in past reports.** It does not predict or confirm an attack.
- **A risk score measures how many warning signs were found.** It is not a probability, and a low score does not prove that something is safe.

The records may help a legal process, but this prototype has not been assessed for any court or law.

## Protection

| Area | Measure |
|---|---|
| Passwords | Argon2id, and limited sign-in attempts |
| Sessions | Signed token in an `HttpOnly`, `SameSite=Strict` cookie. Changing a password ends other sessions. |
| Sign in with Google | Off until it is set up. The server checks Google's signature, and state, nonce and PKCE tie each sign-in to one browser. It asks only for the email address and never creates an account. After the first time, Google's permanent account number counts, not the address. |
| Permissions | Checked by the API on every request, for the role and for the record |
| Isolation | An organization sees its own incidents and those shared with it. Hidden and missing records give the same answer. |
| Evidence | AES-256-GCM with one key per file, wrapped by `MASTER_KEY`. Originals are never modified. |
| Custody | Hash-linked events, Ed25519 signatures, and hashes on the ledger |
| Wallets | Linked by a signed text that works once and for five minutes, then approved by an administrator. The contracts check the role again. A changed role or closed account loses its rights at once. No private key or secret phrase ever reaches the platform. |
| Wallet transactions | Prepared by the API and confirmed only after it checked the receipt, the event and the contract. The website cannot confirm anything. |
| Blockchain node | Only on this computer, without accounts or administrator functions. Browser extensions may use it, websites may not. |
| Audit log | Every entry names the person, action, record, previous and new values, address, request ID and blockchain transaction. Passwords, keys and long texts are never copied into it. Triggers in the database refuse changes and deletions. Entries are hash-linked, so the administrator can check that no earlier entry was changed. |
| Application logs | JSON lines with a level and a request ID. No request bodies, query strings, passwords, tokens, keys or values from the database. |
| Cloudflare D1 (optional) | The API token is only in `cloudflare-d1.env` on the server. It never appears in the website, in answers, logs or error messages. |
| Shared intelligence | Phone numbers, email addresses and ID numbers are removed first. Access can be ended and every opening is recorded. |
| Untrusted text | Links are never opened. AI answers are validated and cannot change the evidence behind a score. |
| Vulnerability feed | One fixed HTTPS address. Every entry is checked before it is stored, and a failed download keeps the last good list. |
| Data Lab | Only in demo mode, with its own permissions. One job at a time, limited sizes, and only CSV and JSON are read. A reset deletes only the chosen datasets and stops when somebody added their own evidence. |
| Live sources | Fixed HTTPS addresses. Keys stay in `.env` and never appear in answers or logs. Links are stored as text. |
| Browser | A strict Content Security Policy, with no scripts from other sites |

The digital twin only calculates a timeline. It contains no malware, exploits or network scanning.

## Known limits

- **All four validators run on one computer.** The network keeps working when one of them stops, but whoever controls this computer controls all four and could rewrite the chain. In a real deployment, independent organizations each run one.
- **The keys behind the automatic custody signatures are held by the server.** Someone with full control of it could sign for others. A MetaMask signature does not have this weakness, but it is optional.
- **The platform's own account decides which wallets may write.** Its key is `BESU_SIGNER_KEY` in `.env`.
- **Wallet addresses are public on the chain.** Somebody who knows whose address it is can see when that person signed something.
- **The contracts were tested, but not audited** by an independent security company.
- **The audit log is not immutable.** Somebody with full control of the database can remove the triggers. The hash chain then shows the change, unless that person also calculates every later hash again.
- **`.env` and `cloudflare-d1.env` hold the secrets.** Use a secret manager in production. If the project folder syncs to a cloud drive, so do these files.
- **Uploaded files are not scanned for malware.** Treat downloaded evidence as dangerous and open it on an isolated computer.
- **Ending access does not recall copies** that recipients already made.
- **HTTPS is not included.** Put a reverse proxy with a certificate in front and set `COOKIE_SECURE=true`. All ports are open to this computer only. The optional `tunnel` service is the exception: it makes the site public while it runs.
- **Demo mode publishes its passwords.** Never use it with real information. Outside demo mode, the demo accounts cannot sign in.
- **The first visitor to an empty platform becomes its administrator.** Do the first setup before other computers can reach the site. It works only once.
- **Passwords have no second factor and no reset by email.** An administrator sets a new password. With Google, the protection of that Google account applies.
