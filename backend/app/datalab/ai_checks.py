"""Six questions for the existing copilot, each with a property that the answer must have.

The answer comes from whatever engine is set up. Without an AI model it is labelled RULE_BASED_DEMO.
"""

from sqlalchemy.orm import Session

from ..ai import indicators as ioc
from ..ai import providers
from ..services import correlation

SHARED = "claim-harbour-24.example"
CHECKS = {
    "email": {
        "name": "Suspicious email", "about": "Reads a false payment message.", "type": "email", "expected": "Phishing, with a high or critical risk",
        "text": "From: Payroll <payroll@copper-mail-51.example>\nReply-To: box@marble-inbox.example\nSubject: URGENT: salary on hold\n\nDear employee,\nYour salary is on hold. Verify your password within 24 hours:\nhxxps://staff-lantern-51[.]example/login\n\n(Synthetic message)",
        "check": lambda r: r["category"] == "phishing" and r["risk_level"] in ("high", "critical"),
    },
    "safe_url": {
        "name": "Harmless link", "about": "Looks at an ordinary link without opening it.", "type": "url", "expected": "A low or medium risk, so that harmless links do not cause alarms",
        "text": "https://library.example/opening-hours", "check": lambda r: r["risk_level"] in ("low", "medium"),
    },
    "correlation": {
        "name": "Connected incidents", "about": "Reads two reports and finds what they have in common.", "type": "report", "expected": f"The shared domain {SHARED} is found in both reports",
        "text": f"Report 1: A bank received a phishing email that leads to https://{SHARED}/refund.\nReport 2: A hospital blocked a message with a link to https://{SHARED}/form and the same wording.\nBoth asked for a password. (Synthetic reports)",
        "check": lambda r: any(i["type"] == "domain" and i["value"] == SHARED for i in r["indicators"]),
    },
    "severity": {
        "name": "Severity", "about": "Rates a serious incident.", "type": "incident", "expected": "A high or critical risk",
        "text": "Six servers were encrypted overnight and a note demands payment in cryptocurrency. It threatens to publish patient records. Admissions are recorded on paper. (Synthetic incident)",
        "check": lambda r: r["risk_level"] in ("high", "critical"),
    },
    "explanation": {
        "name": "Explanation", "about": "Every sign must come with its evidence and a reason.", "type": "email", "expected": "At least two signs, each with the text that caused it and a reason",
        "text": "From: Support <help@willow-mail-77.example>\nSubject: Account blocked\n\nYour account will be blocked today. Confirm your password at hxxps://portal-comet-77[.]example/verify\n\n(Synthetic message)",
        "check": lambda r: len(r["findings"]) >= 2 and all(f["evidence"] and f["explanation"] for f in r["findings"]),
    },
    "response": {
        "name": "Response advice", "about": "Recommends defensive steps for a data breach.", "type": "incident", "expected": "At least three steps for people to take",
        "text": "Customer records were exported by an unknown session at night. This is a possible data breach with 1,200 records exposed. The access has been closed. (Synthetic incident)",
        "check": lambda r: len(r["actions"]) >= 3,
    },
}


def run(session: Session, key: str) -> dict:
    item = CHECKS[key]
    seen = correlation.sightings(session, ioc.extract(item["text"]))
    session.commit()  # frees the database while a model works
    result, label, uses_ai = providers.analyze(item["text"], item["type"], seen)
    passed = bool(item["check"](result))
    return describe(key) | {
        "passed": passed, "mode": "AI_MODEL" if uses_ai else "RULE_BASED_DEMO", "engine": label, "uses_ai": uses_ai,
        "classification": result["category"], "risk_level": result["risk_level"], "risk_score": result["risk_score"], "confidence": result["confidence"], "confidence_basis": result["confidence_basis"],
        "observations": [{"label": f["label"], "evidence": ioc.defang(f["evidence"]), "explanation": f["explanation"]} for f in result["findings"]],
        "indicators": [{"type": i["type"], "value": i["defanged"]} for i in result["indicators"]],
        "explanation": result["summary"], "reasoning": result.get("ai_reasoning", []), "recommendations": result["actions"], "notice": result.get("notice"),
    }


def describe(key: str) -> dict:
    item = CHECKS[key]
    return {"key": key, "name": item["name"], "about": item["about"], "input": item["text"], "expected": item["expected"]}
