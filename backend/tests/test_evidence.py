"""Evidence encryption, integrity checks, custody and the tamper lab."""

import hashlib
import io
import time

import pytest

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64


def settled(client, evidence_id):
    """Besu confirms in the background, so wait until every event is on the ledger."""
    for _ in range(120):
        detail = client.get(f"/api/evidence/{evidence_id}").json()
        if detail["custody_check"]["status"] != "waiting" and detail["ledger"]["mode"]:
            return detail
        time.sleep(0.5)
    raise AssertionError("The ledger never confirmed the events")


def test_files_are_encrypted_and_come_back_identical(case, upload, police):
    from app.config import VAULT

    secret = b"very recognizable secret content " * 50_000  # more than one encrypted chunk
    item = upload(police, case["id"], secret).json()
    assert item["sha256"] == hashlib.sha256(secret).hexdigest() and item["size"] == len(secret)
    stored = (VAULT / f"{item['id']}.enc").read_bytes()
    assert b"recognizable" not in stored
    response = police.post(f"/api/evidence/{item['id']}/open")
    assert response.content == secret
    assert response.headers["content-disposition"].startswith("attachment") and response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("size", [1, 1024 * 1024 - 1, 1024 * 1024, 1024 * 1024 + 1, 2 * 1024 * 1024])
def test_encryption_at_chunk_borders(app, size):
    from app import crypto

    key, content = f"border-{size}", bytes(i % 251 for i in range(size))
    crypto.store(key, io.BytesIO(content))
    assert b"".join(crypto.read(key)) == content
    crypto.discard(key)


def test_truncated_or_swapped_files_are_noticed(app):
    from app import crypto
    from app.config import VAULT

    crypto.store("first", io.BytesIO(b"a" * (2 * 1024 * 1024)))
    crypto.store("second", io.BytesIO(b"b" * 100))
    path = VAULT / "first.enc"
    path.write_bytes(path.read_bytes()[: -(1024 * 1024 + 16)])  # drop the whole last chunk
    with pytest.raises(crypto.VaultError):
        crypto.hash_stored("first")
    path.write_bytes((VAULT / "second.enc").read_bytes())
    with pytest.raises(crypto.VaultError):
        crypto.hash_stored("first")


@pytest.mark.parametrize("name, content, status", [
    ("photo.png", PNG, 201),
    ("notes.txt", "नमस्ते".encode(), 201),
    ("photo.png", b"not a picture", 422),
    ("report.pdf", b"MZ\x90\0 a program", 422),
    ("setup.exe", b"MZ\x90\0", 422),
    ("page.html", b"<script>alert(1)</script>", 422),
    ("binary.log", b"\0\1\2\3", 422),
    ("empty.txt", b"", 422),
    ("noextension", b"text", 422),
])
def test_file_checks(case, upload, police, name, content, status):
    assert upload(police, case["id"], content, name).status_code == status


@pytest.mark.parametrize("name, expected", [
    ("../../etc/passwd.txt", "passwd.txt"), ("..\\..\\windows\\system.log", "system.log"), ("a<b>:\"|?*.txt", "ab.txt"),
    ("con.txt", "file.txt"), ("x" * 400 + ".log", "x" * 146 + ".log"),
])
def test_file_names_are_made_safe(name, expected):
    from app.services.files import safe_name

    assert safe_name(name) == expected


def test_verification_passes_then_fails_after_tampering(case, upload, police):
    from app.config import VAULT

    item = upload(police, case["id"]).json()
    settled(police, item["id"])
    good = police.post(f"/api/evidence/{item['id']}/verify").json()
    assert good["result"] == "pass" and good["computed_sha256"] == good["recorded_sha256"] == good["ledger_sha256"]

    path = VAULT / f"{item['id']}.enc"
    content = bytearray(path.read_bytes())
    content[-20] ^= 1
    path.write_bytes(content)
    bad = police.post(f"/api/evidence/{item['id']}/verify").json()
    assert bad["result"] == "fail" and "changed on disk" in bad["explanation"]
    assert police.get(f"/api/evidence/{item['id']}").json()["status"] == "mismatch"
    assert police.post(f"/api/evidence/{item['id']}/open").status_code == 409  # a changed file is never handed out


