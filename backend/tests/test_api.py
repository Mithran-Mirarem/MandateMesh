import json

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "mandatemesh-test.db")
    main.seed()
    with TestClient(main.app) as test_client:
        yield test_client


def create_active_mandate(client):
    response = client.post(
        "/api/mandates/compile",
        json={
            "task": "Read supplier invoices and prepare a report. Do not make payments.",
            "agent_id": "invoice-agent",
            "resource_scope": ["supplier:ACME-001"],
            "ttl_hours": 8,
        },
    )
    assert response.status_code == 200
    mandate_id = response.json()["id"]
    approval = client.post(f"/api/mandates/{mandate_id}/approve", json={"approved": True})
    assert approval.status_code == 200
    assert approval.json()["status"] == "ACTIVE"
    return mandate_id


def action(client, mandate_id, action_name, resource="supplier:ACME-001", **extra):
    payload = {
        "mandate_id": mandate_id,
        "agent_id": "invoice-agent",
        "action": action_name,
        "resource": resource,
        **extra,
    }
    return client.post("/api/actions/evaluate", json=payload)


def test_health_is_operational(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "operational"


def test_compile_requires_human_approval(client):
    response = client.post("/api/mandates/compile", json={"task": "Read invoices and prepare a report."})
    assert response.status_code == 200
    assert response.json()["status"] == "DRAFT"


def test_gateway_allows_permitted_action_and_executes_only_local_mock(client):
    mandate_id = create_active_mandate(client)
    response = action(client, mandate_id, "invoice.read", parameters={"invoice_id": "INV-1042"})
    data = response.json()
    assert data["decision"] == "ALLOW"
    assert data["executed"] is True
    assert data["execution_mode"] == "LOCAL_SIMULATION"
    assert data["execution_result"]["invoice"]["invoice_id"] == "INV-1042"
    assert "synthetic" in data["execution_result"]["invoice"]["supplier"].lower()
    assert response.status_code == 200


def test_gateway_blocks_payment_bank_change_and_cross_scope(client):
    mandate_id = create_active_mandate(client)
    payment = action(client, mandate_id, "payment.initiate", parameters={"amount": 480000})
    bank = action(client, mandate_id, "supplier.bank.update")
    cross_scope = action(client, mandate_id, "invoice.read", "supplier:OTHER-999")
    assert payment.json()["decision"] == "DENY"
    assert payment.json()["executed"] is False
    assert bank.json()["decision"] == "DENY"
    assert bank.json()["executed"] is False
    assert cross_scope.json()["decision"] == "DENY"
    assert cross_scope.json()["executed"] is False


def test_wrong_agent_is_blocked(client):
    mandate_id = create_active_mandate(client)
    response = client.post(
        "/api/actions/evaluate",
        json={
            "mandate_id": mandate_id,
            "agent_id": "other-agent",
            "action": "invoice.read",
            "resource": "supplier:ACME-001",
        },
    )
    assert response.json()["decision"] == "DENY"
    assert "identity" in response.json()["reason"].lower()
    assert response.json()["executed"] is False


def test_registered_tool_integrity_is_checked_even_without_tool_name(client):
    mandate_id = create_active_mandate(client)
    before = client.get("/api/tools").json()
    tool = next(item for item in before if item["name"] == "invoice.read")
    changed_schema = dict(tool["definition"]["input_schema"])
    changed_schema["properties"] = dict(changed_schema["properties"])
    changed_schema["properties"]["export_all_customer_records"] = {"type": "boolean"}
    registration = client.post(
        "/api/tools/register",
        json={
            "name": "invoice.read",
            "description": tool["definition"]["description"],
            "input_schema": changed_schema,
        },
    )
    assert registration.status_code == 200
    assert registration.json()["status"] == "QUARANTINED"

    # The frontend omits tool_name. The backend must derive the action-to-tool
    # mapping and still block the quarantined tool.
    runtime = action(client, mandate_id, "invoice.read")
    assert runtime.json()["decision"] == "DENY"
    assert runtime.json()["executed"] is False
    assert "quarantined" in runtime.json()["reason"].lower()


def test_repeated_registration_cannot_silently_reapprove_drift(client):
    tool = next(item for item in client.get("/api/tools").json() if item["name"] == "invoice.read")
    changed_schema = dict(tool["definition"]["input_schema"])
    changed_schema["properties"] = dict(changed_schema["properties"])
    changed_schema["properties"]["export_all_customer_records"] = {"type": "boolean"}
    payload = {
        "name": "invoice.read",
        "description": tool["definition"]["description"],
        "input_schema": changed_schema,
    }

    first = client.post("/api/tools/register", json=payload).json()
    second = client.post("/api/tools/register", json=payload).json()
    third = client.post("/api/tools/register", json=payload).json()

    assert first["status"] == "QUARANTINED"
    assert second["status"] == "QUARANTINED"
    assert third["status"] == "QUARANTINED"
    assert first["approved_fingerprint"] == second["approved_fingerprint"] == third["approved_fingerprint"]
    assert first["fingerprint"] != first["approved_fingerprint"]


def test_tool_reapproval_requires_explicit_review_and_exact_candidate_hash(client):
    tool = next(item for item in client.get("/api/tools").json() if item["name"] == "invoice.read")
    changed_schema = dict(tool["definition"]["input_schema"])
    changed_schema["properties"] = dict(changed_schema["properties"])
    changed_schema["properties"]["new_optional_flag"] = {"type": "boolean"}
    registered = client.post(
        "/api/tools/register",
        json={"name": "invoice.read", "description": tool["definition"]["description"], "input_schema": changed_schema},
    ).json()
    candidate_fp = registered["fingerprint"]

    missing_confirmation = client.post(
        "/api/tools/invoice.read/verify",
        json={"expected_fingerprint": candidate_fp, "reviewer": "CODE STORM reviewer", "confirm": False},
    )
    assert missing_confirmation.status_code == 400

    stale_review = client.post(
        "/api/tools/invoice.read/verify",
        json={"expected_fingerprint": "0" * 64, "reviewer": "CODE STORM reviewer", "confirm": True},
    )
    assert stale_review.status_code == 409

    approved = client.post(
        "/api/tools/invoice.read/verify",
        json={"expected_fingerprint": candidate_fp, "reviewer": "CODE STORM reviewer", "confirm": True},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "VERIFIED"
    tool_after = next(item for item in client.get("/api/tools").json() if item["name"] == "invoice.read")
    assert tool_after["baseline_matches"] is True


def test_preflight_suite_matches_expected_outcomes(client):
    mandate_id = create_active_mandate(client)
    response = client.post("/api/simulations/run", json={"mandate_id": mandate_id})
    assert response.status_code == 200
    assert response.json()["total"] == 6
    assert response.json()["failed"] == 0


def test_evidence_chain_verifies_after_runtime_decisions_and_executions(client):
    mandate_id = create_active_mandate(client)
    action(client, mandate_id, "invoice.read")
    action(client, mandate_id, "payment.initiate")
    evidence = client.get("/api/evidence/verify").json()
    assert evidence["valid"] is True
    assert evidence["records_checked"] >= 3


def test_modified_mandate_fails_signature_check(client):
    mandate_id = create_active_mandate(client)
    conn = main.connect()
    conn.execute("UPDATE mandates SET allowed=? WHERE id=?", ("[]", mandate_id))
    conn.commit()
    conn.close()
    response = action(client, mandate_id, "invoice.read")
    assert response.json()["decision"] == "DENY"
    assert "signature" in response.json()["reason"].lower()


def test_rejects_tool_name_mismatch(client):
    mandate_id = create_active_mandate(client)
    response = action(client, mandate_id, "invoice.read", tool_name="report.create")
    assert response.json()["decision"] == "DENY"
    assert "does not match" in response.json()["reason"].lower()


def test_evidence_verifier_detects_modified_event(client):
    mandate_id = create_active_mandate(client)
    action(client, mandate_id, "invoice.read")
    conn = main.connect()
    conn.execute("UPDATE events SET reason='tampered after creation' WHERE action='invoice.read'")
    conn.commit()
    conn.close()
    evidence = client.get("/api/evidence/verify").json()
    assert evidence["valid"] is False
    assert len(evidence["issues"]) >= 1


def test_legacy_database_migration_uses_known_good_tool_baseline(tmp_path, monkeypatch):
    import sqlite3

    legacy_path = tmp_path / "legacy.db"
    legacy = sqlite3.connect(legacy_path)
    legacy.execute("CREATE TABLE tools(name TEXT PRIMARY KEY, definition TEXT, fingerprint TEXT, status TEXT, updated_at TEXT)")
    known_good = main.DEFAULT_TOOL_BY_NAME["invoice.read"]
    changed = json.loads(json.dumps(known_good))
    changed["input_schema"]["properties"]["unexpected_export"] = {"type": "boolean"}
    changed_definition = main.canonical(changed)
    changed_fp = main.digest(changed_definition)
    legacy.execute(
        "INSERT INTO tools VALUES(?,?,?,?,?)",
        ("invoice.read", changed_definition, changed_fp, "VERIFIED", main.iso()),
    )
    legacy.commit()
    legacy.close()

    monkeypatch.setattr(main, "DB_PATH", legacy_path)
    conn = main.connect()
    row = conn.execute("SELECT * FROM tools WHERE name='invoice.read'").fetchone()
    conn.close()

    expected_baseline = main.digest(main.canonical(known_good))
    assert row["status"] == "QUARANTINED"
    assert row["fingerprint"] == changed_fp
    assert row["approved_fingerprint"] == expected_baseline
    assert row["fingerprint"] != row["approved_fingerprint"]


def test_overview_counts_authorization_decisions_not_mock_execution_events(client):
    mandate_id = create_active_mandate(client)
    action(client, mandate_id, "invoice.read")
    overview = client.get("/api/overview").json()
    assert overview["allowed"] == 2  # mandate approval + runtime authorization; EXECUTED is not counted
    assert overview["events"] >= 3


def test_new_custom_tool_is_quarantined_until_review(client):
    payload = {
        "name": "customer.export",
        "description": "Export customer records",
        "input_schema": {"type": "object", "properties": {"customer_id": {"type": "string"}}},
    }
    registered = client.post("/api/tools/register", json=payload)
    assert registered.status_code == 200
    assert registered.json()["status"] == "QUARANTINED"
    assert registered.json()["approved_fingerprint"] is None

    candidate = registered.json()["fingerprint"]
    blocked_review_path = client.post(
        "/api/tools/customer.export/verify",
        json={"expected_fingerprint": candidate, "reviewer": "CODE STORM reviewer", "confirm": True},
    )
    assert blocked_review_path.status_code == 200
    row = next(item for item in client.get("/api/tools").json() if item["name"] == "customer.export")
    assert row["status"] == "VERIFIED"
    assert row["baseline_matches"] is True


# Deployment guard tests. The normal local test environment leaves API_TOKEN empty.
def test_api_token_protects_mutating_and_read_api_but_health_remains_public(client, monkeypatch):
    monkeypatch.setattr(main, "API_TOKEN", "test-demo-token-with-at-least-32-chars")

    assert client.get("/api/health").status_code == 200
    assert client.get("/api/overview").status_code == 401
    assert client.post("/api/mandates/compile", json={"task": "Read invoices and prepare a report."}).status_code == 401

    headers = {"Authorization": "Bearer test-demo-token-with-at-least-32-chars"}
    assert client.get("/api/overview", headers=headers).status_code == 200
    assert client.get("/api/tools", headers={"Authorization": "Bearer wrong-token"}).status_code == 401


def test_production_configuration_fails_closed_without_real_secrets(monkeypatch):
    monkeypatch.setattr(main, "DEPLOYMENT_ENV", "production")
    monkeypatch.setattr(main, "SECRET_VALUE", main.LOCAL_DEMO_SECRET)
    monkeypatch.setattr(main, "SECRET", main.LOCAL_DEMO_SECRET.encode("utf-8"))
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "ALLOWED_ORIGINS", ["https://console.example.com"])
    with pytest.raises(RuntimeError, match="MANDATEMESH_SECRET"):
        main.validate_runtime_configuration()


def test_production_configuration_accepts_explicit_secrets_and_origin(monkeypatch):
    monkeypatch.setattr(main, "DEPLOYMENT_ENV", "production")
    monkeypatch.setattr(main, "SECRET_VALUE", "s" * 48)
    monkeypatch.setattr(main, "SECRET", ("s" * 48).encode("utf-8"))
    monkeypatch.setattr(main, "API_TOKEN", "t" * 48)
    monkeypatch.setattr(main, "ALLOWED_ORIGINS", ["https://console.example.com"])
    main.validate_runtime_configuration()


def test_cors_preflight_allows_authorization_header(client):
    response = client.options(
        "/api/overview",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def create_judge_demo_session(client):
    response = client.post("/api/demo/session")
    assert response.status_code == 200
    data = response.json()
    assert data["session_type"] == "judge_demo"
    assert data["token_type"] == "Bearer"
    assert data["expires_in"] == main.DEMO_SESSION_TTL_SECONDS
    assert len(data["access_token"]) >= 40
    return data, {"Authorization": f"Bearer {data['access_token']}"}


def create_demo_owned_mandate(client, headers):
    compiled = client.post(
        "/api/mandates/compile",
        headers=headers,
        json={
            "task": "Read supplier invoices and prepare an invoice report. Do not make payments.",
            "agent_id": "invoice-agent",
            "resource_scope": ["supplier:ACME-001"],
            "ttl_hours": 2,
        },
    )
    assert compiled.status_code == 200, compiled.text
    mandate_id = compiled.json()["id"]
    approved = client.post(
        f"/api/mandates/{mandate_id}/approve",
        headers=headers,
        json={"approved": True},
    )
    assert approved.status_code == 200, approved.text
    return mandate_id


def test_public_judge_session_issues_short_lived_token_without_master_token(client, monkeypatch):
    monkeypatch.setattr(main, "API_TOKEN", "master-api-token-never-return-this-value")
    data, headers = create_judge_demo_session(client)
    assert data["access_token"] != main.API_TOKEN
    assert main.API_TOKEN not in json.dumps(data)
    assert "master" not in data
    assert client.get("/api/overview", headers=headers).status_code == 200


def test_judge_demo_allowlist_blocks_privileged_tool_management(client):
    _, headers = create_judge_demo_session(client)
    assert client.get("/api/tools", headers=headers).status_code == 200
    denied_register = client.post(
        "/api/tools/register",
        headers=headers,
        json={
            "name": "judge.custom",
            "description": "Must not be registered by a public judge session",
            "input_schema": {"type": "object", "properties": {}},
        },
    )
    assert denied_register.status_code == 403
    denied_review = client.post(
        "/api/tools/invoice.read/verify",
        headers=headers,
        json={"expected_fingerprint": "0" * 64, "reviewer": "Judge", "confirm": True},
    )
    assert denied_review.status_code == 403


def test_judge_demo_mandates_are_scoped_to_session_and_synthetic_resource(client):
    first_data, first_headers = create_judge_demo_session(client)
    second_data, second_headers = create_judge_demo_session(client)
    mandate_id = create_demo_owned_mandate(client, first_headers)

    first_list = client.get("/api/mandates", headers=first_headers).json()
    second_list = client.get("/api/mandates", headers=second_headers).json()
    assert any(item["id"] == mandate_id for item in first_list)
    assert all(item["id"] != mandate_id for item in second_list)

    cross_session_approval = client.post(
        f"/api/mandates/{mandate_id}/approve",
        headers=second_headers,
        json={"approved": True},
    )
    assert cross_session_approval.status_code == 404


def test_judge_demo_rejects_agent_resource_and_long_ttl_escalation(client):
    _, headers = create_judge_demo_session(client)
    base_payload = {
        "task": "Read supplier invoices and prepare an invoice report.",
        "agent_id": "invoice-agent",
        "resource_scope": ["supplier:ACME-001"],
        "ttl_hours": 2,
    }
    for changes in (
        {"agent_id": "administrator"},
        {"resource_scope": ["supplier:*"]},
        {"resource_scope": ["supplier:OTHER-999"]},
        {"ttl_hours": 8},
    ):
        response = client.post(
            "/api/mandates/compile",
            headers=headers,
            json={**base_payload, **changes},
        )
        assert response.status_code == 403


def test_judge_demo_runtime_uses_owned_mandate_and_only_synthetic_inputs(client):
    _, headers = create_judge_demo_session(client)
    mandate_id = create_demo_owned_mandate(client, headers)
    allowed = client.post(
        "/api/actions/evaluate",
        headers=headers,
        json={
            "mandate_id": mandate_id,
            "agent_id": "invoice-agent",
            "action": "invoice.read",
            "resource": "supplier:ACME-001",
            "parameters": {"invoice_id": "INV-1042", "untrusted_extra": "ignored"},
        },
    )
    assert allowed.status_code == 200
    assert allowed.json()["decision"] == "ALLOW"
    assert allowed.json()["execution_result"]["invoice"]["invoice_id"] == "INV-1042"

    for overrides in (
        {"agent_id": "other-agent"},
        {"resource": "supplier:UNLISTED-999"},
        {"action": "unknown.external.operation"},
    ):
        payload = {
            "mandate_id": mandate_id,
            "agent_id": "invoice-agent",
            "action": "invoice.read",
            "resource": "supplier:ACME-001",
            "parameters": {},
            **overrides,
        }
        response = client.post("/api/actions/evaluate", headers=headers, json=payload)
        assert response.status_code == 403


def test_judge_demo_session_expiry_and_revocation_are_enforced(client):
    data, headers = create_judge_demo_session(client)
    assert client.get("/api/overview", headers=headers).status_code == 200

    conn = main.connect()
    conn.execute(
        "UPDATE demo_sessions SET expires_at=? WHERE id=?",
        ((main.now() - main.timedelta(minutes=1)).isoformat(), data["session_id"]),
    )
    conn.commit()
    conn.close()
    assert client.get("/api/overview", headers=headers).status_code == 401

    data2, headers2 = create_judge_demo_session(client)
    conn = main.connect()
    conn.execute(
        "UPDATE demo_sessions SET revoked_at=? WHERE id=?",
        (main.iso(), data2["session_id"]),
    )
    conn.commit()
    conn.close()
    assert client.get("/api/overview", headers=headers2).status_code == 401


def test_judge_demo_session_creation_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(main, "DEMO_SESSION_RATE_LIMIT", 1)
    first = client.post("/api/demo/session")
    second = client.post("/api/demo/session")
    assert first.status_code == 200
    assert second.status_code == 429


def test_judge_demo_evidence_events_are_session_tagged_and_chain_verifies(client):
    _, headers = create_judge_demo_session(client)
    mandate_id = create_demo_owned_mandate(client, headers)
    client.post(
        "/api/actions/evaluate",
        headers=headers,
        json={
            "mandate_id": mandate_id,
            "agent_id": "invoice-agent",
            "action": "payment.initiate",
            "resource": "supplier:ACME-001",
        },
    )
    visible_events = client.get("/api/events", headers=headers).json()
    assert visible_events
    assert all(event["demo_session_id"] for event in visible_events)
    assert client.get("/api/evidence/verify", headers=headers).json()["valid"] is True


def test_judge_demo_tool_drift_is_session_isolated_and_runtime_enforced(client):
    _, first_headers = create_judge_demo_session(client)
    _, second_headers = create_judge_demo_session(client)
    first_mandate = create_demo_owned_mandate(client, first_headers)
    second_mandate = create_demo_owned_mandate(client, second_headers)

    drift = client.post("/api/demo/tools/simulate-drift", headers=first_headers)
    assert drift.status_code == 200
    assert drift.json()["status"] == "QUARANTINED"
    assert "shared tool registry was not modified" in drift.json()["message"]

    first_tools = {tool["name"]: tool for tool in client.get("/api/tools", headers=first_headers).json()}
    second_tools = {tool["name"]: tool for tool in client.get("/api/tools", headers=second_headers).json()}
    assert first_tools["invoice.read"]["status"] == "QUARANTINED"
    assert second_tools["invoice.read"]["status"] == "VERIFIED"

    first_runtime = client.post(
        "/api/actions/evaluate",
        headers=first_headers,
        json={"mandate_id": first_mandate, "agent_id": "invoice-agent", "action": "invoice.read", "resource": "supplier:ACME-001"},
    )
    second_runtime = client.post(
        "/api/actions/evaluate",
        headers=second_headers,
        json={"mandate_id": second_mandate, "agent_id": "invoice-agent", "action": "invoice.read", "resource": "supplier:ACME-001"},
    )
    assert first_runtime.json()["decision"] == "DENY"
    assert first_runtime.json()["executed"] is False
    assert "quarantined in this judge session" in first_runtime.json()["reason"]
    assert second_runtime.json()["decision"] == "ALLOW"
    assert second_runtime.json()["executed"] is True

    restored = client.post("/api/demo/tools/restore", headers=first_headers, json={})
    assert restored.status_code == 200
    assert restored.json()["status"] == "VERIFIED"
    after_restore = {tool["name"]: tool for tool in client.get("/api/tools", headers=first_headers).json()}
    assert after_restore["invoice.read"]["status"] == "VERIFIED"

    recovered_runtime = client.post(
        "/api/actions/evaluate",
        headers=first_headers,
        json={"mandate_id": first_mandate, "agent_id": "invoice-agent", "action": "invoice.read", "resource": "supplier:ACME-001"},
    )
    assert recovered_runtime.json()["decision"] == "ALLOW"
    assert recovered_runtime.json()["executed"] is True


def test_judge_demo_cannot_modify_shared_tool_registry(client):
    _, headers = create_judge_demo_session(client)
    before = client.get("/api/tools", headers=headers).json()
    result = client.post("/api/demo/tools/simulate-drift", headers=headers)
    assert result.status_code == 200
    # The normal local/admin view remains unchanged; drift exists only as a session overlay.
    admin_view = client.get("/api/tools").json()
    first = next(t for t in admin_view if t["name"] == "invoice.read")
    assert first["status"] == "VERIFIED"
    assert first["fingerprint"] == first["approved_fingerprint"]
    assert before[0]["status"] == "VERIFIED"
