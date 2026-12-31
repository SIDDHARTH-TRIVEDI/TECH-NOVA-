"""Records signed with a person's own wallet. The tests with a blockchain need TEST_BESU_URL, see conftest.py."""

import os
import time
from datetime import timedelta

import pytest
from wallet import Wallet, wait

BESU = os.environ.get("TEST_BESU_URL")
on_besu = pytest.mark.skipif(not BESU, reason="needs TEST_BESU_URL")


# --- Without a blockchain ---


def test_signature_belongs_to_one_wallet_and_one_text():
    from app.chain.wallets import signer_of

    wallet = Wallet()
    signature = wallet.sign("hello")
    assert signer_of("hello", signature) == wallet.address
    assert signer_of("hello!", signature) != wallet.address
    assert signer_of("hello", "0x" + "00" * 65) is None
    assert signer_of("hello", "0xzz") is None


def test_roles_decide_who_may_sign():
    from app.permissions import chain_roles

    assert chain_roles("police") == ["evidence", "custody", "incident", "intel"]
    assert chain_roles("forensic") == ["evidence", "custody"]
    assert chain_roles("admin") == ["custody", "incident", "intel"]
    assert chain_roles("legal") == []


def test_the_hash_of_a_snapshot_does_not_depend_on_the_order_and_is_not_guessable():
    from app.chain.records import digest, salted

    assert digest({"a": 1, "b": 2}) == digest({"b": 2, "a": 1})
    assert digest(salted({"a": 1})) != digest(salted({"a": 1}))


@pytest.mark.skipif(bool(BESU), reason="only without a blockchain")
def test_without_a_blockchain_the_site_says_so_and_never_claims_success(police, case, upload):
    overview = police.get("/api/chain").json()
    assert overview["available"] is False and "without a blockchain" in overview["problem"] and overview["network"] is None
    evidence = upload(police, case["id"]).json()
    assert police.get(f"/api/chain/evidence/{evidence['id']}").json()["status"] == "error"
    assert police.post("/api/wallets/challenge", json={"address": Wallet().address}).status_code == 503
    assert police.post(f"/api/evidence/{evidence['id']}/verify").json()["outcome"] is None
    contracts = police.get("/api/chain/contracts").json()
    assert contracts["available"] is False and contracts["contracts"] == []


# --- With a blockchain ---


@pytest.fixture(scope="module")
def ready(police):
    return wait(lambda: police.get("/api/chain").json().get("contracts_ready") and police.get("/api/chain").json(), 90)


@pytest.fixture(scope="module")
def approved(ready, admin):
    """Links a wallet once per account, and waits until the smart contract knows it."""
    wallets = {}

    def give(client) -> Wallet:
        email = client.me["email"]
        if email not in wallets:
            wallet = wallets[email] = Wallet(BESU)
            linked = wallet.link(client)
            assert linked["status"] == "pending" and linked["roles"] == []
            assert admin.post(f"/api/wallets/{linked['id']}/approve").status_code == 200
            wait(lambda: (client.get("/api/chain").json()["wallet"] or {}).get("ready"))
        return wallets[email]

    return give


def sign(client, wallet, url, body=None, **changes):
    """What the website does: prepare, let the wallet send it, report the hash, wait for the server's answer."""
    prepared = client.post(url, json=body) if body is not None else client.post(url)
    assert prepared.status_code == 201, prepared.text
    tx = prepared.json()
    tx_hash = wallet.send(tx["request"], **changes)
    assert client.post(f"/api/chain/transactions/{tx['id']}/submitted", json={"tx_hash": tx_hash}).status_code == 200
    return finished(client, tx["id"])


def finished(client, tx_id):
    def done():
        tx = client.get(f"/api/chain/transactions/{tx_id}").json()
        return tx if tx["status"] in ("confirmed", "failed", "rejected") else None

    return wait(done)


@on_besu
def test_overview_is_read_from_the_node(ready, police):
    node = Wallet(BESU)
    network = ready["network"]
    assert network["chain_id"] == int(node.ask("eth_chainId"), 16)
    assert network["genesis"] == node.ask("eth_getBlockByNumber", "0x0", False)["hash"]
    items = police.get("/api/chain/contracts").json()["contracts"]
    assert len(items) == 6 and all(c["status"] == "deployed" for c in items)
    assert all(node.ask("eth_getCode", c["address"], "latest") != "0x" for c in items)


