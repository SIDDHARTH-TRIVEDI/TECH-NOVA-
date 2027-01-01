"""Database entities. Portable between PostgreSQL (full stack) and SQLite (zero-setup demo)."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Timestamp(TypeDecorator):
    """Always UTC. SQLite drops the timezone, so it is put back when reading."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC) if value else value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: Timestamp, dict: JSON, list: JSON, str: Text}


Id = Mapped[uuid.UUID]


def pk():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def fk(target: str, *, cascade=False, **options):
    return mapped_column(ForeignKey(target, ondelete="CASCADE" if cascade else None), index=True, **options)


def one_of(column: str, *values: str) -> CheckConstraint:
    allowed = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} in ({allowed})", name=f"{column}_allowed")


# demo: seeded   live: entered by a user   simulation: from the digital twin   test: from the testing centre
# From the Data Lab:   synthetic: generated   public: a public research dataset   feed: downloaded from a live source
ORIGINS = ("demo", "live", "simulation", "test", "synthetic", "public", "feed")
# Research and feed records describe no place in India and no current attack here, so maps and warnings leave them out.
EXTERNAL_ORIGINS = ("public", "feed")
CATEGORIES = (
    "phishing", "ransomware", "malware", "data_breach", "financial_fraud", "ddos", "account_compromise",
    "suspicious_login", "unauthorized_access", "insider_threat", "suspicious_network", "other",
)
SEVERITIES = ("low", "medium", "high", "critical")


class Role(Base):
    __tablename__ = "roles"
    key: Mapped[str] = mapped_column(String(20), primary_key=True)
    label: Mapped[str]
    description: Mapped[str]
    permissions: Mapped[list]


class Dataset(Base):
    """One batch of Data Lab records. Everything it created points back to it, so it can be removed on its own."""

    __tablename__ = "datasets"
    __table_args__ = (
        one_of("kind", "generated", "scenario", "evidence", "import", "feed"),
        one_of("label", "SYNTHETIC", "PUBLIC_DATASET", "LIVE_FEED"),
        one_of("status", "building", "ready"),
    )
    id: Id = pk()
    number: Mapped[int] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))
    label: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="building")
    scenario: Mapped[str | None] = mapped_column(String(30))
    seed: Mapped[int | None]
    options: Mapped[dict] = mapped_column(default=dict)  # what was asked for, enough to generate it again
    source: Mapped[dict | None]  # name, url, licence, retrieved_at
    report: Mapped[dict | None]  # the import report
    quality: Mapped[dict | None]  # the latest data quality check
    # Copied, not linked: users belong to organizations and organizations can belong to a dataset.
    created_by_id: Mapped[uuid.UUID]
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(default=now)

    @property
    def reference(self) -> str:
        return f"DS-{self.number:04d}"


class Organization(Base):
    __tablename__ = "organizations"
    id: Id = pk()
    name: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[str] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(60))
    city: Mapped[str] = mapped_column(String(60), default="")
    contact_email: Mapped[str] = mapped_column(String(160), default="")
    active: Mapped[bool] = mapped_column(default=True)
    is_demo: Mapped[bool] = mapped_column(default=False)
    profile: Mapped[dict | None]  # only for generated organizations: department, contact role, risk profile
    dataset_id: Mapped[uuid.UUID | None] = fk("datasets.id")
    created_at: Mapped[datetime] = mapped_column(default=now)


class User(Base):
    __tablename__ = "users"
    id: Id = pk()
    email: Mapped[str] = mapped_column(String(160), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(100), default="")
    role: Mapped[str] = mapped_column(ForeignKey("roles.key"), index=True)
    org_id: Id = fk("organizations.id")
    org: Mapped[Organization] = relationship(lazy="joined")
    password_hash: Mapped[str] = mapped_column(String(255))
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)  # set at the first sign-in with Google
    active: Mapped[bool] = mapped_column(default=True)
    is_demo: Mapped[bool] = mapped_column(default=False)
    must_change_password: Mapped[bool] = mapped_column(default=False)
    onboarded: Mapped[bool] = mapped_column(default=False)
    session_version: Mapped[int] = mapped_column(default=1)  # increased to end every session
    public_key: Mapped[str] = mapped_column(String(64))
    signing_key: Mapped[bytes] = mapped_column(LargeBinary)  # Ed25519, wrapped with the master key
    created_at: Mapped[datetime] = mapped_column(default=now)