def test_changing_the_recorded_hash_is_noticed_through_the_ledger(case, upload, police, db):
    from app import crypto
    from app.models import Evidence

    item = upload(police, case["id"]).json()
    settled(police, item["id"])
    # Someone replaces the file and its database hash together.
    crypto.discard(item["id"])
    digest, _ = crypto.store(item["id"], io.BytesIO(b"replaced content"))
    import uuid

    db.get(Evidence, uuid.UUID(item["id"])).sha256 = digest
    db.commit()
    result = police.post(f"/api/evidence/{item['id']}/verify").json()
    assert result["result"] == "fail" and "ledger" in result["explanation"]


def test_a_submitted_copy_does_not_change_the_original(case, upload, police):
    item = upload(police, case["id"], b"original\n").json()
    settled(police, item["id"])
    same = police.post(f"/api/evidence/{item['id']}/verify-file", files={"file": ("copy.log", b"original\n")}).json()
    other = police.post(f"/api/evidence/{item['id']}/verify-file", files={"file": ("copy.log", b"0riginal\n")}).json()
    assert (same["result"], other["result"]) == ("pass", "fail")
    detail = police.get(f"/api/evidence/{item['id']}").json()
    assert detail["status"] == "unverified" and sorted(v["result"] for v in detail["verifications"]) == ["fail", "pass"]


def test_transfer_rules(case, upload, police, forensic, legal):
    item = upload(police, case["id"]).json()
    url = f"/api/evidence/{item['id']}/transfer"
    body = {"to_id": forensic.me["id"], "reason": "Examination"}
    assert forensic.post(url, json=body).status_code == 403  # not the custodian
    assert police.post(url, json=body | {"to_id": legal.me["id"]}).status_code == 422
    assert police.post(url, json=body | {"to_id": police.me["id"]}).status_code == 422
    transfer = police.post(url, json=body).json()
    assert police.post(url, json=body).status_code == 409  # one at a time
    decide = f"/api/custody/transfers/{transfer['id']}?decision="
    assert police.post(decide + "accepted").status_code == 403  # the sender cannot accept
    assert police.get(f"/api/evidence/{item['id']}").json()["custodian"]["id"] == police.me["id"]
    assert forensic.post(decide + "accepted").status_code == 200
    assert forensic.post(decide + "rejected").status_code == 409
    detail = settled(police, item["id"])
    assert detail["custodian"]["id"] == forensic.me["id"]
    assert [e["action"] for e in detail["custody"]] == ["submitted", "hash_generated", "integrity_registered", "transfer_requested", "transfer_accepted"]
    assert detail["custody_check"] == {"status": "intact", "recorded": 5, "problem": None}
    assert detail["custody"][1]["previous_hash"] == detail["custody"][0]["event_hash"]


@pytest.mark.parametrize("change, problem", [
    ("edit", "Event 2 was changed"), ("delete_middle", "Event 2 is missing"), ("delete_last", "Events after number 3 were removed"),
    ("rewrite", "does not match the ledger"), ("signature", "signature on event 2"),
])
def test_custody_tampering_is_noticed(case, upload, police, db, change, problem):
    import uuid

    from app.services import custody

    item = upload(police, case["id"]).json()
    police.post(f"/api/evidence/{item['id']}/open")
    settled(police, item["id"])
    events = custody.load(db, uuid.UUID(item["id"]))
    if change == "edit":
        events[1].detail = "something else"
    elif change == "delete_middle":
        db.delete(events[1])
    elif change == "delete_last":
        db.delete(events[3])
    elif change == "signature":
        events[1].signature = events[0].signature
    else:  # recalculate and sign everything, as someone with full database and key access could
        from app.crypto import sign
        from app.models import User

        user, previous = db.get(User, events[0].user_id), custody.FIRST
        events[0].detail = "forged"
        for event in events:
            event.previous_hash = previous
            event.event_hash = previous = custody.compute_hash(event)
            event.signature = sign(user.signing_key, str(user.id), event.event_hash)
    db.commit()
    result = police.get(f"/api/evidence/{item['id']}").json()["custody_check"]
    from app.models import Evidence

    db.get(Evidence, uuid.UUID(item["id"])).origin = "test"  # so the self-check of the Data Lab does not report this forgery
    db.commit()
    assert result["status"] == "tampered" and problem in result["problem"]


