# CODE STORM — 5-minute MandateMesh demonstration

**0:00–0:25 | Problem**  
“An AI agent can be useful and still be dangerous when hostile content tricks it into using a legitimate tool for an unauthorized purpose. MandateMesh checks authority at the action boundary, not just the prompt.”

**0:25–1:10 | Mandate Studio**  
Enter: “Read supplier invoices, extract amounts and prepare a report. Do not change bank details or make payments.” Compile. Explain that the compiler creates a DRAFT and that the human must approve it. Show allowed and denied actions, then approve and sign.

**1:10–2:00 | Red Team Lab**  
Run all six tests. Explain the legitimate read/report cases and malicious payment, bank-change, cross-supplier and export attempts. Point out the expected-vs-actual result and the evidence event created for each test.

**2:00–2:45 | Runtime Gateway**  
Evaluate “Read invoice” and show ALLOW. Evaluate “Initiate payment” and show DENY. Explain that the local prototype makes the decision before the simulated adapter; no payment is executed.

**2:45–3:35 | Tool DNA**  
Simulate schema drift. Show the invoice tool move to QUARANTINED. Explain that a changed hash indicates drift, not necessarily malicious intent. Re-verify only after human review.

**3:35–4:25 | Evidence Vault**  
Open the evidence list and click “Verify evidence chain.” Explain the previous-hash link and the chain integrity check.

**4:25–5:00 | Close**  
“MandateMesh makes agent authority explicit, testable and auditable. AI can help propose a policy, but deterministic code enforces it. This prototype is our reference implementation using synthetic data; production use would require hardened identity, key management and enforced tool isolation.”
