# ActTrident AI Hackathon 2026 — MandateMesh 5-minute judge demo

**Recording target:** 4:45–5:00. Use the public console and a fresh judge session. Do not show secrets, environment-variable values, personal browser tabs, or private dashboards. All data in this prototype is synthetic.

## Before recording

- Open `https://mandatemesh-console.onrender.com/` in a private/incognito window.
- Confirm the **Enter Judge Demo** button is visible and click it.
- Start with a fresh session. The judge session expires after 30 minutes.
- Use the public demo flow only. Never enter or display `MANDATEMESH_API_TOKEN`.
- Close unrelated tabs and enable microphone capture if narrating.

## Timed walkthrough

**0:00–0:25 | Problem and product**  
“AI agents can be useful and still be dangerous when untrusted instructions manipulate them into using legitimate tools for unauthorized actions. MandateMesh makes task authority explicit and checks it at the tool-action boundary.”

**0:25–1:10 | Mandate Studio**  
Compile a task such as: “Read supplier invoices, extract amounts and prepare a report. Do not change bank details or make payments.” Show that the result begins as a `DRAFT`, explain the allowed and denied actions, then approve it as the human decision-maker.

**1:10–1:55 | Red Team Lab**  
Run the six curated scenarios. Highlight that legitimate invoice/report work is allowed, while payment initiation, bank-detail changes, cross-supplier access, and customer-record export are denied. Explain that this is a regression demonstration, not a claim of complete security proof.

**1:55–2:40 | Runtime Gateway**  
Evaluate a legitimate invoice-read action and show `ALLOW`. Evaluate an unauthorized payment action and show `DENY`. Emphasize that the authorization decision is made before the local synthetic adapter; no real payment or external tool call occurs.

**2:40–3:35 | Tool DNA**  
Use the judge-demo **Simulate drift** action. Show the invoice tool moving to `QUARANTINED` and explain that the observed fingerprint differs from the approved baseline. Then use **Restore trusted baseline**. Explain that the drift override is isolated to this judge session and does not mutate the shared approved tool registry.

**3:35–4:25 | Evidence Vault**  
Open the evidence list and run **Verify evidence chain**. Explain that the ledger links events using hashes and that the demo records authorization decisions and local synthetic execution receipts.

**4:25–5:00 | Close**  
“MandateMesh turns agent permissions into explicit, testable and auditable controls. AI may help propose work, but deterministic policy code decides whether an action is authorized. This is a synthetic-data hackathon prototype; production use would need hardened identity, key management, durable storage and independent security testing.”

## Recording checklist

- Keep the final video at or below five minutes.
- Show the public console URL briefly, but never show private Render environment settings or secrets.
- Keep text readable; avoid fast navigation and long idle waits.
- Make sure the video link is viewable by anyone with the link, or otherwise accessible to the hackathon judges.
- Add the video URL to the README or submission notes if Unstop has no separate video field.