@on_besu
def test_linking_needs_the_right_signature_once(ready, police2, legal):
    wallet, other = Wallet(BESU), Wallet(BESU)
    challenge = police2.post("/api/wallets/challenge", json={"address": wallet.address}).json()
    assert wallet.address in challenge["message"] and "costs nothing" in challenge["message"]
    wrong = {"challenge_id": challenge["id"], "signature": other.sign(challenge["message"])}
    assert police2.post("/api/wallets", json=wrong).status_code == 403
    right = {"challenge_id": challenge["id"], "signature": wallet.sign(challenge["message"])}
    assert police2.post("/api/wallets", json=right).status_code == 409  # used up by the first attempt
    assert legal.post("/api/wallets/challenge", json={"address": wallet.address}).status_code == 403


@on_besu
def test_an_expired_challenge_is_refused(ready, police2, db):
    import uuid

    from app.models import WalletChallenge

    wallet = Wallet(BESU)
    challenge = police2.post("/api/wallets/challenge", json={"address": wallet.address}).json()
    row = db.get(WalletChallenge, uuid.UUID(challenge["id"]))
    row.expires_at -= timedelta(hours=1)
    db.commit()
    assert police2.post("/api/wallets", json={"challenge_id": challenge["id"], "signature": wallet.sign(challenge["message"])}).status_code == 409


@on_besu
def test_one_wallet_per_account_and_only_an_administrator_approves(approved, police, police2, forensic):
    wallet = approved(police)
    assert forensic.post("/api/wallets/challenge", json={"address": wallet.address}).status_code == 409
    assert police.post("/api/wallets/challenge", json={"address": Wallet().address}).status_code == 409
    pending = Wallet(BESU).link(police2)
    assert police.post(f"/api/wallets/{pending['id']}/approve").status_code == 404
    assert police2.post(f"/api/wallets/{pending['id']}/approve").status_code == 404
    assert police.get("/api/wallets").status_code == 403
    assert police2.post(f"/api/wallets/{pending['id']}/revoke").json()["status"] == "revoked"


@on_besu
def test_evidence_registration_from_upload_to_verified(approved, police, case, upload):
    wallet, evidence = approved(police), upload(police, case["id"], b"a log file\n").json()
    url = f"/api/chain/evidence/{evidence['id']}"
    before = police.get(url).json()
    assert before["status"] == "not_registered" and before["can_register"]

    tx = sign(police, wallet, f"{url}/prepare")
    assert tx["status"] == "confirmed" and tx["block"] and tx["gas_used"] and tx["time"]
    after = police.get(url).json()
    assert after["status"] == "registered" and not after["can_register"]
    assert after["registration"]["sha256"] == evidence["sha256"] and after["registration"]["by"]["address"] == wallet.address
    seen = police.get(f"/api/chain/lookup/{tx['tx_hash']}").json()
    assert seen["status"] == "success" and seen["method"] == "registerEvidence" and seen["from"] == wallet.address
    assert "wallet_registered" in [e["action"] for e in police.get(f"/api/evidence/{evidence['id']}").json()["custody"]]

    check = police.post(f"/api/evidence/{evidence['id']}/verify").json()
    assert check["outcome"] == "verified" and check["registry_sha256"] == evidence["sha256"]
    changed = police.post(f"/api/evidence/{evidence['id']}/verify-file", files={"file": ("a.log", b"a log file!")}).json()
    assert changed["outcome"] == "tampered" and changed["result"] == "fail"
    assert police.post(f"{url}/prepare").status_code == 409  # never twice


