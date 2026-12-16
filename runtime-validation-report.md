# Runtime Validation Report

## Batch 2 defect-fix update

**Updated:** 2026-12-16

- The anomaly detector now uses at least 20 valid observations, same-UTC-hour median baselines for 48+ observations, median/MAD residual thresholds, and Isolation Forest as confirmation-only evidence. Isolation Forest is configured with 1% contamination and 200 estimators.
- Post-fix synthetic result: nominal 96-point dataset = 0 findings; same dataset with one energy spike and one CPU spike = 2 total findings (1 measured-whole-device energy, 1 CPU utilization), with no duplicate fingerprints.
- The previous strict anomaly xfail was replaced by passing nominal, spike, multiple-spike, constant, missing, small, CPU-only, and energy-only tests.
- Recommendation savings now calculate measured whole-device excess over a robust baseline; carbon is quantified only with a unique supplied factor. Estimated, CPU-package, and insufficient-data recommendations return null savings with documented reasons.
- Gemini remains server-only and opt-in. Mock tests cover sharing-disabled, missing key, timeout, and server-side key use. No real Gemini credential or successful provider request was used.
- The backend was restarted at PID 22360 and `/api/health` reports MongoDB/persistent storage. OpenAPI contains the new Batch 2 route groups.
- The actual project root is the current workspace and is a valid Git repository on `main` tracking `origin/main`. It was not initialized or rewritten.

**Generated:** 2026-12-16T23:46:28+05:30  
**Target:** `C:\Users\samar\OneDrive\Desktop\. CarbonTrace AI`

## Summary

| Step | Status | Exit code | Details |
|---|---|---:|---|
| Startup/readiness | PASS | 0 | Existing backend at `http://127.0.0.1:8000`; `/api/health` returned `200`, `storage=mongodb`, `persistent=true`. |
| Backend integration suite | FAIL | 0 | `pytest -q`: 40 passed, 1 strict expected failure, 0 ordinary failures. The xfail records a reproducible anomaly false-positive defect. |
| Dependency check | PASS | 0 | `python -m pip check`: no broken requirements. |
| Frontend lint | PASS WITH WARNINGS | 0 | `npm run lint` completed; 8 React warnings, no lint errors. |
| Frontend syntax/import check | PASS | 0 | Babel parsed 19 JS/JSX files; relative modules, installed packages, and imported Bootstrap icon names resolved. |
| Live API/Mongo smoke | PASS WITH DEFECT | 0 | Temporary tenant exercised investigations, recommendations, assistant, score, simulation, PDF, auth, tenant isolation, and Mongo read-back. |
| Browser E2E | UNVERIFIED | n/a | No Playwright package/config. React browser startup was not attempted because the workstation has a known Application Control block on Rollup's native binary. |

**Overall:** FAIL — the anomaly detector produces an unacceptable number of findings on nominal data; recommendation savings are not calculated; live Gemini and browser rendering remain unverified.

## Environment and test approach

- **Docker:** UNAVAILABLE — `docker` is not installed.
- **Node.js:** AVAILABLE — `v26.9.0`.
- **Playwright:** UNAVAILABLE — no Playwright package was present in `frontend/node_modules`.
- **Database:** MongoDB was reachable and the live health endpoint reported persistent storage. Real MongoDB persistence tests ran; no database reset was performed.
- **Test strategy:** No separate runtime-validation config or plan artifact was found. The user's requested Phase 5–7 checklist was used as the acceptance scope.
- **Browser tier:** Not run. No Vite start/build or Application Control bypass was attempted.

## Phase results

### Phase 5 — AI/ML investigations

**PASS:** Minimum-sample reporting, investigation persistence/history, review status updates, authentication, and organization scoping passed existing tests and the temporary-tenant live workflow.

**FAIL:** Nominal seasonal telemetry produces excessive Isolation Forest findings. On 96 synthetic 15-minute observations with realistic daily CPU, memory, and measured-energy variation and **no injected anomaly**, detection produced **134 findings**: 47 energy, 45 CPU, and 42 memory. Every finding was attributed to `isolation_forest`. A separate 96-row live test series with one injected energy spike produced 96 findings. This is recorded by the strict xfail in [test_phase5_qa.py](./backend/tests/test_phase5_qa.py). The current implementation uses `contamination="auto"` in [anomaly_detection.py](./backend/app/services/anomaly_detection.py); these results make investigation counts and downstream prioritization unreliable until calibrated and retested.

### Phase 6 — Recommendations and Gemini

