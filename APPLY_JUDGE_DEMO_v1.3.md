# Apply MandateMesh v1.3 — Public Judge Demo Mode

This is a clean source package. It deliberately excludes `.git`, virtual environments, `node_modules`, local SQLite databases and secrets.

## 1. Back up your local database

Stop the backend and frontend with `Ctrl+C`, then from the MandateMesh project root run:

```powershell
if (Test-Path .\backend\mandatemesh.db) {
    Copy-Item .\backend\mandatemesh.db .\backend\mandatemesh-before-v1.3.db
}
```

## 2. Extract the ZIP into the existing project root

Extract all files directly into your existing `MandateMesh` folder and allow source files to be replaced.

Do not delete `.git`, `.venv`, `frontend/node_modules`, or your local database.

## 3. Verify the backend

```powershell
cd .\backend
.\.venv\Scripts\Activate.ps1
python -m pytest -q
```

Expected: **30 passed**.

## 4. Verify the frontend on Windows

```powershell
cd ..\frontend
npm ci
npm audit
npm run build
```

Expected: Vite 6.4.6, zero reported npm vulnerabilities and a successful production build.

## 5. Commit and push

From the project root:

```powershell
cd ..
git diff --check
git status
git add README.md backend frontend docs render.yaml APPLY_JUDGE_DEMO_v1.3.md
git diff --cached --check
git commit -m "feat: add restricted one-click public judge demo mode"
git push origin main
```

Render is configured for automatic deployments from `main`. Confirm both services deploy successfully.

## 6. Judge experience

Judges open the public console and click **Enter Judge Demo**. The API issues a 30-minute restricted token. It does not send the master API token to the browser.

The demo session supports synthetic mandate creation/approval, preflight simulations, safe runtime evaluation, Tool DNA drift simulation isolated to that judge session, and evidence inspection.

No real financial systems or production credentials are connected.

## Storage note

Render Free uses ephemeral local storage. Demo sessions and evidence records can be lost after restarts or redeployments. Judges can request a new session by clicking **Enter Judge Demo** again.