class Campaign(Base):
    __tablename__ = "campaigns"
    id: Id = pk()
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=now)


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        one_of("category", *CATEGORIES),
        one_of("severity", *SEVERITIES),
        one_of("status", "open", "investigating", "contained", "resolved", "closed"),
        one_of("visibility", "organization", "investigators", "shared"),
        one_of("origin", *ORIGINS),
        Index("ix_incidents_filter", "state", "category", "severity"),
    )
    id: Id = pk()
    number: Mapped[int] = mapped_column(unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str]
    category: Mapped[str] = mapped_column(String(30))
    severity: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="open")
    visibility: Mapped[str] = mapped_column(String(20), default="investigators")
    state: Mapped[str] = mapped_column(String(60))
    city: Mapped[str] = mapped_column(String(60), default="")
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    org_id: Id = fk("organizations.id")
    org: Mapped[Organization] = relationship(lazy="joined")
    reporter_id: Id = fk("users.id")
    reporter: Mapped[User] = relationship(foreign_keys=reporter_id, lazy="joined")
    assignee_id: Mapped[uuid.UUID | None] = fk("users.id")
    assignee: Mapped[User | None] = relationship(foreign_keys=assignee_id, lazy="joined")
    campaign_id: Mapped[uuid.UUID | None] = fk("campaigns.id")
    campaign: Mapped[Campaign | None] = relationship(lazy="joined")
    dataset_id: Mapped[uuid.UUID | None] = fk("datasets.id")
    origin: Mapped[str] = mapped_column(String(20), default="live", index=True)
    occurred_at: Mapped[datetime] = mapped_column(index=True)
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)
    resolved_at: Mapped[datetime | None]
    events: Mapped[list["IncidentEvent"]] = relationship(order_by="IncidentEvent.id", cascade="all, delete-orphan")
    indicators: Mapped[list["Indicator"]] = relationship(secondary="incident_indicators", order_by="Indicator.type")

    @property
    def reference(self) -> str:
        return f"INC-{self.number:04d}"


class IncidentEvent(Base):
    __tablename__ = "incident_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Id = fk("incidents.id", cascade=True)
    user_id: Id = fk("users.id")
    user: Mapped[User] = relationship(lazy="joined")
    kind: Mapped[str] = mapped_column(String(20), default="change")
    text: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Indicator(Base):
    __tablename__ = "indicators"
    __table_args__ = (
        UniqueConstraint("type", "value"),
        one_of("type", "domain", "url", "ip", "hash", "email", "upi"),
    )
    id: Id = pk()
    type: Mapped[str] = mapped_column(String(10))
    value: Mapped[str] = mapped_column(String(500), index=True)
    first_seen: Mapped[datetime] = mapped_column(default=now)
    last_seen: Mapped[datetime] = mapped_column(default=now)


class IncidentIndicator(Base):
    __tablename__ = "incident_indicators"
    incident_id: Id = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), primary_key=True)
    indicator_id: Id = mapped_column(ForeignKey("indicators.id", ondelete="CASCADE"), primary_key=True, index=True)
    added_at: Mapped[datetime] = mapped_column(default=now)


class ThreatRelationship(Base):
    """A possible link between two incidents, with the reasons. It never identifies an attacker."""

    __tablename__ = "threat_relationships"
    __table_args__ = (UniqueConstraint("a_id", "b_id"),)
    id: Id = pk()
    a_id: Id = fk("incidents.id", cascade=True)
    b_id: Id = fk("incidents.id", cascade=True)
    a: Mapped[Incident] = relationship(foreign_keys=a_id)
    b: Mapped[Incident] = relationship(foreign_keys=b_id)
    strength: Mapped[int]
    reasons: Mapped[list]
    created_at: Mapped[datetime] = mapped_column(default=now)


