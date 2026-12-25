"""Validated input types shared by the API."""

from typing import Annotated, Literal

from pydantic import AfterValidator, StringConstraints

from .geo import STATES
from .models import CATEGORIES, SEVERITIES
from .permissions import ROLE_KEYS

# PostgreSQL cannot store a zero byte.
Line = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[^\x00-\x1f]*$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200, pattern=r"^[^\x00-\x1f]*$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100, pattern=r"^[^\x00-\x1f]*$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20_000, pattern=r"^[^\x00]*$")]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=20_000, pattern=r"^[^\x00]*$")]
Email = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=160, pattern=r"^[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+$")
]
NewPassword = Annotated[str, StringConstraints(min_length=12, max_length=128)]
AnyPassword = Annotated[str, StringConstraints(max_length=128)]

Category = Literal[CATEGORIES]
Severity = Literal[SEVERITIES]
RoleKey = Literal[ROLE_KEYS]
Status = Literal["open", "investigating", "contained", "resolved", "closed"]
Visibility = Literal["organization", "investigators", "shared"]
OrgKind = Literal["government", "police", "forensic_lab", "bank", "hospital", "education", "private", "judiciary"]
IndicatorType = Literal["domain", "url", "ip", "hash", "email", "upi"]


def _known_state(value: str) -> str:
    if value not in STATES:
        raise ValueError("Choose a state or union territory from the list")
    return value


State = Annotated[str, AfterValidator(_known_state)]