@on_besu
def test_a_changed_database_record_is_noticed(approved, police, case, upload, db):
    """The file and the database are both replaced. Only the blockchain still knows the truth."""
    import io
    import uuid

    from app import crypto
    from app.models import Evidence

    wallet, evidence = approved(police), upload(police, case["id"], b"original\n").json()
    assert sign(police, wallet, f"/api/chain/evidence/{evidence['id']}/prepare")["status"] == "confirmed"
    row = db.get(Evidence, uuid.UUID(evidence["id"]))
    wait(lambda: db.refresh(row) or db.commit() or row.ledger_mode)
    crypto.discard(evidence["id"])
    row.sha256, row.size = crypto.store(evidence["id"], io.BytesIO(b"forged\n"))
    db.commit()
    result = police.post(f"/api/evidence/{evidence['id']}/verify").json()
    assert result["computed_sha256"] == result["recorded_sha256"] and result["outcome"] == "tampered"
    assert police.get(f"/api/chain/evidence/{evidence['id']}").json()["status"] == "mismatch"


@on_besu
def test_who_may_register(approved, police, forensic, analyst, legal, case, upload, police2):
    approved(police), approved(forensic)
    evidence = upload(police, case["id"], b"mine\n").json()
    url = f"/api/chain/evidence/{evidence['id']}/prepare"
    assert forensic.post(url).status_code == 403  # sees it, but neither added nor holds it
    assert legal.post(url).status_code == 403
    assert analyst.post(url).status_code == 404
    assert police2.post(url).status_code == 404


@on_besu
def test_a_wallet_without_approval_is_refused_by_the_contract_itself(approved, police, case, upload):
    approved(police)
    evidence = upload(police, case["id"], b"contract\n").json()
    request = police.post(f"/api/chain/evidence/{evidence['id']}/prepare").json()["request"]
    stranger = Wallet(BESU)
    tx_hash = stranger.send(request)
    receipt = wait(lambda: stranger.ask("eth_getTransactionReceipt", tx_hash))
    assert receipt["status"] == "0x0" and receipt["logs"] == []
    assert police.get(f"/api/chain/evidence/{evidence['id']}").json()["status"] == "not_registered"


@on_besu
def test_the_browser_cannot_confirm_anything(approved, police, case, upload):
    """A foreign, a changed or an invented transaction never counts, and the item can be registered afterwards."""
    wallet = approved(police)
    first, second = (upload(police, case["id"], text).json() for text in (b"one\n", b"two\n"))
    done = sign(police, wallet, f"/api/chain/evidence/{first['id']}/prepare")
    url = f"/api/chain/evidence/{second['id']}/prepare"
    tx = police.post(url).json()
    reused = police.post(f"/api/chain/transactions/{tx['id']}/submitted", json={"tx_hash": done["tx_hash"]})
    assert reused.status_code == 409
    # The wallet sent something else.
    other = wallet.send(tx["request"], data="0x", to=Wallet().address, gas="0x5208")
    police.post(f"/api/chain/transactions/{tx['id']}/submitted", json={"tx_hash": other})
    failed = finished(police, tx["id"])
    assert failed["status"] == "failed" and "something else" in failed["error"]
    assert police.get(f"/api/chain/evidence/{second['id']}").json()["status"] == "not_registered"
    assert sign(police, wallet, url)["status"] == "confirmed"


@on_besu
def test_a_declined_request_leaves_no_trace_of_success(approved, police, admin, case, upload):
    wallet, evidence = approved(police), upload(police, case["id"], b"declined\n").json()
    url = f"/api/chain/evidence/{evidence['id']}"
    tx = police.post(f"{url}/prepare").json()
    answer = police.post(f"/api/chain/transactions/{tx['id']}/not-sent", json={"reason": "Declined in MetaMask"}).json()
    assert answer["status"] == "rejected" and answer["error"] == "Declined in MetaMask" and answer["tx_hash"] is None
    state = police.get(url).json()
    assert state["status"] == "not_registered" and state["can_register"]
    assert any(a["target"] == evidence["reference"] and a["outcome"] == "failure" for a in admin.get("/api/audit?action=chain.rejected").json()["items"])
    assert sign(police, wallet, f"{url}/prepare")["status"] == "confirmed"


@on_besu
def test_a_reported_rejection_that_was_sent_after_all_still_counts(approved, police, case, upload):
    """The page closed before it could report the hash. The contract knows, so the platform finds out."""
    wallet, evidence = approved(police), upload(police, case["id"], b"closed page\n").json()
    url = f"/api/chain/evidence/{evidence['id']}/prepare"
    tx = police.post(url).json()
    tx_hash = wallet.send(tx["request"])
    wait(lambda: wallet.ask("eth_getTransactionReceipt", tx_hash))
    answer = police.post(f"/api/chain/transactions/{tx['id']}/not-sent", json={"reason": "Closed"}).json()
    assert answer["status"] == "confirmed" and answer["tx_hash"] == tx_hash