class ThreatAnalysis(Base):
    __tablename__ = "threat_analyses"
    id: Id = pk()
    user_id: Id = fk("users.id")
    user: Mapped[User] = relationship(lazy="joined")
    input_type: Mapped[str] = mapped_column(String(20))
    input_text: Mapped[str]
    engine: Mapped[str] = mapped_column(String(80))
    uses_ai: Mapped[bool]
    result: Mapped[dict]
    incident_id: Mapped[uuid.UUID | None] = fk("incidents.id", cascade=True)
    origin: Mapped[str] = mapped_column(String(20), default="live")
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)


class SharedIntel(Base):
    __tablename__ = "shared_intel"
    __table_args__ = (
        one_of("scope", "all", "selected"),
        one_of("tlp", "clear", "green", "amber", "red"),
    )
    id: Id = pk()
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str]  # already redacted: the removed text is never stored here
    category: Mapped[str] = mapped_column(String(30))
    severity: Mapped[str] = mapped_column(String(20))
    tlp: Mapped[str] = mapped_column(String(10), default="amber")
    scope: Mapped[str] = mapped_column(String(10))
    hide_source: Mapped[bool] = mapped_column(default=False)
    indicators: Mapped[list]
    redactions: Mapped[int] = mapped_column(default=0)
    org_id: Id = fk("organizations.id")
    org: Mapped[Organization] = relationship(lazy="joined")
    user_id: Id = fk("users.id")
    user: Mapped[User] = relationship(lazy="joined")
    incident_id: Mapped[uuid.UUID | None] = fk("incidents.id", cascade=True)
    origin: Mapped[str] = mapped_column(String(20), default="live")
    created_at: Mapped[datetime] = mapped_column(default=now)
    revoked_at: Mapped[datetime | None]
    recipients: Mapped[list["IntelRecipient"]] = relationship(cascade="all, delete-orphan")
    accesses: Mapped[list["IntelAccess"]] = relationship(cascade="all, delete-orphan", order_by="IntelAccess.id.desc()")


class IntelRecipient(Base):
    __tablename__ = "intel_recipients"
    intel_id: Id = mapped_column(ForeignKey("shared_intel.id", ondelete="CASCADE"), primary_key=True)
    org_id: Id = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    org: Mapped[Organization] = relationship(lazy="joined")
    revoked_at: Mapped[datetime | None]


class IntelAccess(Base):
    __tablename__ = "intel_accesses"
    id: Mapped[int] = mapped_column(primary_key=True)
    intel_id: Id = fk("shared_intel.id", cascade=True)
    user_id: Id = fk("users.id")
    user: Mapped[User] = relationship(lazy="joined")
    created_at: Mapped[datetime] = mapped_column(default=now)


class Investigation(Base):
    __tablename__ = "investigations"
    __table_args__ = (one_of("status", "open", "active", "review", "closed"),)
    id: Id = pk()
    number: Mapped[int] = mapped_column(unique=True)
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(String(20), default="open")
    conclusion: Mapped[str] = mapped_column(default="")
    lead_id: Id = fk("users.id")
    lead: Mapped[User] = relationship(lazy="joined")
    dataset_id: Mapped[uuid.UUID | None] = fk("datasets.id")
    origin: Mapped[str] = mapped_column(String(20), default="live")
    created_at: Mapped[datetime] = mapped_column(default=now)
    closed_at: Mapped[datetime | None]
    members: Mapped[list["InvestigationMember"]] = relationship(cascade="all, delete-orphan")
    incidents: Mapped[list[Incident]] = relationship(secondary="investigation_incidents", order_by=Incident.number)
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="investigation", order_by="Evidence.number")
    notes: Mapped[list["InvestigationNote"]] = relationship(cascade="all, delete-orphan", order_by="InvestigationNote.id")
    reports: Mapped[list["ForensicReport"]] = relationship(
        cascade="all, delete-orphan", order_by="ForensicReport.created_at"
    )

    @property
    def reference(self) -> str:
        return f"INV-{self.number:04d}"


