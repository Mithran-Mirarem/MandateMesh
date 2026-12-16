# MandateMesh System Architecture

## Trust boundaries

1. **Untrusted input boundary:** natural-language task descriptions and invoice/document content are data. They cannot mutate an approved mandate.
2. **Policy-authoring boundary:** the deterministic compiler proposes a permission set. The human owner approves the draft. Approval creates a signed, time-bound active mandate.
3. **Runtime enforcement boundary:** every protected request is evaluated against mandate status, agent identity, expiry, action allow/deny lists, resource scope and the action-mapped registered tool integrity status (mandatory for mapped tool actions).
4. **Tool integrity boundary:** registered tool definitions are canonicalized and fingerprinted using SHA-256. Drift places the candidate definition in quarantine until explicit review and re-approval.
5. **Evidence boundary:** each decision is stored with the previous event hash. The verification endpoint recomputes each event hash and checks sequence continuity.

## Decision sequence

```text
Request → Mandate exists? → Active? → Agent matches? → Not expired?
        → Action explicitly denied? → Action allowed?
        → Resource in scope? → Action-to-tool mapping → Tool is verified and candidate hash equals approved baseline?
        → Approval required? → Decision + evidence receipt → Local synthetic adapter only on ALLOW
```

Any failed authorization or tool-integrity check denies the action. A quarantined tool cannot be used through the normal UI request path because the backend derives its required tool from the requested action. Sensitive payment operations are not enabled by the invoice-report mandate.

## Data model

- `mandates`: task, agent, allowed and denied operations, resource scope, expiry, state and HMAC signature.
- `tools`: observed canonical tool definition and SHA-256 fingerprint, separately stored approved definition/fingerprint, quarantine status and update time.
- `executions`: safe local synthetic-adapter execution receipts; no external system calls.
- `events`: actor, mandate, action, resource, decision, reason, policy version, previous hash and current event hash.

## Pattern rationale

- API Gateway / Proxy: one protected action boundary.
- Chain of Responsibility: isolated sequential checks.
- Adapter: stable interface for future REST/MCP tool connectors.
- Strategy: operation-specific policy treatment.
- Policy-as-Code: structured, versionable and testable mandate rules.
- Event Sourcing (audit): ordered decision history.
- Fail-closed authorization: unknown or unverifiable states do not execute protected actions.

## Known prototype gaps

Production identity federation, asymmetric signatures and managed KMS, persistent tenant isolation, rate limiting, external audit anchoring, robust JSON Schema validation, and real connector adapters are future hardening work.

## v1.1 security corrections

- Tool registration compares every candidate against a distinct approved fingerprint; newly added custom tools start quarantined without an approved baseline. Re-submitting an already-quarantined candidate does not change its trusted baseline.
- Runtime checks derive the required built-in tool from the action; omitting `tool_name` cannot skip integrity enforcement. A supplied mismatching tool name is denied.
- Re-verification requires explicit confirmation and the exact current candidate fingerprint, preventing approval of a different candidate after review began. The reviewer label is only a local prototype attestation; production requires authenticated identity and authorization.
- `ALLOW` invokes a deterministic local synthetic adapter for invoice read, invoice extract and report creation. All returned results are synthetic; financial actions remain denied by the mandate.