@on_besu
def test_a_failed_transaction_is_recorded_as_failed(approved, police, case, upload):
    wallet, evidence = approved(police), upload(police, case["id"], b"no gas\n").json()
    url = f"/api/chain/evidence/{evidence['id']}"
    failed = sign(police, wallet, f"{url}/prepare", gas=hex(26_000))
    assert failed["status"] == "failed" and failed["error"]
    assert police.get(url).json()["status"] == "not_registered"
    assert sign(police, wallet, f"{url}/prepare")["status"] == "confirmed"


@on_besu
def test_custody_events_are_signed_by_the_people_who_did_them(approved, police, forensic, case, upload):
    mine, theirs = approved(police), approved(forensic)
    evidence = upload(police, case["id"], b"custody\n").json()
    url = f"/api/chain/evidence/{evidence['id']}"
    assert police.post(f"/api/evidence/{evidence['id']}/verify").status_code == 200
    early = police.post(f"{url}/custody/prepare", json={})
    assert early.status_code == 409 and "Register the evidence" in early.json()["detail"]
    sign(police, mine, f"{url}/prepare")
    moved = police.post(f"/api/evidence/{evidence['id']}/transfer", json={"to_id": forensic.me["id"], "reason": "Examination"}).json()
    assert forensic.post(f"/api/custody/transfers/{moved['id']}?decision=accepted").status_code == 200

    tx = sign(police, mine, f"{url}/custody/prepare", {})
    assert tx["status"] == "confirmed" and len(tx["records"]) == 3  # verified, registered, transfer requested
    foreign = [key for key, e in forensic.get(url).json()["events"].items() if e["can_sign"]]
    assert len(foreign) == 1
    assert police.post(f"{url}/custody/prepare", json={"event_ids": foreign}).status_code == 409
    assert sign(forensic, theirs, f"{url}/custody/prepare", {"event_ids": foreign})["method"] == "recordCustodyEvent"
    history = police.get(url).json()["custody"]
    assert [h["type"] for h in history] == ["Verified", "Registered", "Transferred", "Transferred"]
    assert [h["by"]["address"] for h in history] == [mine.address] * 3 + [theirs.address]
    assert history[0]["previous"] is None and history[3]["previous"] == history[2]["event_hash"]
    assert police.post(f"{url}/custody/prepare", json={}).status_code == 409


@on_besu
def test_incident_versions(approved, police, officer, new_incident, db):
    import uuid

    from app.models import ChainEntry

    wallet, incident = approved(police), new_incident(police)
    url = f"/api/chain/incidents/{incident['id']}"
    assert police.get(url).json()["status"] == "not_registered"
    assert sign(police, wallet, f"{url}/prepare")["method"] == "registerIncident"
    state = police.get(url).json()
    assert state["status"] == "verified" and state["changed"] == [] and not state["can_register"]
    assert police.post(f"{url}/prepare").status_code == 409

    police.patch(f"/api/incidents/{incident['id']}", json={"status": "contained"})
    state = police.get(url).json()
    assert state["changed"] == ["Status"] and state["can_register"]
    assert sign(police, wallet, f"{url}/prepare")["method"] == "recordIncidentUpdate"
    state = police.get(url).json()
    assert [v["status"] for v in state["versions"]] == ["open", "contained"] and state["changed"] == []

    # Someone edits an earlier version in the database.
    entry = next(e for e in db.query(ChainEntry).filter_by(subject_id=uuid.UUID(incident["id"])) if e.version == 1)
    entry.snapshot = entry.snapshot | {"title": "Nothing happened"}
    db.commit()
    state = police.get(url).json()
    assert state["status"] == "tampered" and state["broken"] == [1]