class InvestigationMember(Base):
    __tablename__ = "investigation_members"
    investigation_id: Id = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"), primary_key=True)
    user_id: Id = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    user: Mapped[User] = relationship(lazy="joined")
    added_at: Mapped[datetime] = mapped_column(default=now)


class InvestigationIncident(Base):
    __tablename__ = "investigation_incidents"
    investigation_id: Id = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"), primary_key=True)
    incident_id: Id = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), primary_key=True, index=True)


class InvestigationNote(Base):
    """Everything on the investigation's timeline: notes, observations and automatic activity."""

    __tablename__ = "investigation_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Id = fk("investigations.id", cascade=True)
    user_id: Id = fk("users.id")
    user: Mapped[User] = relationship(lazy="joined")
    kind: Mapped[str] = mapped_column(String(20), default="note")  # note, observation, activity
    text: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (one_of("status", "unverified", "verified", "mismatch"),)
    id: Id = pk()
    number: Mapped[int] = mapped_column(unique=True)
    # Empty only for files in the integrity lab, which belong to the person testing them.
    investigation_id: Mapped[uuid.UUID | None] = fk("investigations.id")
    investigation: Mapped[Investigation | None] = relationship(back_populates="evidence")
    filename: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(default="")
    source: Mapped[str] = mapped_column(String(200), default="")
    collected_at: Mapped[datetime]
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    uploader_id: Id = fk("users.id")
    uploader: Mapped[User] = relationship(foreign_keys=uploader_id, lazy="joined")
    custodian_id: Id = fk("users.id")
    custodian: Mapped[User] = relationship(foreign_keys=custodian_id, lazy="joined")
    status: Mapped[str] = mapped_column(String(20), default="unverified")
    last_verified_at: Mapped[datetime | None]
    ledger_mode: Mapped[str | None] = mapped_column(String(10))
    ledger_tx: Mapped[str | None] = mapped_column(String(66))
    ledger_block: Mapped[int | None] = mapped_column(BigInteger)
    dataset_id: Mapped[uuid.UUID | None] = fk("datasets.id")
    origin: Mapped[str] = mapped_column(String(20), default="live")
    created_at: Mapped[datetime] = mapped_column(default=now)

    @property
    def reference(self) -> str:
        return f"EV-{self.created_at.year}-{self.number:04d}"


class EvidenceVerification(Base):
    __tablename__ = "evidence_verifications"
    __table_args__ = (one_of("result", "pass", "fail", "unconfirmed"),)
    id: Id = pk()
    evidence_id: Id = fk("evidence.id", cascade=True)
    user_id: Id = fk("users.id")
    user: Mapped[User] = relationship(lazy="joined")
    method: Mapped[str] = mapped_column(String(20))  # stored: the vault file   submitted: a file someone provided
    submitted_name: Mapped[str] = mapped_column(String(200), default="")
    computed_sha256: Mapped[str | None] = mapped_column(String(64))
    recorded_sha256: Mapped[str] = mapped_column(String(64))
    ledger_sha256: Mapped[str | None] = mapped_column(String(64))
    registry_sha256: Mapped[str | None] = mapped_column(String(64))  # registered with an investigator's wallet
    # verified, tampered, not_registered or error. Empty when no blockchain was asked.
    outcome: Mapped[str | None] = mapped_column(String(20))
    result: Mapped[str] = mapped_column(String(20))
    explanation: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)


class LabCopy(Base):
    """A modified copy made by the tamper simulator. The original evidence is never written to."""

    __tablename__ = "lab_copies"
    id: Id = pk()
    evidence_id: Id = fk("evidence.id", cascade=True)
    modification: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(200))
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=now)


