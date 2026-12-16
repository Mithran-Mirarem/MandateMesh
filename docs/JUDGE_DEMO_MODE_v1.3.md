# Public Judge Demo Mode (v1.3)

## Judge experience

1. Open the public console.
2. Click **Enter Judge Demo**.
3. The browser calls `POST /api/demo/session` without credentials.
4. The API issues a random, opaque 256-bit bearer token with a 30-minute expiry.
5. Only the token fingerprint is stored in SQLite. The raw demo token is returned once to the requesting browser.
6. The browser stores the short-lived token in `sessionStorage` and uses it in the `Authorization: Bearer` header.

The master `MANDATEMESH_API_TOKEN` is never returned by this endpoint and is never bundled into frontend assets.

## Demo session restrictions

A judge-demo token is not an administrator token. It can:

- Read the dashboard, mandate register, tool registry, own event list, own executions and evidence-chain summary.
- Create synthetic mandates only for `invoice-agent`, resource `supplier:ACME-001`, and a maximum two-hour TTL.
- Approve only mandates created by the same demo session.
- Evaluate only the predefined synthetic actions and resources.
- Run the controlled six-scenario preflight suite against its own mandate.

A judge-demo token cannot:

- Modify the shared tool registry or re-approve Tool DNA fingerprints.
- Use the production Tool DNA registration/review endpoints.
- Read or approve another demo session's mandates.
- Use unlisted agents, resources or actions.
- Call the production master-token path.

The action adapter remains local and synthetic. No real financial API or production credentials are connected. Tool DNA drift is simulated through a per-session overlay, so one judge's quarantine test cannot alter the shared registry or affect another judge.

## Session controls

- Default lifetime: 30 minutes.
- Tokens are generated with Python's `secrets` module.
- Only HMAC-SHA256 token fingerprints are stored.
- Expired and revoked tokens are rejected by middleware.
- Session creation is rate-limited per client network (20 requests per 10-minute window by default).
- A demo token can be revoked by setting its `revoked_at` field in the `demo_sessions` table.
- Judge sessions are tagged on their mandates, events and executions.

## Deployment variables

Required in production:

- `MANDATEMESH_SECRET`: random secret of at least 32 characters.
- `MANDATEMESH_API_TOKEN`: separate random master API token of at least 32 characters.
- `MANDATEMESH_ALLOWED_ORIGINS`: exact HTTPS frontend origin.
- `MANDATEMESH_DEMO_MODE=true`: enables public judge session issuance.

Do not add either secret to Vite variables, HTML, GitHub or the demo video.

## Storage limitation

The current Render Free deployment uses SQLite on an ephemeral filesystem. Sessions and demo evidence may be lost after a service restart, redeploy or spin-down. A judge can click **Enter Judge Demo** again to obtain a new session. Durable cross-restart sessions and evidence require persistent storage or a managed database.

## Verification

Run:

```powershell
cd backend
python -m pytest -q
```

The tests cover session issuance, expiry, revocation, route allowlisting, per-session mandate ownership, synthetic-resource restrictions, runtime evaluation, and evidence-chain verification.

Then run:

```powershell
cd frontend
npm audit
npm run build
```
