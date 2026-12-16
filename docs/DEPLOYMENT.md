# MandateMesh public demo deployment (v1.3)

This deployment provides a public, one-click judge experience backed by short-lived, restricted synthetic-demo sessions. It is a controlled hackathon demonstration, **not production identity management**.

## Judge access in v1.3

1. A judge opens the public console at `https://mandatemesh-console.onrender.com/`.
2. The judge clicks **Enter Judge Demo**. The frontend calls the public `POST /api/demo/session` endpoint.
3. The API issues a cryptographically random bearer token for a 30-minute session. Only an HMAC-SHA256 token fingerprint is stored in SQLite; the raw token is returned to that browser session and is not the master API token.
4. The judge token is restricted by a backend method/path allowlist and synthetic invoice workflow rules. It cannot use administrator-only endpoints or access another judge session's mandates, events, executions, or Tool DNA override.
5. The judge can simulate invoice-tool schema drift and restore the trusted baseline through session-local Tool DNA overrides. These actions do not modify the shared approved tool registry.
6. After expiry, the judge returns to the access gate and can click **Enter Judge Demo** to create a new session.

**Never share `MANDATEMESH_API_TOKEN` with judges.** It is the administrator/master API credential and must remain on the server. Do not put it in frontend environment variables, source code, README files, screenshots, or the demo video.

## Deploy from GitHub

1. Ensure `render.yaml` is committed to the repository root and pushed to `main`.
2. In Render, choose **New → Blueprint** and connect `Mithran-Mirarem/MandateMesh`, branch `main`, blueprint file `render.yaml`.
3. Review the two services: `mandatemesh-api` and `mandatemesh-console`.
4. The Blueprint generates `MANDATEMESH_SECRET` and `MANDATEMESH_API_TOKEN`. Keep both values private. The public judge session endpoint does not require either value from the browser.
5. Verify the API's `MANDATEMESH_DEMO_MODE` is set to `true`. The API allowed-origin setting should contain the exact frontend origin (scheme + host, no trailing slash). If Render assigns a different static-site hostname, update `MANDATEMESH_ALLOWED_ORIGINS` and redeploy the API. Update the frontend `VITE_API_URL` if the API hostname differs.
6. Wait until both deploys are live. Check `https://mandatemesh-api.onrender.com/api/health` and open `https://mandatemesh-console.onrender.com/`.
7. Test the judge flow from a private/incognito browser: click **Enter Judge Demo**, create a mandate, approve it, run the synthetic scenarios, simulate Tool DNA drift, restore the trusted baseline, and verify the evidence chain.
8. Do not paste the master API token into Unstop or send it to judges. The only link needed for the judge-facing application is the public console URL.

## Local development

```powershell
# Backend terminal
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Frontend terminal
cd frontend
npm ci
npm run dev
```

For ordinary local development, leave `MANDATEMESH_API_TOKEN` unset so the backend uses its local-development access mode. To test administrator-token protection, set a local-only token in the backend shell and configure the frontend access header deliberately; never reuse the Render master token for local testing.

## Important free-tier persistence limitation

The Blueprint uses a Render Free web service and SQLite. Render Free has an ephemeral filesystem: SQLite data can be lost on restart, redeploy, or spin-down. Free web services may also sleep after inactivity and take time to wake. Treat the public instance as a resettable synthetic judge demo; do not claim durable audit retention. A persistent production deployment requires durable database storage, backups, managed key storage, access controls, and appropriate operational monitoring.

## Security limitations to disclose

- The judge session is short-lived, rate-limited, and restricted, but it is not a production identity provider and does not establish a real judge identity.
- The master API token remains an administrator credential and must not be shared with judges or exposed in browser code.
- The judge workflow uses synthetic invoice data and predefined actions/resources only. No live payments, banking APIs, supplier systems, or external agent tools are connected.
- Demo Tool DNA drift is a per-session overlay; it does not change the shared approved tool registry.
- SQLite on Render Free is ephemeral; session, evidence, and demo data can be lost after service restart/redeploy or spin-down.
- The hash-linked evidence chain is tamper-evident within the running database, but it is not externally anchored or immutable against a host/database administrator.
- This is a controlled hackathon prototype, not a production security product or a substitute for independent penetration testing.

See [JUDGE_DEMO_MODE_v1.3.md](JUDGE_DEMO_MODE_v1.3.md) for the route allowlist and session isolation details.