class CustodyEvent(Base):
    __tablename__ = "custody_events"
    __table_args__ = (UniqueConstraint("evidence_id", "number"),)
    id: Id = pk()
    evidence_id: Id = fk("evidence.id", cascade=True)
    number: Mapped[int]
    user_id: Id = fk("users.id")
    # Copied, so the entry still shows who they were at the time.
    user_name: Mapped[str] = mapped_column(String(100))
    user_role: Mapped[str] = mapped_column(String(20))
    org_name: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(30))
    detail: Mapped[str]
    created_at: Mapped[datetime]
    previous_hash: Mapped[str] = mapped_column(String(64))
    event_hash: Mapped[str] = mapped_column(String(64))
    public_key: Mapped[str] = mapped_column(String(64))
    signature: Mapped[str] = mapped_column(String(128))
    ledger_mode: Mapped[str | None] = mapped_column(String(10), index=True)
    ledger_tx: Mapped[str | None] = mapped_column(String(66))
    ledger_block: Mapped[int | None] = mapped_column(BigInteger)


class CustodyTransfer(Base):
    __tablename__ = "custody_transfers"
    __table_args__ = (one_of("status", "pending", "accepted", "rejected", "cancelled"),)
    id: Id = pk()
    evidence_id: Id = fk("evidence.id", cascade=True)
    evidence: Mapped[Evidence] = relationship()
    from_id: Id = fk("users.id")
    from_user: Mapped[User] = relationship(foreign_keys=from_id, lazy="joined")
    to_id: Id = fk("users.id")
    to_user: Mapped[User] = relationship(foreign_keys=to_id, lazy="joined")
    reason: Mapped[str]
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(default=now)
    decided_at: Mapped[datetime | None]


class DevLedgerBlock(Base):
    """The development ledger: hash-linked and signed, but kept in this database. Not a blockchain."""

    __tablename__ = "dev_ledger_blocks"
    number: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    record_key: Mapped[str] = mapped_column(String(64), unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    recorded_at: Mapped[int] = mapped_column(Integer)
    previous_hash: Mapped[str] = mapped_column(String(64))
    block_hash: Mapped[str] = mapped_column(String(64))
    signature: Mapped[str] = mapped_column(String(128))


class ForensicReport(Base):
    __tablename__ = "forensic_reports"
    __table_args__ = (one_of("status", "draft", "final"),)
    id: Id = pk()
    investigation_id: Id = fk("investigations.id", cascade=True)
    evidence_id: Mapped[uuid.UUID | None] = fk("evidence.id")
    evidence: Mapped[Evidence | None] = relationship(lazy="joined")
    author_id: Id = fk("users.id")
    author: Mapped[User] = relationship(lazy="joined")
    title: Mapped[str] = mapped_column(String(200))
    methodology: Mapped[str]
    findings: Mapped[str]
    conclusion: Mapped[str]
    status: Mapped[str] = mapped_column(String(10), default="draft")
    content_hash: Mapped[str | None] = mapped_column(String(64))
    signature: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(default=now)
    finalized_at: Mapped[datetime | None]


class ResponsePlan(Base):
    __tablename__ = "response_plans"
    id: Id = pk()
    incident_id: Id = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), unique=True)
    incident: Mapped[Incident] = relationship()
    assessment: Mapped[str]
    teams: Mapped[list]
    engine: Mapped[str] = mapped_column(String(80))
    uses_ai: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class ResponseTask(Base):
    __tablename__ = "response_tasks"
    __table_args__ = (
        one_of("phase", "containment", "evidence", "notification", "investigation", "recovery", "closure"),
        one_of("status", "pending", "in_progress", "done"),
    )
    id: Id = pk()
    incident_id: Id = fk("incidents.id", cascade=True)
    incident: Mapped[Incident] = relationship()
    phase: Mapped[str] = mapped_column(String(20))
    position: Mapped[int] = mapped_column(default=0)
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    org_id: Mapped[uuid.UUID | None] = fk("organizations.id")
    org: Mapped[Organization | None] = relationship(lazy="joined")
    assignee_id: Mapped[uuid.UUID | None] = fk("users.id")
    assignee: Mapped[User | None] = relationship(foreign_keys=assignee_id, lazy="joined")
    completed_by_id: Mapped[uuid.UUID | None] = fk("users.id")
    completed_by: Mapped[User | None] = relationship(foreign_keys=completed_by_id, lazy="joined")
    completed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=now)