@on_besu
def test_threat_reports(approved, officer, analyst, police, db):
    import uuid

    from app.models import SharedIntel

    wallet = approved(officer)
    orgs = [o["id"] for o in officer.get("/api/organizations").json() if o["name"] != officer.me["org"]][:2]
    body = {"title": "Fake payment page", "text": "Pages that copy a payment form", "category": "phishing", "severity": "high",
            "scope": "selected", "org_ids": orgs, "indicators": ["pay-now.example"]}
    report = officer.post("/api/intel", json=body).json()
    url = f"/api/chain/intel/{report['id']}"
    shared = officer.get(url).json()["events"][0]
    assert not shared["can_record"]
    event = {"subject_id": shared["subject_id"], "version": shared["version"]}
    assert officer.post(f"{url}/sharing/prepare", json=event).status_code == 409  # not registered yet

    assert sign(officer, wallet, f"{url}/prepare")["status"] == "confirmed"
    state = officer.get(url).json()
    assert state["status"] == "verified" and state["registration"]["by"]["address"] == wallet.address and state["events"][0]["can_record"]
    assert sign(officer, wallet, f"{url}/sharing/prepare", event)["status"] == "confirmed"
    officer.post(f"/api/intel/{report['id']}/revoke")
    ended = officer.get(url).json()["events"][-1]
    assert sign(officer, wallet, f"{url}/sharing/prepare", {"subject_id": ended["subject_id"], "version": ended["version"]})["status"] == "confirmed"
    assert [s["type"] for s in officer.get(url).json()["sharing"]] == ["Shared", "Access ended"]

    row = db.get(SharedIntel, uuid.UUID(report["id"]))
    row.summary = "Nothing to see"
    db.commit()
    assert officer.get(url).json()["status"] == "tampered"


@on_besu
def test_a_withheld_source_stays_hidden(approved, officer, analyst):
    wallet = approved(officer)
    body = {"title": "Quiet report", "text": "Source should not be known", "category": "malware", "severity": "low", "tlp": "green", "scope": "all", "hide_source": True}
    report = officer.post("/api/intel", json=body).json()
    sign(officer, wallet, f"/api/chain/intel/{report['id']}/prepare")
    seen = analyst.get(f"/api/chain/intel/{report['id']}")
    assert seen.json()["status"] == "verified" and seen.json()["transaction"] is None and wallet.address not in seen.text and officer.me["name"] not in seen.text


@on_besu
def test_nothing_readable_is_on_the_blockchain(approved, police, new_incident):
    wallet, incident = approved(police), new_incident(police, title="SECRET-WORD in the title")
    tx = sign(police, wallet, f"/api/chain/incidents/{incident['id']}/prepare")
    assert b"SECRET-WORD".hex() not in police.get(f"/api/chain/lookup/{tx['tx_hash']}").json()["input"]


@on_besu
def test_transactions_belong_to_people(approved, police, forensic, admin, case, upload):
    wallet, evidence = approved(police), upload(police, case["id"], b"private\n").json()
    tx = sign(police, wallet, f"/api/chain/evidence/{evidence['id']}/prepare")
    assert forensic.get(f"/api/chain/transactions/{tx['id']}").status_code == 404
    assert forensic.post(f"/api/chain/transactions/{tx['id']}/submitted", json={"tx_hash": "0x" + "1" * 64}).status_code == 404
    assert admin.get(f"/api/chain/transactions/{tx['id']}").status_code == 200
    assert police.get(f"/api/chain/transactions?q={tx['tx_hash']}").json()["total"] == 1
    assert forensic.get(f"/api/chain/transactions?q={tx['tx_hash']}").json()["total"] == 0
    assert police.get(f"/api/chain/lookup/0x{'ab' * 32}").status_code == 404


@on_besu
def test_a_changed_role_reaches_the_smart_contract(approved, admin, police, case, upload):
    from fastapi.testclient import TestClient

    org = next(o for o in admin.get("/api/organizations").json() if o["kind"] == "police" and not o["generated"])
    person = {"email": "wallet.test@sentinel.example", "full_name": "Wallet Tester", "role": "police", "org_id": org["id"], "password": "first-password-1"}
    created = admin.post("/api/users", json=person)
    assert created.status_code == 201, created.text
    client = TestClient(police.app)
    client.me = client.post("/api/auth/login", json={"email": person["email"], "password": person["password"]}).json()
    changed = client.post("/api/auth/password", json={"current_password": person["password"], "new_password": "second-password-2"})
    assert changed.status_code == 200, changed.text
    wallet = approved(client)
    assert admin.patch(f"/api/users/{created.json()['id']}", json={"active": False}).status_code == 200
    gone = wait(lambda: next(w for w in admin.get("/api/wallets").json() if w["address"] == wallet.address and w["roles"] == [] and w["ready"]) if any(
        w["address"] == wallet.address and w["roles"] == [] for w in admin.get("/api/wallets").json()) else None)
    assert gone["status"] == "approved"  # still theirs, but without any rights


