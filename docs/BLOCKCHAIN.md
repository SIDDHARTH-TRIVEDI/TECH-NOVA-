# Blockchain and MetaMask

SENTINEL CORE runs its own private Hyperledger Besu network. Two kinds of records go there:

| Record | Who signs | When |
|---|---|---|
| **Platform record** | The platform's own account | Automatically, for every evidence hash and every custody event |
| **Wallet record** | A person, in their own MetaMask | When that person selects a button with the fox |

The platform cannot make a wallet record in somebody's name, because it never has their key.

**What it proves:** a wallet signature proves control of a wallet. It does not prove by itself who the person is, so an administrator approves each wallet. A hash proves that a file did not change since it was recorded, not that it was genuine before.

## Start, stop and restart

Run these in the project folder. None of them deletes anything.

```
docker compose up -d --build --wait        # start
docker compose stop                        # stop
docker compose restart                     # restart
docker compose ps                          # what is running
docker compose logs besu besu-2            # messages of two nodes
```

The website is at <http://localhost:8080>. With the block explorer (<http://localhost:8083>):

```
docker compose --profile explorer up -d --wait
npm --prefix contracts ci
node contracts/verify.mjs                  # once per network: compares the source code with the deployed contracts
```

**`docker compose down -v` deletes the blockchain and the database.** Without `-v`, everything stays.

### An installation from before the four validators

Run this once. It keeps every block and record, adds three validators, and deploys the new contracts:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\upgrade-network.ps1
```

On Linux: `sh scripts/upgrade-network.sh`. Make a backup of the Docker volumes first. The test ETH starts about two minutes later.

## Set up MetaMask

You need this once per person. Use the computer that runs Docker.

1. Install [MetaMask](https://metamask.io/download) in your browser. Make a **new wallet for testing**, not one with real money. Never give anybody the secret phrase. SENTINEL CORE never asks for it.
2. Sign in to SENTINEL CORE and open **Blockchain & Wallet**.
3. Select **Connect MetaMask** and confirm in MetaMask.
4. Select **Switch network** and confirm. MetaMask adds the network by itself.
5. Select **Link this wallet** and sign the text. This sends no transaction. MetaMask may ask once more for permission to use your account on the new network.
6. An administrator opens the same page and selects **Approve**. A few seconds later the contract accepts your wallet, and it receives 1 test ETH.

To add the network by hand, use the values on the card **Network**. By default:

| Field in MetaMask | Value |
|---|---|
| Network name | Sentinel Core Besu Testnet |
| RPC URL | `http://localhost:8555` |
| Chain ID | 1337. The page shows what the node really reports |
| Currency symbol | ETH |
| Block explorer URL | `http://localhost:8083` |

The ETH of this network is worth nothing anywhere else. The gas price is zero, so a transaction costs nothing.

**Another computer** can use the website, but its MetaMask cannot reach `localhost` on yours. This also applies to the temporary public link. Everything can be read and verified there. Only signing needs this computer.

## Register and verify evidence

1. As an investigator: **Evidence Vault > Add evidence**. Leave **Also register it with my MetaMask wallet** selected.
2. The server hashes and encrypts the file, stores it, and prepares the transaction. MetaMask opens. Confirm.
3. The page waits for the block. The server then reads the receipt, the event and the contract, and only then says **Confirmed**.
4. **Verify the original** decrypts the stored file, hashes it again and compares it with the blockchain.

| Result | Meaning |
|---|---|
| VERIFIED | The file was hashed again and equals the hash on the blockchain |
| TAMPERED | The hashes differ |
| NOT REGISTERED | The blockchain has no record of it. A record in the database is not enough |
| VERIFICATION ERROR | The blockchain could not be asked, so there is no result |

Custody events, incidents and threat reports work the same way, on their own pages.

## Smart contracts

