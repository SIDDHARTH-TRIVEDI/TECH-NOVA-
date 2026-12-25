"""The attack digital twin: a phishing campaign played out on a pretend network.

Nothing is sent, run or connected to. A timeline is computed from the defences the user switches on, so
the same choices always give the same result. Three steps use the platform's real code on the pretend
data: the email is scored by the analysis engine, and the evidence log gets a real SHA-256 hash.
"""

import hashlib

from ..ai import engine

NODES = [
    {"id": "attacker", "label": "Simulated attacker", "kind": "attacker", "x": 0, "y": 180},
    {"id": "gateway", "label": "Mail gateway", "kind": "gateway", "x": 210, "y": 180},
    {"id": "pc1", "label": "Accounts PC (test user)", "kind": "workstation", "x": 430, "y": 60},
    {"id": "pc2", "label": "Loans PC", "kind": "workstation", "x": 430, "y": 180},
    {"id": "pc3", "label": "Reception PC", "kind": "workstation", "x": 430, "y": 300},
    {"id": "identity", "label": "Identity server", "kind": "server", "x": 660, "y": 60},
    {"id": "files", "label": "File server", "kind": "server", "x": 660, "y": 180},
    {"id": "finance", "label": "Payments system", "kind": "server", "x": 660, "y": 300},
    {"id": "soc", "label": "Security team", "kind": "soc", "x": 880, "y": 180},
]
EDGES = [
    ("attacker", "gateway"), ("gateway", "pc1"), ("gateway", "pc2"), ("gateway", "pc3"), ("pc1", "identity"),
    ("pc1", "files"), ("pc2", "files"), ("pc3", "files"), ("identity", "finance"), ("files", "finance"),
    ("identity", "soc"), ("files", "soc"), ("finance", "soc"),
]
CONTROLS = {
    "email_filter": ("Advanced email filtering", "Quarantines messages with a high risk score."),
    "mfa": ("Multi-factor authentication", "A stolen password alone is not enough to sign in."),
    "segmentation": ("Network segmentation", "A compromised PC cannot reach the servers directly."),
    "awareness": ("Trained staff", "Someone reports the message within minutes."),
}
EMAIL = """From: IT Support <support@demo-bank-secure-login.example>
Reply-To: helpdesk@collect-details.example
Subject: Final notice: mailbox will be suspended

Dear Colleague,
Your mailbox will be suspended within 24 hours. Verify your account password immediately:
hxxps://demo-bank-secure-login[.]example/verify/login

[SIMULATED MESSAGE - created by the SENTINEL CORE digital twin]"""


def build(controls: dict) -> list[dict]:
    """The whole timeline. Each step lists the nodes that change state."""
    on = {key: bool(controls.get(key)) for key in CONTROLS}
    analysis = engine.analyze(EMAIL, "email")
    steps, minute = [], 0

    def step(stage: str, title: str, text: str, minutes: int, states: dict, edge=None, facts=()):
        nonlocal minute
        minute += minutes
        steps.append({"stage": stage, "title": title, "text": text, "minute": minute, "states": states,
                      "edge": list(edge) if edge else None, "facts": list(facts)})

    score = f"{analysis['risk_score']}/100 ({analysis['risk_level']})"
    step("attack", "Phishing email arrives", "A simulated message imitating IT support reaches the mail gateway.", 0,
         {"attacker": "hostile", "gateway": "at_risk"}, ("attacker", "gateway"),
         [f"Risk score from the real analysis engine: {score}", f"Signals found: {len(analysis['findings'])}"])
    stopped = on["email_filter"] and analysis["risk_score"] >= 55
    compromised: list[str] = []
    if stopped:
        step("detection", "Message quarantined", "Email filtering holds the message, so nobody receives it.", 1,
             {"gateway": "protected"}, facts=["Accounts compromised: 0"])
    else:
        step("attack", "Message delivered to three people", "Without a block at the gateway, the message reaches three inboxes.", 2,
             {"gateway": "bypassed", "pc1": "at_risk", "pc2": "at_risk", "pc3": "at_risk"}, ("gateway", "pc1"))
        step("compromise", "Test user enters a password", "The pretend user types a pretend password on the fake page.", 11,
             {"pc1": "compromised"}, ("pc1", "attacker"), ["Test account: test.user@demo-bank.example"])
        compromised.append("pc1")
        if on["mfa"]:
            step("compromise", "Sign-in blocked", "The attacker has the password but not the second factor.", 5,
                 {"identity": "protected"}, ("pc1", "identity"), ["Multi-factor prompt denied"])
        else:
            step("compromise", "Attacker signs in", "The stolen password works on the identity server.", 5,
                 {"identity": "compromised"}, ("pc1", "identity"), ["No second factor was required"])
            compromised.append("identity")
            if on["segmentation"]:
                step("spread", "Spread is contained", "Segmentation stops the account from reaching file and payment servers.", 14,
                     {"files": "protected", "finance": "protected"}, ("pc1", "files"))
            else:
                step("spread", "File server reached", "The account opens shared folders.", 14, {"files": "compromised"}, ("pc1", "files"))
                compromised.append("files")
                if not on["awareness"]:
                    step("spread", "Payments system at risk", "With no report yet, the attacker reaches the payments system.", 38,
                         {"finance": "compromised"}, ("files", "finance"))
                    compromised.append("finance")
    if not stopped:
        if on["awareness"]:
            step("detection", "Staff report the message", "The Loans team recognizes the scam and reports it.", 4, {"soc": "active", "pc2": "protected"}, ("pc2", "soc"))
        else:
            step("detection", "Monitoring raises an alert", "An unusual sign-in is noticed much later.", 95, {"soc": "active"}, ("identity", "soc"))
    detected = minute
    domains = [i["defanged"] for i in analysis["indicators"] if i["type"] == "domain"]
    step("reporting", "Threat reported", "The security team records an incident and its indicators.", 6, {"soc": "active"},
         facts=[f"Indicator: {d}" for d in domains])
    response = {"attacker": "blocked"} | {node: "isolated" for node in compromised}
    step("response", "Containment", "Domains are blocked, sessions ended and affected machines isolated." if compromised else "The sender and domains are blocked everywhere.",
         9, response, ("soc", "gateway"), [f"Systems isolated: {len(compromised)}"])
    log = "\n".join(f"T+{s['minute']:>4} min | {s['stage']:<10} | {s['title']}" for s in steps)
    digest = hashlib.sha256((EMAIL + "\n" + log).encode()).hexdigest()
    step("evidence", "Evidence collected", "The email and event log are saved, and a real SHA-256 hash is calculated.", 12, {},
         facts=[f"SHA-256: {digest}"])
    healthy = {node["id"]: "recovered" for node in NODES if node["kind"] in ("workstation", "server", "gateway")}
    step("investigation", "Investigation and recovery", "Passwords are reset, machines are restored and lessons are recorded.", 60,
         healthy, facts=[f"Systems compromised: {len(compromised)}", f"Time to detection: {detected} simulated minutes"])
    return steps


def outcome(controls: dict) -> dict:
    steps = build(controls)
    compromised = {node for s in steps for node, state in s["states"].items() if state == "compromised"}
    detection = next(s["minute"] for s in steps if s["stage"] == "detection")
    return {"compromised": len(compromised), "detected_minute": detection, "contained_minute": next(s["minute"] for s in steps if s["stage"] == "response")}


def state_at(steps: list[dict], position: int) -> dict:
    states = {node["id"]: "normal" for node in NODES}
    for step in steps[:position]:
        states |= step["states"]
    return states