class EmergencyRoom(Base):
    __tablename__ = "emergency_rooms"
    __table_args__ = (one_of("status", "active", "closed"),)
    id: Id = pk()
    number: Mapped[int] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(String(200))
    objective: Mapped[str] = mapped_column(default="")
    incident_id: Id = fk("incidents.id", cascade=True)
    incident: Mapped[Incident] = relationship(lazy="joined")
    created_by_id: Id = fk("users.id")
    created_by: Mapped[User] = relationship(lazy="joined")
    status: Mapped[str] = mapped_column(String(10), default="active")
    created_at: Mapped[datetime] = mapped_column(default=now)
    closed_at: Mapped[datetime | None]
    members: Mapped[list["RoomMember"]] = relationship(cascade="all, delete-orphan")
    updates: Mapped[list["RoomUpdate"]] = relationship(cascade="all, delete-orphan", order_by="RoomUpdate.id")

    @property
    def reference(self) -> str:
        return f"ROOM-{self.number:03d}"


class RoomMember(Base):
    __tablename__ = "room_members"
    room_id: Id = mapped_column(ForeignKey("emergency_rooms.id", ondelete="CASCADE"), primary_key=True)
    org_id: Id = mapped_column(ForeignKey("organizations.id"), primary_key=True, index=True)
    org: Mapped[Organization] = relationship(lazy="joined")
    responsibility: Mapped[str] = mapped_column(String(300), default="")


class RoomUpdate(Base):
    __tablename__ = "room_updates"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Id = fk("emergency_rooms.id", cascade=True)
    user_id: Id = fk("users.id")
    user: Mapped[User] = relationship(lazy="joined")
    kind: Mapped[str] = mapped_column(String(20), default="update")  # update, activity
    text: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Alert(Base):
    """An early warning: a statistical pattern in reported data, not a confirmed future attack."""

    __tablename__ = "alerts"
    id: Id = pk()
    key: Mapped[str] = mapped_column(String(200), unique=True)
    rule: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    observations: Mapped[list]
    org_ids: Mapped[list]
    incident_ids: Mapped[list]
    confidence: Mapped[str] = mapped_column(String(10))
    confidence_basis: Mapped[str]
    recommendations: Mapped[list]
    status: Mapped[str] = mapped_column(String(15), default="active")
    acknowledged_by_id: Mapped[uuid.UUID | None] = fk("users.id")
    acknowledged_by: Mapped[User | None] = relationship(lazy="joined")
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Id = fk("users.id")
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(default="")
    link: Mapped[str] = mapped_column(String(200), default="")
    read: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class AuditLog(Base):
    """Hash-linked, so editing or removing an earlier row is detectable. Triggers in the database refuse both."""

    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    user_id: Mapped[uuid.UUID | None] = fk("users.id")
    user_label: Mapped[str] = mapped_column(String(200))
    org_id: Mapped[uuid.UUID | None] = fk("organizations.id")
    action: Mapped[str] = mapped_column(String(60), index=True)
    outcome: Mapped[str] = mapped_column(String(10), default="success")
    target: Mapped[str] = mapped_column(String(120), default="")
    detail: Mapped[str] = mapped_column(default="")
    ip: Mapped[str] = mapped_column(String(45), default="")
    created_at: Mapped[datetime] = mapped_column(index=True)
    previous_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64))
    # Since revision 0006. Older entries have none of these, and their hash does not cover them.
    module: Mapped[str | None] = mapped_column(String(20))
    entity_type: Mapped[str | None] = mapped_column(String(40))  # the table
    entity_id: Mapped[str | None] = mapped_column(String(64), index=True)
    changes: Mapped[list | None] = mapped_column(JSON(none_as_null=True))  # previous and new values
    request_id: Mapped[str | None] = mapped_column(String(36))
    tx_hash: Mapped[str | None] = mapped_column(String(66))  # the blockchain transaction