| Contract | Holds | Who may write |
|---|---|---|
| `SentinelAccess` | Which wallet has which role (OpenZeppelin AccessControl) | The platform's account |
| `EvidenceRegistryV2` | Evidence ID, SHA-256, wallet, time | Police investigators, forensic experts |
| `ChainOfCustody` | Type, evidence ID, event hash, previous record, wallet, time | Administrators, investigators, forensic experts |
| `IncidentRegistry` | One hash per version of an incident. Old versions stay | Administrators, investigators, security officers |
| `ThreatIntelligenceRegistry` | Report hashes, and that a report was shared | Administrators, investigators, security officers, analysts |
| `EvidenceRegistry` | The automatic platform records. Unchanged since the first version | The platform's account |

- No contract can change or delete a record, and none accepts payments.
- Only IDs, hashes, types, wallet addresses and times are public on the chain. Hashes of incidents and reports contain a secret random value, so nobody can guess the text from the hash.
- The API deploys missing contracts when it starts. To see all addresses: `docker compose exec api python -m app.chain.deploy`
- After a change in a `.sol` file: `npm --prefix contracts run compile`, then `npm --prefix contracts test`. A changed contract gets a new address and starts empty. Deployed contracts are never changed.

## Settings in `.env`

| Setting | Default | Purpose |
|---|---|---|
| `CHAIN_NAME`, `CHAIN_CURRENCY` | Sentinel Core Besu Testnet, ETH | Names shown in MetaMask |
| `BESU_PORT`, `BESU_WS_PORT` | 8555, 8556 | JSON-RPC and WebSocket on this computer |
| `WALLET_RPC_URL`, `WALLET_WS_URL` | these ports on `localhost` | The addresses suggested to MetaMask |
| `EXPLORER_URL` | `http://localhost:8083` | Links to the explorer. They appear only while it runs |
| `WALLET_TEST_ETH` | 1 | Test ETH for an approved wallet. 0 turns it off |
| `WALLET_ORIGINS` | browser extensions | Who may ask the node from a browser. Websites are refused |

The chain ID is not a setting. It is read from the node, together with the hash of the first block, because many test networks use the same chain ID.

## Problems

| Message or problem | Solution |
|---|---|
| MetaMask cannot reach the blockchain node | `docker compose ps besu-2` must say healthy. The page recovers by itself |
| Wrong network, or another network with the same chain ID | Select **Switch network** |
| MetaMask shows another account | Choose the linked account in MetaMask |
| A transaction stays pending after you created a new network | In the settings of MetaMask, use **Delete activity and nonce data**. It still counts from the old network |
| You declined, or closed MetaMask | Nothing was sent. Select the button again |
| Lost or new wallet | Remove the old link on the same page and link the new one. Old records stay valid |

## Test plan

All data is synthetic. Files with known hashes are in [wallet-test-data](wallet-test-data/README.md).

| # | Test | Expected result | Automated in |
|---|---|---|---|
| 1 | Connect MetaMask | No question before the click. Then the address appears | `investigator` |
| 2 | Be on another network | "Wrong network" | `investigator` |
| 3 | Switch network | MetaMask adds the Besu network. Both have the same first block | `investigator` |
| 4 | Balance | Equals the balance on the node | `investigator` |
| 5 | Upload evidence | Stored, with you as custodian | `investigator` |
| 6 | SHA-256 | Equals the hash calculated outside the platform | `investigator` |
| 7 | Register with MetaMask | Confirmed. The contract holds this hash and your wallet | `investigator` |
| 8 | Block explorer | Shows the same transaction | `investigator` |
| 9 | Verify the original | VERIFIED | `investigator` |
| 10 | Verify a changed copy | TAMPERED | `investigator` |
| 11 | Wallet without rights | The contract refuses with `NotAuthorized` | `officer`, contract tests |
| 12 | Decline in MetaMask | Nothing is sent, and the page says so | `investigator` |
| 13 | Stop the node | The page says so, and nobody can sign. Afterwards it works again | `outage` |
| 14 | Failed transaction | Database and blockchain agree: nothing is recorded | `outage`, `test_chain.py` |
| 15 | Register twice | Refused, with status 409 | `investigator` |
| 16 | Change an incident | A second version. The first one stays valid | `officer` |
| 17 | Register and share a threat report | VERIFIED. No names on the blockchain | `officer` |

How to run the automated tests is described in [TESTING.md](TESTING.md).