- Recommendation generation, supporting evidence, status updates, and tenant scoping passed. The live smoke created 3 recommendations and successfully updated one.
- **Savings calculations are not implemented:** recommendation records deliberately return `null` for estimated energy and carbon savings. This avoids fabricated claims, but does not satisfy a requirement for quantified, evidence-based savings.
- Gemini's server-side key handling is structurally safer than client-side use: the key is read from backend settings and sent in the HTTPS `x-goog-api-key` header; it is not in frontend code. The key was **not configured**, and data sharing was **disabled**. The mocked transport test verifies the opt-in gate and header only; no real Gemini request was made.
- Privacy disclosure is incomplete: when enabled, the service sends aggregate facts **and the current question plus recent conversation history** to Gemini. The assistant screen's notice mentions aggregate metrics but should explicitly disclose that user-entered messages/history are also sent.
- The chatbot's supported deterministic questions returned organization-scoped data in the live test. Other questions require an enabled/configured Gemini provider and were not live-verified.

### Phase 7 — Simulator, score, and reports

- Simulator arithmetic passed with measured/estimated whole-device totals kept separate in the baseline, CPU-package energy excluded, and the explicit device/hour/reduction multipliers verified. Results are user-assumption simulations, not forecasts or measured savings. The final scenario total combines measured and estimated baseline energy, so callers must retain the provided scope labels.
- Green IT Score produced an available score with component explanations when two measured months and telemetry were supplied. It is a transparent internal heuristic, not a validated or externally certified sustainability standard; energy intensity is not normalized for workload or operating hours.
- PDF creation, download (`%PDF` signature), and MongoDB report snapshot persistence passed.

## API, authentication, and MongoDB evidence

The live workflow used a newly registered temporary organization and synthetic records. It verified:

- Missing credentials returned `401`.
- Investigation detection/list/review, recommendation generation/list/status, assistant, score/snapshot, simulation, report creation, and PDF download succeeded with the temporary tenant's token.
- A second temporary tenant could not see the first tenant's investigations, recommendations, conversations, simulations, or reports.
- MongoDB read-back found the created investigation, recommendation, conversation, simulation, score snapshot, and sustainability report.
- Temporary QA records were removed by the unique temporary organization ID; the temporary second-tenant test user was also removed. Existing user records were not targeted or reset.

The full suite also exercised Batch 1 import, CSV/XLSX behavior, analytics, authentication, agent endpoints, and Mongo persistence.

## Frontend evidence and gaps

- Static source inspection confirmed pages call the expected API routes and provide loading/error/empty states.
- The source uses the existing `data-theme` root attribute and theme variables for the added pages. Dark/light **rendering itself is not verified** without a browser.
- `npm run lint` exited 0 with 8 warnings, including `react(set-state-in-effect)` warnings in the new loading pages; these should be reviewed.
- Babel syntax and static module/icon export checks passed for all 19 JS/JSX files.
- The browser UI remains unverified. No Vite build/start was attempted; Windows Application Control previously blocked Rollup's native binary. Do not bypass the policy.

## Issues and commit decision

| Severity | Finding | Status |
|---|---|---|
| Critical | Isolation Forest flags many nominal seasonal observations; strict QA test xfails. | Unresolved; blocks commit readiness. |
| High | Recommendation energy/carbon savings are always unquantified (`null`). | Safe against fabrication, but requested calculation feature is incomplete. |
| Medium | Gemini is not configured; real provider request/response behavior is unverified. | Mocked contract only; key remains unset and sharing disabled. |
| Medium | Assistant privacy notice omits transmission of current and recent user messages to Gemini when enabled. | Unresolved. |
| Medium | React browser rendering and actual dark/light theme behavior are unverified due Application Control constraint. | Static checks only. |
| Low | Green IT Score is a heuristic and not workload-normalized or externally validated. | Disclosed limitation. |

**GitHub commit readiness: NO.** The anomaly false-positive defect is the primary blocker; the savings-calculation gap and Gemini/privacy/browser verification limitations also need explicit resolution or acceptance. The workspace reports that it is not a Git repository, so staged/unstaged Git state could not be inspected.

## Verdict

```text
environment:
  docker: UNAVAILABLE — docker command not installed
  node: AVAILABLE — v26.9.0
  playwright: UNAVAILABLE — package not installed
  infra-tier: REAL MONGODB — local MongoDB was reachable; Docker not used
  browser-tier: UNVERIFIED — no browser run; Vite/Rollup is policy-blocked
startup: PASS — existing server readiness at /api/health, MongoDB persistent
integration: FAIL — exit_code: 0, passed: 40, failed: 0, xfailed: 1, skipped: 0; known strict xfail documents false positives
e2e: PARTIAL — exit_code: 0, live API flows passed; browser UI and theme rendering unverified
overall: FAIL — anomaly precision defect and incomplete requested capabilities
```
