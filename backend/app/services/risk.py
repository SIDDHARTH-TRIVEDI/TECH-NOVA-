"""One number for how urgent an incident is, with every part of the calculation. It orders work. It is not a probability.

  severity          low 15, medium 35, high 60, critical 80
  indicators        +2 for each, at most +10
  linked incidents  +3 for each possibly related incident, at most +9
  progress          contained -10, resolved or closed -30
The result stays between 0 and 100.
"""

SEVERITY = {"low": 15, "medium": 35, "high": 60, "critical": 80}
PROGRESS = {"contained": -10, "resolved": -30, "closed": -30}


def score(severity: str, status: str, indicators: int, related: int) -> dict:
    parts = [{"label": f"Severity {severity}", "points": SEVERITY[severity]}]
    for label, points in ((f"{indicators} indicators", min(2 * indicators, 10)), (f"{related} possibly related incidents", min(3 * related, 9)), (f"Status {status}", PROGRESS.get(status, 0))):
        if points:
            parts.append({"label": label, "points": points})
    return {"score": max(0, min(100, sum(p["points"] for p in parts))), "parts": parts}