class TwinRun(Base):
    __tablename__ = "twin_runs"
    id: Id = pk()
    user_id: Id = fk("users.id")
    controls: Mapped[dict]
    position: Mapped[int] = mapped_column(default=0)
    incident_id: Mapped[uuid.UUID | None] = fk("incidents.id", cascade=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class DemoRun(Base):
    __tablename__ = "demo_runs"
    id: Id = pk()
    test_key: Mapped[str] = mapped_column(String(30), index=True)
    status: Mapped[str] = mapped_column(String(10))
    input: Mapped[str]
    expected: Mapped[str]
    actual: Mapped[str]
    duration_ms: Mapped[int]
    logs: Mapped[list]
    user_id: Id = fk("users.id")
    user: Mapped[User] = relationship(lazy="joined")
    created_at: Mapped[datetime] = mapped_column(default=now)


class DatasetIndicator(Base):
    """What a dataset says about an indicator in one incident. The indicator itself is shared by the platform."""

    __tablename__ = "dataset_indicators"
    __table_args__ = (UniqueConstraint("dataset_id", "incident_id", "indicator_id"),)
    id: Id = pk()
    dataset_id: Id = fk("datasets.id", cascade=True)
    incident_id: Id = fk("incidents.id", cascade=True)
    incident: Mapped[Incident] = relationship()
    indicator_id: Id = fk("indicators.id", cascade=True)
    indicator: Mapped[Indicator] = relationship(lazy="joined")
    category: Mapped[str] = mapped_column(String(30))
    severity: Mapped[str] = mapped_column(String(20))
    confidence: Mapped[int]  # 0 to 100
    source: Mapped[str] = mapped_column(String(200))
    explanation: Mapped[str]
    first_seen: Mapped[datetime]
    last_seen: Mapped[datetime]


class DatasetRecord(Base):
    """One row of an imported file, exactly as it was read."""

    __tablename__ = "dataset_records"
    id: Id = pk()
    dataset_id: Id = fk("datasets.id", cascade=True)
    row: Mapped[int]
    data: Mapped[dict]
    mapped: Mapped[dict]
    incident_id: Mapped[uuid.UUID | None] = fk("incidents.id")


class TestRun(Base):
    """A run of the Data Lab testing centre. Results are added one by one as the tests finish."""

    __test__ = False  # not a pytest class
    __tablename__ = "test_runs"
    id: Id = pk()
    number: Mapped[int] = mapped_column(unique=True)
    planned: Mapped[list]
    results: Mapped[list]
    environment: Mapped[dict]
    user_id: Id = fk("users.id")
    user: Mapped[User] = relationship(lazy="joined")
    created_at: Mapped[datetime] = mapped_column(default=now)
    finished_at: Mapped[datetime | None]

    @property
    def reference(self) -> str:
        return f"RUN-{self.number:04d}"


class KnownVulnerability(Base):
    """Real public data from the CISA catalogue. See services/feed.py."""

    __tablename__ = "known_vulnerabilities"
    cve: Mapped[str] = mapped_column(String(30), primary_key=True)
    vendor: Mapped[str] = mapped_column(String(200))
    product: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(400))
    description: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    notes: Mapped[str] = mapped_column(Text)
    date_added: Mapped[date] = mapped_column(index=True)
    due_date: Mapped[date | None]
    ransomware: Mapped[bool]


class SystemSetting(Base):
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[dict]
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


# --- Wallets and transactions signed in MetaMask. The private keys never leave the wallet. ---


class UserWallet(Base):
    """An address whose owner proved control of it. That proves control of a key, not who the person is, so an
    administrator approves it. Only then the smart contracts accept it."""

    __tablename__ = "user_wallets"
    __table_args__ = (
        one_of("status", "pending", "approved", "revoked"),
        # One wallet per person and one person per wallet. Withdrawn ones stay as history.
        *(Index(f"uq_user_wallets_{column}", column, unique=True, sqlite_where=text("status <> 'revoked'"),
                postgresql_where=text("status <> 'revoked'")) for column in ("user_id", "address")),
    )
    id: Id = pk()
    user_id: Id = mapped_column(ForeignKey("users.id"))
    user: Mapped[User] = relationship(foreign_keys=user_id, lazy="joined")
    address: Mapped[str] = mapped_column(String(42))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    roles: Mapped[list] = mapped_column(default=list)  # what the smart contract allows now. The worker keeps it right
    access_tx: Mapped[str | None] = mapped_column(String(66))
    funding_tx: Mapped[str | None] = mapped_column(String(66))
    decided_by_id: Mapped[uuid.UUID | None] = fk("users.id")
    decided_by: Mapped[User | None] = relationship(foreign_keys=decided_by_id, lazy="joined")
    decided_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=now)