def test_ledger_is_labelled_honestly(case, upload, police):
    from app.config import settings

    item = upload(police, case["id"]).json()
    ledger = settled(police, item["id"])["ledger"]
    if settings.ledger_mode == "dev":
        assert ledger["is_blockchain"] is False and "not a blockchain" in ledger["label"]
    else:
        assert ledger["is_blockchain"] is True and "Besu" in ledger["label"] and len(ledger["tx"]) == 66


def test_closing_an_investigation(case, upload, police, forensic):
    item = upload(police, case["id"]).json()
    url = f"/api/investigations/{case['id']}"
    draft = forensic.post(f"{url}/reports", json={"title": "Findings", "methodology": "Read it", "findings": "None", "conclusion": "Nothing found", "evidence_id": item["id"]}).json()
    assert police.patch(url, json={"status": "closed"}).status_code == 422  # needs a conclusion
    assert police.patch(url, json={"status": "closed", "conclusion": "Done"}).status_code == 409  # a draft is open
    assert police.post(f"/api/investigations/reports/{draft['id']}/finalize").status_code == 403
    signed = forensic.post(f"/api/investigations/reports/{draft['id']}/finalize").json()
    assert signed["status"] == "final" and len(signed["signature"]) == 128
    assert forensic.delete(f"/api/investigations/reports/{draft['id']}").status_code == 409  # signed reports stay
    assert police.patch(url, json={"status": "closed", "conclusion": "Done"}).status_code == 200
    assert upload(police, case["id"]).status_code == 409
    assert police.post(f"{url}/notes", json={"text": "late note"}).status_code == 409
    actions = [e["action"] for e in police.get(f"/api/evidence/{item['id']}").json()["custody"]]
    assert actions[-2:] == ["examined", "investigation_closed"]
    report = police.post(f"{url}/report.pdf")
    assert report.content.startswith(b"%PDF") and report.headers["x-report-sha256"] == hashlib.sha256(report.content).hexdigest()


def test_tamper_lab(officer, police):
    from app.config import VAULT

    original = officer.post("/api/lab").json()
    before = (VAULT / f"{original['id']}.enc").read_bytes()
    settled(officer, original["id"])
    results = {}
    for how in ("flip_byte", "append", "edit_text", "none"):
        copy = officer.post(f"/api/lab/{original['id']}/copies?how={how}").json()
        results[how] = officer.post(f"/api/lab/{original['id']}/copies/{copy['id']}/verify").json()["result"]
        assert hashlib.sha256(officer.post(f"/api/lab/{original['id']}/copies/{copy['id']}/download").content).hexdigest() == copy["sha256"]
    assert results == {"flip_byte": "fail", "append": "fail", "edit_text": "fail", "none": "pass"}
    assert (VAULT / f"{original['id']}.enc").read_bytes() == before
    assert officer.post(f"/api/evidence/{original['id']}/verify").json()["result"] == "pass"
    assert police.get(f"/api/evidence/{original['id']}").status_code == 404  # lab files are personal


def test_case_evidence_cannot_enter_the_lab(case, upload, police):
    item = upload(police, case["id"]).json()
    assert police.post(f"/api/lab/{item['id']}/copies?how=flip_byte").status_code == 409


def test_failed_upload_leaves_no_file(case, upload, police, monkeypatch):
    from app.config import VAULT
    from app.services import custody

    before = set(VAULT.iterdir())

    def broken(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(custody, "append", broken)
    with pytest.raises(RuntimeError):
        upload(police, case["id"])
    assert set(VAULT.iterdir()) == before
