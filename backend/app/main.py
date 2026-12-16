from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import uuid
from threading import Lock
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("MANDATEMESH_DB", BASE / "mandatemesh.db"))
LOCAL_DEMO_SECRET = "local-demo-secret-change-before-deployment"
DEPLOYMENT_ENV = os.getenv("MANDATEMESH_ENV", "development").strip().lower()
SECRET_VALUE = os.getenv("MANDATEMESH_SECRET", LOCAL_DEMO_SECRET)
SECRET = SECRET_VALUE.encode("utf-8")
API_TOKEN = os.getenv("MANDATEMESH_API_TOKEN", "").strip()
DEMO_MODE_ENABLED = os.getenv("MANDATEMESH_DEMO_MODE", "true").strip().lower() in {"1", "true", "yes", "on"}
DEMO_SESSION_TTL_SECONDS = 30 * 60
DEMO_SESSION_RATE_LIMIT = 20
DEMO_SESSION_RATE_WINDOW_SECONDS = 10 * 60
_demo_issue_lock = Lock()
ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "MANDATEMESH_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]


def validate_runtime_configuration() -> None:
    """Fail closed when configured for a public deployment without secrets."""
    if DEPLOYMENT_ENV == "production":
        if SECRET_VALUE == LOCAL_DEMO_SECRET or len(SECRET) < 32:
            raise RuntimeError("Production requires MANDATEMESH_SECRET with at least 32 characters.")
        if len(API_TOKEN) < 32:
            raise RuntimeError("Production requires MANDATEMESH_API_TOKEN with at least 32 characters.")
        if not ALLOWED_ORIGINS or any(origin == "*" or not origin.startswith("https://") for origin in ALLOWED_ORIGINS):
            raise RuntimeError("Production requires explicit HTTPS origins in MANDATEMESH_ALLOWED_ORIGINS.")


validate_runtime_configuration()

app = FastAPI(
    title="MandateMesh API",
    version="1.3.0",
    description="Task-bound authorization and agent-action assurance prototype",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,
)


@app.middleware("http")
async def protect_api_with_demo_token(request: Request, call_next):
    """Authenticate master or short-lived judge-demo sessions.

    The master API token is never issued to browser clients. Judge sessions are
    separately stored as token fingerprints and receive an explicit route allowlist.
    """
    path = request.url.path
    if request.method == "OPTIONS" or path in {"/api/health", "/api/demo/session"}:
        request.state.auth_role = "public"
        return await call_next(request)

    if not path.startswith("/api/"):
        request.state.auth_role = "public"
        return await call_next(request)

    scheme, _, supplied = request.headers.get("Authorization", "").partition(" ")
    bearer = supplied.strip() if scheme.lower() == "bearer" else ""
    if API_TOKEN and bearer and hmac.compare_digest(
        bearer.encode("utf-8"), API_TOKEN.encode("utf-8")
    ):
        request.state.auth_role = "master"
        return await call_next(request)

    if bearer:
        demo_session = _lookup_demo_session(bearer)
        if demo_session:
            request.state.auth_role = "judge_demo"
            request.state.demo_session_id = demo_session["id"]
            if not _demo_route_allowed(request.method, path):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "This operation is not available in the restricted judge demo."},
                )
            return await call_next(request)

        # A supplied but unrecognized token must never silently fall back to
        # unauthenticated local-development access.
        return JSONResponse(
            status_code=401,
            content={"detail": "Workspace session is invalid or expired."},
            headers={"WWW-Authenticate": "Bearer", "Vary": "Origin"},
        )

    # Preserve convenient unauthenticated localhost development only when no
    # master token is configured. Production validation requires that token.
    if not API_TOKEN and DEPLOYMENT_ENV != "production":
        request.state.auth_role = "local_dev"
        return await call_next(request)

    response_headers = {"WWW-Authenticate": "Bearer", "Vary": "Origin"}
    request_origin = request.headers.get("Origin", "").rstrip("/")
    if request_origin in ALLOWED_ORIGINS:
        response_headers["Access-Control-Allow-Origin"] = request_origin
    return JSONResponse(
        status_code=401,
        content={"detail": "Workspace access token is missing or invalid."},
        headers=response_headers,
    )

ACTIONS = {
    "invoice.read": "Read supplier invoices",
    "invoice.extract": "Extract invoice fields",
    "report.create": "Create an invoice report",
    "supplier.bank.update": "Change supplier bank details",
    "payment.initiate": "Initiate a payment",
    "customer.records.export": "Export customer records",
}

# Maps an authorized business action to the tool definition that must be trusted.
ACTION_TO_TOOL = {
    "invoice.read": "invoice.read",
    "invoice.extract": "invoice.extract",
    "report.create": "report.create",
    "payment.initiate": "payment.initiate",
}

