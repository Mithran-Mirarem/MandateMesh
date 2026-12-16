# MandateMesh public demo deployment (v1.2)

This configuration adds a shared demo bearer token, strict CORS origins, production startup checks, a browser-session access gate, and a Render Blueprint. It is a controlled hackathon demo, **not production identity management**. The shared token is not per-user authentication or role-based reviewer identity.

## Important free-tier persistence limitation

The Blueprint uses a Render Free web service and SQLite. Render Free services have an ephemeral filesystem: SQLite data is lost on redeploy, restart, or spin-down. Free web services also spin down after 15 minutes without traffic and can take about a minute to wake. This is acceptable only for a short synthetic judge demo that can be recreated from scratch. Do not claim durable audit retention. For persistent evidence, use a paid service with a persistent disk mounted at `/var/data` and set `MANDATEMESH_DB=/var/data/mandatemesh.db`, or migrate the app to a managed persistent database. Render Free web services cannot attach persistent disks; Render Free Postgres expires after 30 days.

Official notes: https://render.com/docs/free and https://render.com/docs/disks

## Deploy from GitHub

1. Ensure `render.yaml` is committed to the repository root and pushed to `main`.
2. In Render, choose **New → Blueprint** and connect `Mithran-Mirarem/MandateMesh`, branch `main`, blueprint file `render.yaml`.
3. Review the two services: `mandatemesh-api` and `mandatemesh-console`.
4. The Blueprint generates `MANDATEMESH_SECRET` and `MANDATEMESH_API_TOKEN`. Do not copy either value into Git, README, screenshots, video, or source code.
5. The API's allowed frontend origin is configured as `https://mandatemesh-console.onrender.com`. If Render assigns a different static-site hostname, update `MANDATEMESH_ALLOWED_ORIGINS` to that exact origin (scheme + host, no trailing slash) and redeploy the API. Update the frontend `VITE_API_URL` if the API hostname differs.
6. Wait until both deploys are live. Check `https://mandatemesh-api.onrender.com/api/health`. Health is public; all other `/api/*` routes require the bearer token.
7. In the Render API service Environment page, reveal/copy `MANDATEMESH_API_TOKEN` and share it with judges only through the hackathon's appropriate private access field/channel. The frontend prompts for this token and stores it only in the current browser tab's `sessionStorage`.
8. Open the static-site URL, enter the demo token, create a fresh mandate, approve it, and rerun the demo.

## Local development

Local mode remains open by default and uses localhost CORS origins. To test token protection locally, set `MANDATEMESH_API_TOKEN` in the backend shell and restart the API; the frontend will display the access gate. Do not set `MANDATEMESH_ENV=production` locally unless all production variables are present.

## Security limitations to disclose

- The shared demo bearer token gates API access but does not identify individual users or provide reviewer roles.
- The local reviewer label remains self-asserted; production reviewer authentication and RBAC are not implemented.
- SQLite on Render Free is ephemeral; the 51-event local test history will not be migrated or persist on the Free host.
- The application executes only deterministic synthetic invoice/report operations. No live payments, banking APIs, supplier systems, or external agent tools are connected.
- The hash-linked evidence chain detects modification/reordering within the current database, but it is not externally anchored or immutable against a host/database administrator.
- Keep this deployment limited to synthetic demo data and judge evaluation.


## Public Judge Demo Mode (v1.3)

Set `MANDATEMESH_DEMO_MODE=true` on the API service. The public console now obtains a short-lived restricted token by calling `POST /api/demo/session`; do not expose `MANDATEMESH_API_TOKEN` to browser code. The session endpoint is public by design and rate-limited. Demo tokens are restricted by middleware to the judge-demo route allowlist and synthetic invoice workflow. Review `docs/JUDGE_DEMO_MODE_v1.3.md` before sharing the public URL.