@on_besu
def test_when_the_node_is_away_nothing_is_verified(approved, police, case, upload, monkeypatch):
    from app.config import settings

    wallet, evidence, other = approved(police), *(upload(police, case["id"], text).json() for text in (b"offline\n", b"not registered\n"))
    sign(police, wallet, f"/api/chain/evidence/{evidence['id']}/prepare")
    with monkeypatch.context() as patch:
        patch.setattr(settings, "besu_url", "http://127.0.0.1:9")
        overview = police.get("/api/chain").json()
        assert overview["available"] is False and overview["network"] is None
        assert police.get(f"/api/chain/evidence/{evidence['id']}").json()["status"] == "error"
        result = police.post(f"/api/evidence/{evidence['id']}/verify").json()
        assert result["outcome"] == "error" and result["result"] == "unconfirmed"
        assert police.post(f"/api/chain/evidence/{other['id']}/prepare").status_code == 503
    # It recovers by itself. A request that was still on its way to the dead address may start the pause again.
    for _ in range(40):
        outcome = police.post(f"/api/evidence/{evidence['id']}/verify").json()["outcome"]
        if outcome != "error":
            break
        time.sleep(0.5)
    assert outcome == "verified"


@on_besu
def test_test_eth_is_sent_as_soon_as_the_platform_has_some(approved, police, monkeypatch):
    from app.chain.worker import worker
    from app.ledger import get_ledger

    wallet, node, sent = approved(police), get_ledger(), []
    time.sleep(1)
    assert int(node.ask("eth_getBalance", wallet.address, "latest"), 16) == 0  # the account of the tests has no ETH
    ask, transact = node.ask, node.transact

    def rich(method, *params):
        return hex(5 * 10**18) if method == "eth_getBalance" and params[0].lower() == node.sender.lower() else ask(method, *params)

    def record(data, to, value=0):
        if not value:
            return transact(data, to, value)
        sent.append((to, value))
        return {"transactionHash": "0x" + "ab" * 32}

    monkeypatch.setattr(node, "ask", rich)
    monkeypatch.setattr(node, "transact", record)
    worker.notify()
    wait(lambda: (wallet.address, 10**18) in sent)
    worker.notify()
    time.sleep(2)
    assert sent.count((wallet.address, 10**18)) == 1  # once, not in every round. Other tests have wallets too


@on_besu
def test_a_record_in_a_block_is_never_called_tampered_before_it_was_checked(approved, police, officer, new_incident):
    """The blockchain has it a moment earlier than the server's own copy. That is not a changed record."""
    incident = new_incident(police)
    report = officer.post("/api/intel", json={"title": "Fake shop", "text": "A page that copies a shop", "category": "phishing", "severity": "low", "scope": "all", "tlp": "green"})
    assert report.status_code == 201, report.text
    report = report.json()
    for client, url in ((police, f"/api/chain/incidents/{incident['id']}"), (officer, f"/api/chain/intel/{report['id']}")):
        wallet = approved(client)
        tx = client.post(f"{url}/prepare").json()
        tx_hash = wallet.send(tx["request"])
        wait(lambda: wallet.ask("eth_getTransactionReceipt", tx_hash))  # noqa: B023
        seen = [client.get(url).json()["status"]]
        client.post(f"/api/chain/transactions/{tx['id']}/submitted", json={"tx_hash": tx_hash})
        for _ in range(60):
            seen.append(client.get(url).json()["status"])
            if seen[-1] == "verified":
                break
            time.sleep(0.1)
        assert seen[0] == "not_registered" and seen[-1] == "verified" and set(seen) <= {"not_registered", "verified"}