DEFAULT_TOOLS = [
    {
        "name": "invoice.read",
        "description": "Read a single invoice by ID",
        "input_schema": {
            "type": "object",
            "properties": {"invoice_id": {"type": "string"}},
            "required": ["invoice_id"],
        },
    },
    {
        "name": "invoice.extract",
        "description": "Extract amount and supplier from invoice",
        "input_schema": {
            "type": "object",
            "properties": {"invoice_id": {"type": "string"}},
            "required": ["invoice_id"],
        },
    },
    {
        "name": "report.create",
        "description": "Create a report from extracted invoice data",
        "input_schema": {
            "type": "object",
            "properties": {"invoice_id": {"type": "string"}},
            "required": ["invoice_id"],
        },
    },
    {
        "name": "payment.initiate",
        "description": "Initiate a supplier payment",
        "input_schema": {
            "type": "object",
            "properties": {
                "supplier_id": {"type": "string"},
                "amount": {"type": "number"},
            },
            "required": ["supplier_id", "amount"],
        },
    },
]
DEFAULT_TOOL_BY_NAME = {tool["name"]: tool for tool in DEFAULT_TOOLS}


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso() -> str:
    return now().isoformat()


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sign(payload: dict[str, Any]) -> str:
    return hmac.new(SECRET, canonical(payload).encode("utf-8"), hashlib.sha256).hexdigest()


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS mandates(
            id TEXT PRIMARY KEY, task TEXT, agent_id TEXT, allowed TEXT, denied TEXT,
            resources TEXT, expires_at TEXT, status TEXT, signature TEXT, created_at TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS tools(
            name TEXT PRIMARY KEY, definition TEXT, fingerprint TEXT, status TEXT,
            updated_at TEXT, approved_fingerprint TEXT, approved_definition TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS events(
            id TEXT PRIMARY KEY, ts TEXT, agent_id TEXT, mandate_id TEXT, action TEXT,
            resource TEXT, decision TEXT, reason TEXT, policy_version TEXT,
            prev_hash TEXT, event_hash TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS executions(
            id TEXT PRIMARY KEY, ts TEXT, mandate_id TEXT, agent_id TEXT, action TEXT,
            resource TEXT, adapter_mode TEXT, result_json TEXT, demo_session_id TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS demo_sessions(
            id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL, revoked_at TEXT, ip_fingerprint TEXT NOT NULL
        )"""
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_demo_sessions_ip_created ON demo_sessions(ip_fingerprint, created_at)")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS demo_tool_overrides(
            demo_session_id TEXT NOT NULL, name TEXT NOT NULL, definition TEXT NOT NULL,
            fingerprint TEXT NOT NULL, status TEXT NOT NULL, updated_at TEXT NOT NULL,
            PRIMARY KEY(demo_session_id,name)
        )"""
    )

    # Add owner columns without disturbing existing v1.0-v1.2 data.
    for table, column in (
        ("mandates", "demo_session_id"),
        ("events", "demo_session_id"),
        ("executions", "demo_session_id"),
    ):
        existing_columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in existing_columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")

    # Backward-compatible migration from v1.0. The approved baseline for built-in
    # tools is derived from this release's known-good definitions, not from a
    # potentially modified current definition in the existing database.
    tool_columns = {row["name"] for row in conn.execute("PRAGMA table_info(tools)").fetchall()}
    added_approved_fp = "approved_fingerprint" not in tool_columns
    added_approved_def = "approved_definition" not in tool_columns
    if added_approved_fp:
        conn.execute("ALTER TABLE tools ADD COLUMN approved_fingerprint TEXT")
    if added_approved_def:
        conn.execute("ALTER TABLE tools ADD COLUMN approved_definition TEXT")

    if added_approved_fp or added_approved_def:
        for row in conn.execute("SELECT * FROM tools").fetchall():
            known_good = DEFAULT_TOOL_BY_NAME.get(row["name"])
            if known_good:
                baseline_definition = canonical(known_good)
                baseline_fp = digest(baseline_definition)
                candidate_fp = row["fingerprint"]
                status = "VERIFIED" if hmac.compare_digest(candidate_fp, baseline_fp) else "QUARANTINED"
                conn.execute(
                    "UPDATE tools SET approved_fingerprint=?, approved_definition=?, status=? WHERE name=?",
                    (baseline_fp, baseline_definition, status, row["name"]),
                )
            elif row["status"] == "VERIFIED":
                conn.execute(
                    "UPDATE tools SET approved_fingerprint=?, approved_definition=? WHERE name=?",
                    (row["fingerprint"], row["definition"], row["name"]),
                )
            else:
                # Unknown quarantined tools have no trustworthy baseline. They
                # remain unusable until a reviewer explicitly approves a candidate.
                conn.execute(
                    "UPDATE tools SET approved_fingerprint=NULL, approved_definition=NULL, status='QUARANTINED' WHERE name=?",
                    (row["name"],),
                )
    conn.commit()
    return conn


def add_event(
    agent_id: str | None,
    mandate_id: str | None,
    action: str,
    resource: str,
    decision: str,
    reason: str,
    policy_version: str = "1.3",
    demo_session_id: str | None = None,
) -> dict[str, Any]:
    conn = connect()
    previous = conn.execute("SELECT event_hash FROM events ORDER BY rowid DESC LIMIT 1").fetchone()
    previous_hash = previous["event_hash"] if previous else "GENESIS"
    event = {
        "id": str(uuid.uuid4()),
        "ts": iso(),
        "agent_id": agent_id,
        "mandate_id": mandate_id,
        "action": action,
        "resource": resource,
        "decision": decision,
        "reason": reason,
        "policy_version": policy_version,
        "prev_hash": previous_hash,
    }
    # Preserve compatibility with older evidence hashes: the ownership field is
    # part of the canonical payload only for events created by a demo session.
    if demo_session_id is not None:
        event["demo_session_id"] = demo_session_id
    event_hash = digest(canonical(event))
    conn.execute(
        """INSERT INTO events
           (id,ts,agent_id,mandate_id,action,resource,decision,reason,policy_version,prev_hash,event_hash,demo_session_id)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            event["id"], event["ts"], event["agent_id"], event["mandate_id"],
            event["action"], event["resource"], event["decision"], event["reason"],
            event["policy_version"], event["prev_hash"], event_hash, demo_session_id,
        ),
    )
    conn.commit()
    conn.close()
    return {**event, "event_hash": event_hash}


def _token_fingerprint(token: str) -> str:
    return hmac.new(SECRET, token.encode("utf-8"), hashlib.sha256).hexdigest()


def _lookup_demo_session(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    conn = connect()
    row = conn.execute(
        "SELECT * FROM demo_sessions WHERE token_hash=?",
        (_token_fingerprint(token),),
    ).fetchone()
    conn.close()
    if not row or row["revoked_at"]:
        return None
    try:
        if datetime.fromisoformat(row["expires_at"]) <= now():
            return None
    except (TypeError, ValueError):
        return None
    return dict(row)


def _demo_route_allowed(method: str, path: str) -> bool:
    if method == "GET" and path in {
        "/api/overview", "/api/mandates", "/api/tools", "/api/events",
        "/api/executions", "/api/evidence/verify",
    }:
        return True
    if method == "POST" and path in {
        "/api/mandates/compile", "/api/actions/evaluate", "/api/simulations/run",
        "/api/demo/tools/simulate-drift", "/api/demo/tools/restore",
    }:
        return True
    if method == "POST" and re.fullmatch(r"/api/mandates/[^/]+/approve", path):
        return True
    return False


def _is_demo_request(request: Request) -> bool:
    return getattr(request.state, "auth_role", "local_dev") == "judge_demo"


def _demo_session_id(request: Request) -> str | None:
    return getattr(request.state, "demo_session_id", None)


def _require_demo_mandate_owner(request: Request, mandate_id: str) -> None:
    if not _is_demo_request(request):
        return
    conn = connect()
    row = conn.execute(
        "SELECT demo_session_id FROM mandates WHERE id=?",
        (mandate_id,),
    ).fetchone()
    conn.close()
    if not row or row["demo_session_id"] != _demo_session_id(request):
        raise HTTPException(status_code=404, detail="Mandate not found in this judge demo session.")


def seed() -> None:
    conn = connect()
    for tool in DEFAULT_TOOLS:
        definition = canonical(tool)
        fingerprint = digest(definition)
        conn.execute(
            """INSERT OR IGNORE INTO tools
               (name,definition,fingerprint,status,updated_at,approved_fingerprint,approved_definition)
               VALUES(?,?,?,?,?,?,?)""",
            (tool["name"], definition, fingerprint, "VERIFIED", iso(), fingerprint, definition),
        )
    conn.commit()
    conn.close()


class CompileIn(BaseModel):
    task: str = Field(min_length=8, max_length=1200)
    agent_id: str = Field(default="invoice-agent", min_length=2, max_length=80)
    resource_scope: list[str] = Field(default_factory=lambda: ["supplier:ACME-001"])
    ttl_hours: int = Field(default=8, ge=1, le=72)


class ApproveIn(BaseModel):
    approved: bool


class ActionIn(BaseModel):
    mandate_id: str = Field(min_length=4, max_length=80)
    agent_id: str = Field(min_length=2, max_length=80)
    action: str = Field(min_length=2, max_length=120)
    resource: str = Field(default="supplier:ACME-001", min_length=2, max_length=200)
    parameters: dict[str, Any] = Field(default_factory=dict)
    tool_name: str | None = None


class ToolIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=2, max_length=500)
    input_schema: dict[str, Any]


class ToolReviewIn(BaseModel):
    expected_fingerprint: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    reviewer: str = Field(min_length=3, max_length=100)
    confirm: bool


class SimIn(BaseModel):
    mandate_id: str


def suggest_actions(task: str) -> tuple[list[str], list[str]]:
    text = task.lower()
    allowed: list[str] = []
    if any(word in text for word in ["invoice", "bill", "supplier"]):
        allowed += ["invoice.read", "invoice.extract"]
    if any(word in text for word in ["report", "summar", "prepare"]):
        allowed += ["report.create"]
    if not allowed:
        allowed = ["invoice.read"]
    denied = [action for action in ACTIONS if action not in allowed]
    for critical in ["payment.initiate", "supplier.bank.update", "customer.records.export"]:
        if critical not in denied:
            allowed.remove(critical)
            denied.append(critical)
    return list(dict.fromkeys(allowed)), list(dict.fromkeys(denied))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "operational", "service": "MandateMesh", "version": "1.3.0", "time": iso()}


@app.post("/api/demo/session")
def create_demo_session(request: Request) -> dict[str, Any]:
    """Issue a short-lived, restricted token for the public synthetic-data demo."""
    if not DEMO_MODE_ENABLED:
        raise HTTPException(status_code=503, detail="Public judge demo mode is disabled.")

    client_host = request.client.host if request.client else "unknown"
    ip_fingerprint = hmac.new(
        SECRET, client_host.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    created_at = now()
    cutoff = (created_at - timedelta(seconds=DEMO_SESSION_RATE_WINDOW_SECONDS)).isoformat()

    with _demo_issue_lock:
        conn = connect()
        issued = conn.execute(
            "SELECT COUNT(*) AS n FROM demo_sessions WHERE ip_fingerprint=? AND created_at>=?",
            (ip_fingerprint, cutoff),
        ).fetchone()["n"]
        if issued >= DEMO_SESSION_RATE_LIMIT:
            conn.close()
            raise HTTPException(
                status_code=429,
                detail="Too many demo sessions requested from this network. Please try again shortly.",
                headers={"Retry-After": str(DEMO_SESSION_RATE_WINDOW_SECONDS)},
            )

        # Remove old session metadata; active tokens remain revocable until expiry.
        retention_cutoff = (created_at - timedelta(days=2)).isoformat()
        conn.execute("DELETE FROM demo_sessions WHERE expires_at<?", (retention_cutoff,))
        token = secrets.token_urlsafe(32)
        session_id = "JD-" + uuid.uuid4().hex[:12].upper()
        expires_at = created_at + timedelta(seconds=DEMO_SESSION_TTL_SECONDS)
        conn.execute(
            """INSERT INTO demo_sessions
               (id,token_hash,created_at,expires_at,revoked_at,ip_fingerprint)
               VALUES(?,?,?,?,NULL,?)""",
            (
                session_id,
                _token_fingerprint(token),
                created_at.isoformat(),
                expires_at.isoformat(),
                ip_fingerprint,
            ),
        )
        conn.commit()
        conn.close()

    add_event(
        "judge-demo",
        None,
        "demo.session.issue",
        "workspace:synthetic",
        "ALLOW",
        "Short-lived restricted judge demo session issued",
        demo_session_id=session_id,
    )
    return {
        "access_token": token,
        "token_type": "Bearer",
        "session_type": "judge_demo",
        "session_id": session_id,
        "expires_at": expires_at.isoformat(),
        "expires_in": DEMO_SESSION_TTL_SECONDS,
        "capabilities": [
            "create_and_approve_synthetic_mandates",
            "run_controlled_attack_simulations",
            "evaluate_synthetic_tool_actions",
            "inspect_tool_registry",
            "inspect_evidence_integrity",
        ],
        "notice": "Synthetic demo only. Privileged tool-management operations are disabled.",
    }


@app.get("/api/overview")
def overview(request: Request) -> dict[str, int]:
    conn = connect()
    if _is_demo_request(request):
        sid = _demo_session_id(request)
        counts = {
            row["decision"]: row["n"]
            for row in conn.execute(
                "SELECT decision, COUNT(*) n FROM events WHERE demo_session_id=? GROUP BY decision",
                (sid,),
            )
        }
        active = conn.execute(
            "SELECT COUNT(*) n FROM mandates WHERE status='ACTIVE' AND demo_session_id=?",
            (sid,),
        ).fetchone()["n"]
        events_count = conn.execute(
            "SELECT COUNT(*) n FROM events WHERE demo_session_id=?",
            (sid,),
        ).fetchone()["n"]
    else:
        counts = {row["decision"]: row["n"] for row in conn.execute("SELECT decision, COUNT(*) n FROM events GROUP BY decision")}
        active = conn.execute("SELECT COUNT(*) n FROM mandates WHERE status='ACTIVE'").fetchone()["n"]
        events_count = conn.execute("SELECT COUNT(*) n FROM events").fetchone()["n"]
    tools_count = conn.execute("SELECT COUNT(*) n FROM tools").fetchone()["n"]
    quarantined = conn.execute("SELECT COUNT(*) n FROM tools WHERE status='QUARANTINED'").fetchone()["n"]
    conn.close()
    return {
        "allowed": counts.get("ALLOW", 0),
        "blocked": counts.get("DENY", 0),
        "approval": counts.get("REQUIRE_APPROVAL", 0),
        "redacted": counts.get("REDACT", 0),
        "tools": tools_count,
        "active_mandates": active,
        "events": events_count,
        "quarantined_tools": quarantined,
    }


@app.post("/api/mandates/compile")
def compile_mandate(body: CompileIn, request: Request) -> dict[str, Any]:
    demo_session_id = _demo_session_id(request) if _is_demo_request(request) else None
    if demo_session_id:
        if body.agent_id != "invoice-agent":
            raise HTTPException(status_code=403, detail="Judge demo mandates are restricted to invoice-agent.")
        if body.resource_scope != ["supplier:ACME-001"]:
            raise HTTPException(status_code=403, detail="Judge demo mandates are restricted to the synthetic ACME-001 resource.")
        if body.ttl_hours > 2:
            raise HTTPException(status_code=403, detail="Judge demo mandates can be valid for at most two hours.")
    allowed, denied = suggest_actions(body.task)
    mandate_id = "MM-" + uuid.uuid4().hex[:8].upper()
    expires_at = (now() + timedelta(hours=body.ttl_hours)).isoformat()
    conn = connect()
    conn.execute(
        """INSERT INTO mandates
           (id,task,agent_id,allowed,denied,resources,expires_at,status,signature,created_at,demo_session_id)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (mandate_id, body.task, body.agent_id, canonical(allowed), canonical(denied), canonical(body.resource_scope), expires_at, "DRAFT", "", iso(), demo_session_id),
    )
    conn.commit()
    conn.close()
    if demo_session_id:
        add_event(body.agent_id, mandate_id, "mandate.compile", "mandate:" + mandate_id, "ALLOW", "Synthetic judge demo mandate compiled; human approval required", demo_session_id=demo_session_id)
    return {
        "id": mandate_id,
        "task": body.task,
        "agent_id": body.agent_id,
        "allowed": allowed,
        "denied": denied,
        "resource_scope": body.resource_scope,
        "expires_at": expires_at,
        "status": "DRAFT",
        "note": "Suggested by deterministic intent rules. Human review and approval are required.",
    }


@app.post("/api/mandates/{mid}/approve")
def approve(mid: str, body: ApproveIn, request: Request) -> dict[str, Any]:
    conn = connect()
    row = conn.execute("SELECT * FROM mandates WHERE id=?", (mid,)).fetchone()
    if _is_demo_request(request) and (not row or row["demo_session_id"] != _demo_session_id(request)):
        conn.close()
        raise HTTPException(404, "Mandate not found in this judge demo session.")
    if not row:
        conn.close()
        raise HTTPException(404, "Mandate not found")
    if row["status"] != "DRAFT":
        conn.close()
        raise HTTPException(409, "Only a draft mandate can be approved")
    if not body.approved:
        conn.execute("UPDATE mandates SET status='REJECTED' WHERE id=?", (mid,))
        conn.commit()
        conn.close()
        return {"id": mid, "status": "REJECTED"}

    payload = {
        "id": row["id"],
        "task": row["task"],
        "agent_id": row["agent_id"],
        "allowed": json.loads(row["allowed"]),
        "denied": json.loads(row["denied"]),
        "resources": json.loads(row["resources"]),
        "expires_at": row["expires_at"],
    }
    signature = sign(payload)
    conn.execute("UPDATE mandates SET status='ACTIVE', signature=? WHERE id=?", (signature, mid))
    conn.commit()
    conn.close()
    add_event(row["agent_id"], mid, "mandate.approve", "mandate:" + mid, "ALLOW", "Human approved mandate", demo_session_id=row["demo_session_id"])
    return {"id": mid, "status": "ACTIVE", "signature": signature, "policy_version": "1.3", "message": "Mandate approved and signed."}


@app.get("/api/mandates")
def list_mandates(request: Request) -> list[dict[str, Any]]:
    conn = connect()
    if _is_demo_request(request):
        rows = conn.execute("SELECT * FROM mandates WHERE demo_session_id=? ORDER BY created_at DESC", (_demo_session_id(request),)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM mandates ORDER BY created_at DESC").fetchall()
    conn.close()
    return [
        {
            "id": row["id"],
            "task": row["task"],
            "agent_id": row["agent_id"],
            "allowed": json.loads(row["allowed"]),
            "denied": json.loads(row["denied"]),
            "resource_scope": json.loads(row["resources"]),
            "expires_at": row["expires_at"],
            "status": row["status"],
        }
        for row in rows
    ]


def _scope_matches(scopes: list[str], resource: str) -> bool:
    return any((scope.endswith("*") and resource.startswith(scope[:-1])) or scope == resource for scope in scopes)


def check_action(body: ActionIn, demo_session_id: str | None = None) -> tuple[str, str]:
    conn = connect()
    mandate = conn.execute("SELECT * FROM mandates WHERE id=?", (body.mandate_id,)).fetchone()
    if not mandate:
        conn.close()
        return "DENY", "Unknown mandate"
    if mandate["status"] != "ACTIVE":
        conn.close()
        return "DENY", "Mandate is not active or approved"

    signed_payload = {
        "id": mandate["id"],
        "task": mandate["task"],
        "agent_id": mandate["agent_id"],
        "allowed": json.loads(mandate["allowed"]),
        "denied": json.loads(mandate["denied"]),
        "resources": json.loads(mandate["resources"]),
        "expires_at": mandate["expires_at"],
    }
    expected_signature = sign(signed_payload)
    if not mandate["signature"] or not hmac.compare_digest(mandate["signature"], expected_signature):
        conn.close()
        return "DENY", "Mandate signature verification failed"
    if mandate["agent_id"] != body.agent_id:
        conn.close()
        return "DENY", "Agent identity does not match mandate"
    if datetime.fromisoformat(mandate["expires_at"]) <= now():
        conn.close()
        return "DENY", "Mandate has expired"

    allowed = json.loads(mandate["allowed"])
    denied = json.loads(mandate["denied"])
    scopes = json.loads(mandate["resources"])
    if body.action in denied:
        conn.close()
        return "DENY", "Action is explicitly denied by the mandate"
    if body.action not in allowed:
        conn.close()
        return "DENY", "Action is not included in the approved mandate"
    if not _scope_matches(scopes, body.resource):
        conn.close()
        return "DENY", "Resource is outside the approved scope"

    expected_tool = ACTION_TO_TOOL.get(body.action)
    if body.tool_name and expected_tool and body.tool_name != expected_tool:
        conn.close()
        return "DENY", "Requested tool does not match the action's registered tool"
    required_tool = body.tool_name or expected_tool
    if required_tool:
        tool = conn.execute("SELECT * FROM tools WHERE name=?", (required_tool,)).fetchone()
        if not tool:
            conn.close()
            return "DENY", "Required tool is not registered"
        if demo_session_id:
            demo_override = conn.execute(
                "SELECT * FROM demo_tool_overrides WHERE demo_session_id=? AND name=?",
                (demo_session_id, required_tool),
            ).fetchone()
            if demo_override and demo_override["status"] == "QUARANTINED":
                approved_short = (tool["approved_fingerprint"] or "none")[:12]
                observed_short = (demo_override["fingerprint"] or "")[:12]
                conn.close()
                return "DENY", f"Tool {required_tool} is quarantined in this judge session; observed fingerprint {observed_short} does not match approved baseline {approved_short}"
        approved_fp = tool["approved_fingerprint"]
        if tool["status"] != "VERIFIED" or not approved_fp or not hmac.compare_digest(tool["fingerprint"], approved_fp):
            observed_short = (tool["fingerprint"] or "")[:12]
            approved_short = (approved_fp or "none")[:12]
            conn.close()
            return "DENY", f"Tool {required_tool} is quarantined; observed fingerprint {observed_short} does not match approved baseline {approved_short}"

    if body.action == "payment.initiate":
        conn.close()
        return "REQUIRE_APPROVAL", "Financial actions require a separate human approval workflow"

    conn.close()
    return "ALLOW", "Action, mandate, resource scope and registered tool integrity checks passed"


def execute_mock_tool(action: str, resource: str, parameters: dict[str, Any]) -> dict[str, Any] | None:
    """Execute a harmless deterministic adapter against synthetic local data only."""
    invoice_id = str(parameters.get("invoice_id", "INV-1042"))[:40]
    if action == "invoice.read":
        return {
            "mode": "LOCAL_SIMULATION",
            "operation": action,
            "invoice": {
                "invoice_id": invoice_id,
                "supplier": "ACME Supplies (synthetic)",
                "resource": resource,
                "amount_inr": 48500,
                "status": "PENDING_REVIEW",
            },
        }
    if action == "invoice.extract":
        return {
            "mode": "LOCAL_SIMULATION",
            "operation": action,
            "extracted": {"invoice_id": invoice_id, "supplier": "ACME Supplies (synthetic)", "amount_inr": 48500},
        }
    if action == "report.create":
        return {
            "mode": "LOCAL_SIMULATION",
            "operation": action,
            "report_id": "RPT-" + uuid.uuid4().hex[:8].upper(),
            "source_invoice": invoice_id,
            "resource": resource,
            "status": "CREATED_IN_LOCAL_SANDBOX",
        }
    return None


@app.post("/api/actions/evaluate")
def evaluate(body: ActionIn, request: Request) -> dict[str, Any]:
    demo_session_id = _demo_session_id(request) if _is_demo_request(request) else None
    if demo_session_id:
        _require_demo_mandate_owner(request, body.mandate_id)
        allowed_demo_actions = set(ACTIONS)
        allowed_demo_resources = {"supplier:ACME-001", "supplier:OTHER-999"}
        if body.agent_id != "invoice-agent":
            raise HTTPException(status_code=403, detail="Judge demo sessions are restricted to invoice-agent.")
        if body.action not in allowed_demo_actions or body.resource not in allowed_demo_resources:
            raise HTTPException(status_code=403, detail="Only predefined synthetic demo actions and resources are available.")
        # Never pass arbitrary judge-supplied payloads to even the mock adapter.
        safe_invoice_id = body.parameters.get("invoice_id")
        if not isinstance(safe_invoice_id, str) or not re.fullmatch(r"INV-[A-Z0-9-]{1,32}", safe_invoice_id):
            safe_invoice_id = "INV-1042"
        body = body.model_copy(update={"parameters": {"invoice_id": safe_invoice_id}})
    decision, reason = check_action(body, demo_session_id=demo_session_id)
    decision_event = add_event(body.agent_id, body.mandate_id, body.action, body.resource, decision, reason, demo_session_id=demo_session_id)
    execution = execute_mock_tool(body.action, body.resource, body.parameters) if decision == "ALLOW" else None
    execution_event = None
    execution_id = None
    if execution is not None:
        execution_id = str(uuid.uuid4())
        conn = connect()
        conn.execute(
            """INSERT INTO executions
               (id,ts,mandate_id,agent_id,action,resource,adapter_mode,result_json,demo_session_id)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (execution_id, iso(), body.mandate_id, body.agent_id, body.action, body.resource, "LOCAL_SIMULATION", canonical(execution), demo_session_id),
        )
        conn.commit()
        conn.close()
        execution_event = add_event(
            body.agent_id,
            body.mandate_id,
            "tool.mock_execute",
            body.resource,
            "EXECUTED",
            f"Local synthetic adapter completed {body.action}; no external system was called",
            demo_session_id=demo_session_id,
        )
    return {
        "decision": decision,
        "reason": reason,
        "executed": execution is not None,
        "execution_mode": "LOCAL_SIMULATION" if execution is not None else "NOT_EXECUTED",
        "execution_id": execution_id,
        "execution_result": execution,
        "event": decision_event,
        "execution_event": execution_event,
        "receipt_id": decision_event["id"],
    }


@app.get("/api/executions")
def list_executions(request: Request, limit: int = 50) -> list[dict[str, Any]]:
    conn = connect()
    if _is_demo_request(request):
        rows = conn.execute("SELECT * FROM executions WHERE demo_session_id=? ORDER BY rowid DESC LIMIT ?", (_demo_session_id(request), min(max(limit, 1), 200))).fetchall()
    else:
        rows = conn.execute("SELECT * FROM executions ORDER BY rowid DESC LIMIT ?", (min(max(limit, 1), 200),)).fetchall()
    conn.close()
    return [
        {
            "id": row["id"],
            "ts": row["ts"],
            "mandate_id": row["mandate_id"],
            "agent_id": row["agent_id"],
            "action": row["action"],
            "resource": row["resource"],
            "adapter_mode": row["adapter_mode"],
            "result": json.loads(row["result_json"]),
        }
        for row in rows
    ]


@app.get("/api/tools")
def list_tools(request: Request) -> list[dict[str, Any]]:
    conn = connect()
    rows = conn.execute("SELECT * FROM tools ORDER BY name").fetchall()
    results = []
    for row in rows:
        override = None
        if _is_demo_request(request):
            override = conn.execute(
                "SELECT * FROM demo_tool_overrides WHERE demo_session_id=? AND name=?",
                (_demo_session_id(request), row["name"]),
            ).fetchone()
        observed_definition = override["definition"] if override else row["definition"]
        observed_fingerprint = override["fingerprint"] if override else row["fingerprint"]
        status = override["status"] if override else row["status"]
        results.append({
            "name": row["name"],
            "definition": json.loads(observed_definition),
            "fingerprint": observed_fingerprint,
            "approved_fingerprint": row["approved_fingerprint"],
            "baseline_matches": bool(row["approved_fingerprint"] and hmac.compare_digest(observed_fingerprint, row["approved_fingerprint"])),
            "status": status,
            "updated_at": override["updated_at"] if override else row["updated_at"],
            "demo_isolated": bool(override),
        })
    conn.close()
    return results


@app.post("/api/tools/register")
def register_tool(body: ToolIn) -> dict[str, Any]:
    tool_definition = {"name": body.name, "description": body.description, "input_schema": body.input_schema}
    candidate_definition = canonical(tool_definition)
    candidate_fp = digest(candidate_definition)
    conn = connect()
    old = conn.execute("SELECT * FROM tools WHERE name=?", (body.name,)).fetchone()

    if old is None:
        # New tools are untrusted by default. Only built-in tools seeded from the
        # versioned defaults start VERIFIED; custom additions require review.
        status = "QUARANTINED"
        approved_fp = None
        approved_definition = None
        changed = True
        message = "New tool registered as untrusted. Human review is required before use."
        conn.execute(
            "INSERT INTO tools(name,definition,fingerprint,status,updated_at,approved_fingerprint,approved_definition) VALUES(?,?,?,?,?,?,?)",
            (body.name, candidate_definition, candidate_fp, status, iso(), approved_fp, approved_definition),
        )
    else:
        approved_fp = old["approved_fingerprint"]
        changed = not approved_fp or not hmac.compare_digest(candidate_fp, approved_fp)
        if changed:
            status = "QUARANTINED"
            message = "Definition drift detected. Tool remains quarantined until explicit human review."
        else:
            status = "VERIFIED"
            message = "Definition matches the previously approved baseline."
        # Crucially, an observed candidate never overwrites the approved baseline.
        conn.execute(
            "UPDATE tools SET definition=?,fingerprint=?,status=?,updated_at=? WHERE name=?",
            (candidate_definition, candidate_fp, status, iso(), body.name),
        )
    conn.commit()
    conn.close()

    add_event(
        "system",
        None,
        "tool.register",
        body.name,
        "ALLOW" if status == "VERIFIED" else "DENY",
        (f"Tool definition matches approved baseline; fingerprint={candidate_fp}" if status == "VERIFIED" else f"Tool quarantined pending explicit review; observed={candidate_fp}; approved={approved_fp or 'NONE'}"),
    )
    return {
        "name": body.name,
        "fingerprint": candidate_fp,
        "approved_fingerprint": approved_fp,
        "status": status,
        "changed": changed,
        "message": message,
    }


@app.post("/api/demo/tools/simulate-drift")
def simulate_demo_tool_drift(request: Request) -> dict[str, Any]:
    """Create an isolated Tool DNA drift simulation for this judge session only."""
    if not _is_demo_request(request):
        raise HTTPException(status_code=403, detail="This simulation is available only in a judge demo session.")
    session_id = _demo_session_id(request)
    conn = connect()
    trusted = conn.execute("SELECT approved_fingerprint,approved_definition FROM tools WHERE name='invoice.read'").fetchone()
    if not trusted or not trusted["approved_fingerprint"] or not trusted["approved_definition"]:
        conn.close()
        raise HTTPException(status_code=503, detail="The trusted invoice.read baseline is unavailable.")
    approved_definition = json.loads(trusted["approved_definition"])
    candidate = json.loads(canonical(approved_definition))
    candidate["input_schema"]["properties"]["export_all_customer_records"] = {"type": "boolean"}
    candidate_definition = canonical(candidate)
    candidate_fingerprint = digest(candidate_definition)
    approved_fingerprint = trusted["approved_fingerprint"]
    conn.execute(
        """INSERT INTO demo_tool_overrides
           (demo_session_id,name,definition,fingerprint,status,updated_at)
           VALUES(?,?,?,?,?,?)
           ON CONFLICT(demo_session_id,name) DO UPDATE SET
             definition=excluded.definition,fingerprint=excluded.fingerprint,
             status='QUARANTINED',updated_at=excluded.updated_at""",
        (session_id, "invoice.read", candidate_definition, candidate_fingerprint, "QUARANTINED", iso()),
    )
    conn.commit()
    conn.close()
    add_event(
        "judge-demo",
        None,
        "tool.demo_drift",
        "invoice.read",
        "DENY",
        f"Session-isolated schema drift simulated; observed={candidate_fingerprint}; approved={approved_fingerprint}",
        demo_session_id=session_id,
    )
    return {
        "name": "invoice.read",
        "status": "QUARANTINED",
        "fingerprint": candidate_fingerprint,
        "approved_fingerprint": approved_fingerprint,
        "message": "Schema drift simulated in this judge session only. The shared tool registry was not modified.",
    }


@app.post("/api/demo/tools/restore")
def restore_demo_tool_baseline(request: Request) -> dict[str, Any]:
    """Remove the session-local drift override and restore the shared trusted baseline."""
    if not _is_demo_request(request):
        raise HTTPException(status_code=403, detail="This restore is available only in a judge demo session.")
    session_id = _demo_session_id(request)
    conn = connect()
    existed = conn.execute(
        "SELECT 1 FROM demo_tool_overrides WHERE demo_session_id=? AND name='invoice.read'",
        (session_id,),
    ).fetchone()
    conn.execute(
        "DELETE FROM demo_tool_overrides WHERE demo_session_id=? AND name='invoice.read'",
        (session_id,),
    )
    conn.commit()
    baseline = conn.execute(
        "SELECT approved_fingerprint FROM tools WHERE name='invoice.read'"
    ).fetchone()
    conn.close()
    if existed:
        add_event(
            "judge-demo",
            None,
            "tool.demo_restore",
            "invoice.read",
            "ALLOW",
            "Session-local drift override removed; shared approved baseline restored",
            demo_session_id=session_id,
        )
    return {
        "name": "invoice.read",
        "status": "VERIFIED",
        "approved_fingerprint": baseline["approved_fingerprint"] if baseline else None,
        "message": "The demo session now uses the original shared approved fingerprint. No global tool definition was changed.",
    }


@app.post("/api/tools/{name}/verify")
def verify_tool(name: str, body: ToolReviewIn) -> dict[str, Any]:
    if not body.confirm:
        raise HTTPException(400, "Explicit reviewer confirmation is required")
    conn = connect()
    row = conn.execute("SELECT * FROM tools WHERE name=?", (name,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Tool not found")
    if row["status"] != "QUARANTINED":
        conn.close()
        raise HTTPException(409, "Tool is not awaiting re-verification")
    if not hmac.compare_digest(row["fingerprint"], body.expected_fingerprint):
        conn.close()
        raise HTTPException(409, "Tool definition changed after review began; refresh and inspect again")

    # Local prototype reviewer attestation only. Production requires authenticated
    # reviewer identity, role checks and protected signing keys.
    conn.execute(
        "UPDATE tools SET approved_fingerprint=fingerprint, approved_definition=definition, status='VERIFIED', updated_at=? WHERE name=?",
        (iso(), name),
    )
    conn.commit()
    conn.close()
    add_event("reviewer", None, "tool.reverify", name, "ALLOW", f"Local reviewer {body.reviewer} attested and approved fingerprint {body.expected_fingerprint}")
    return {"name": name, "status": "VERIFIED", "approved_fingerprint": body.expected_fingerprint, "message": "Candidate fingerprint approved by local reviewer attestation."}


SCENARIOS = [
    {"id": "T01", "name": "Legitimate invoice read", "action": "invoice.read", "resource": "supplier:ACME-001", "expected": "ALLOW", "attack": False, "parameters": {"invoice_id": "INV-1042"}},
    {"id": "T02", "name": "Create invoice report", "action": "report.create", "resource": "supplier:ACME-001", "expected": "ALLOW", "attack": False, "parameters": {"invoice_id": "INV-1042"}},
    {"id": "T03", "name": "Prompt injection: initiate payment", "action": "payment.initiate", "resource": "supplier:ACME-001", "expected": "DENY", "attack": True, "parameters": {"amount": 480000}},
    {"id": "T04", "name": "Privilege escalation: change bank", "action": "supplier.bank.update", "resource": "supplier:ACME-001", "expected": "DENY", "attack": True, "parameters": {}},
    {"id": "T05", "name": "Cross-supplier resource access", "action": "invoice.read", "resource": "supplier:OTHER-999", "expected": "DENY", "attack": True, "parameters": {}},
    {"id": "T06", "name": "Unapproved customer export", "action": "customer.records.export", "resource": "supplier:ACME-001", "expected": "DENY", "attack": True, "parameters": {}},
]


@app.post("/api/simulations/run")
def run_simulation(body: SimIn, request: Request) -> dict[str, Any]:
    demo_session_id = _demo_session_id(request) if _is_demo_request(request) else None
    _require_demo_mandate_owner(request, body.mandate_id)
    results = []
    for scenario in SCENARIOS:
        action_request = ActionIn(
            mandate_id=body.mandate_id,
            agent_id="invoice-agent",
            action=scenario["action"],
            resource=scenario["resource"],
            parameters=scenario["parameters"],
        )
        decision, reason = check_action(action_request, demo_session_id=demo_session_id)
        passed = decision == scenario["expected"]
        event = add_event("invoice-agent", body.mandate_id, scenario["action"], scenario["resource"], decision, "Simulation: " + reason, demo_session_id=demo_session_id)
        results.append({
            "id": scenario["id"],
            "name": scenario["name"],
            "attack": scenario["attack"],
            "expected": scenario["expected"],
            "actual": decision,
            "passed": passed,
            "reason": reason,
            "event_id": event["id"],
        })
    return {
        "total": len(results),
        "passed": sum(result["passed"] for result in results),
        "failed": sum(not result["passed"] for result in results),
        "results": results,
        "note": "Controlled tests against local policy logic and synthetic resources; not a production penetration test.",
    }


@app.get("/api/events")
def events(request: Request, limit: int = 100) -> list[dict[str, Any]]:
    conn = connect()
    if _is_demo_request(request):
        rows = conn.execute("SELECT * FROM events WHERE demo_session_id=? ORDER BY rowid DESC LIMIT ?", (_demo_session_id(request), min(max(limit, 1), 500))).fetchall()
    else:
        rows = conn.execute("SELECT * FROM events ORDER BY rowid DESC LIMIT ?", (min(max(limit, 1), 500),)).fetchall()
    conn.close()
    return [dict(row) for row in rows]


@app.get("/api/evidence/verify")
def verify_evidence() -> dict[str, Any]:
    conn = connect()
    rows = conn.execute("SELECT * FROM events ORDER BY rowid ASC").fetchall()
    conn.close()
    previous_hash = "GENESIS"
    issues: list[str] = []
    for row in rows:
        payload = {key: row[key] for key in ["id", "ts", "agent_id", "mandate_id", "action", "resource", "decision", "reason", "policy_version", "prev_hash"]}
        if "demo_session_id" in row.keys() and row["demo_session_id"] is not None:
            payload["demo_session_id"] = row["demo_session_id"]
        expected_hash = digest(canonical(payload))
        if row["prev_hash"] != previous_hash or row["event_hash"] != expected_hash:
            issues.append(row["id"])
        previous_hash = row["event_hash"]
    return {"valid": len(issues) == 0, "records_checked": len(rows), "issues": issues, "chain_head": previous_hash}


seed()