class WalletChallenge(Base):
    """A text to sign once, within a few minutes, to prove control of an address."""

    __tablename__ = "wallet_challenges"
    id: Id = pk()
    user_id: Id = fk("users.id")
    address: Mapped[str] = mapped_column(String(42))
    message: Mapped[str]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class ChainContract(Base):
    """A deployed smart contract. The network is named by its first block, so another network is never confused with it."""

    __tablename__ = "chain_contracts"
    __table_args__ = (UniqueConstraint("name", "network", "deployer"),)
    id: Id = pk()
    name: Mapped[str] = mapped_column(String(40))
    version: Mapped[str] = mapped_column(String(10))
    network: Mapped[str] = mapped_column(String(66))
    deployer: Mapped[str] = mapped_column(String(42))
    address: Mapped[str] = mapped_column(String(42))
    tx: Mapped[str] = mapped_column(String(66))
    block: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(default=now)


CHAIN_KINDS = ("evidence", "custody", "incident", "intel", "intel_sharing")


class ChainTransaction(Base):
    """A transaction that a person signs in their wallet. Only the server marks it as confirmed, from its receipt."""

    __tablename__ = "chain_transactions"
    __table_args__ = (
        one_of("kind", *CHAIN_KINDS),
        # rejected: never sent   failed: sent, but it did not succeed
        one_of("status", "prepared", "submitted", "confirmed", "rejected", "failed"),
    )
    id: Id = pk()
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(10), default="prepared", index=True)
    label: Mapped[str] = mapped_column(String(120))  # EV-2026-0001. Copied, because the transaction stays when a record goes
    link: Mapped[str] = mapped_column(String(200))
    user_id: Id = fk("users.id")
    user: Mapped[User] = relationship(lazy="joined")
    sender: Mapped[str] = mapped_column(String(42))
    contract_name: Mapped[str] = mapped_column(String(40))
    contract: Mapped[str] = mapped_column(String(42))
    method: Mapped[str] = mapped_column(String(40))
    data: Mapped[str]  # what the wallet is asked to sign, exactly
    chain_id: Mapped[int] = mapped_column(BigInteger)
    from_block: Mapped[int] = mapped_column(BigInteger)
    tx_hash: Mapped[str | None] = mapped_column(String(66), unique=True)
    block: Mapped[int | None] = mapped_column(BigInteger)
    block_time: Mapped[datetime | None]
    gas_used: Mapped[int | None] = mapped_column(BigInteger)
    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)
    submitted_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    entries: Mapped[list["ChainEntry"]] = relationship(back_populates="transaction", cascade="all, delete-orphan", order_by="ChainEntry.position")


class ChainEntry(Base):
    """One record inside a transaction: which hash belongs to which item."""

    __tablename__ = "chain_entries"
    __table_args__ = (
        # The same thing cannot be sent twice at the same time. A failed attempt frees its place.
        Index("uq_chain_entries_active", "kind", "subject_id", "version", unique=True, sqlite_where=text("active"), postgresql_where=text("active")),
    )
    id: Id = pk()
    transaction_id: Id = fk("chain_transactions.id", cascade=True)
    transaction: Mapped[ChainTransaction] = relationship(back_populates="entries", lazy="joined")
    position: Mapped[int] = mapped_column(default=0)
    kind: Mapped[str] = mapped_column(String(20))
    subject_id: Id = mapped_column(index=True)  # not a foreign key: the entry outlives the item
    version: Mapped[int] = mapped_column(default=1)
    chain_key: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    snapshot: Mapped[dict | None]  # what was hashed, with its secret random value. Never leaves the database
    active: Mapped[bool] = mapped_column(default=True)
