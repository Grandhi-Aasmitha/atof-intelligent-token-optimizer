# Phase 20 – Unified Local Dashboard and Simplified Verification

## Architecture and use

The Team Edition dashboard is served by the existing loopback runtime at `/dashboard`; it uses inline HTML, CSS, and JavaScript and needs no internet, Azure service, CDN, Node runtime, or second backend. The existing VS Code and IntelliJ actions open this same discovered runtime dashboard. Existing `/v1/control` remains the shared, persistent ON/OFF source of truth. The dashboard honors the local enterprise policy result and explains when settings or the runtime are unavailable.

The six primary areas are Overview, Agent Connections, Live Optimization, Feature Analytics, History, and Verification Center. Advanced keeps onboarding/configuration, imports, and developer diagnostics. The Overview defaults to live agent provenance; choose date range, agent, or evidence source to change the report. Pages are limited to 200 matching request records and include previous/next navigation, the match count, and the coverage label. The same filters drive its summary, daily trend, outcomes, and request history. JSON and CSV downloads use the selected filters. Select a history row to see request metadata and its evidence boundary.

Agent cards distinguish registration, tool discovery, and invocation/activity. “Not registered” or “registered · discovery not observed” is not an active optimization claim. Setup hints point to the existing Copilot, Codex, Claude Code, and Eclipse paths. Local activity polling requires no monitoring token; optional cross-workspace monitoring remains explicitly consented and authenticated. The feed shows source timestamps and does not present an old analytics record as a newly observed event.

The Optimization Report separates a candidate from delivery, fidelity, and provider evidence. Request ID links from existing IDE notifications remain supported. Raw prompts, source files, responses, and credentials are not written to request analytics. The dashboard uses DOM text nodes for activity and analytics labels.

## Evidence and scope

- The shared ON/OFF control remains the source of truth. Enterprise policy restrictions continue to be reported by the control API.
- The Overview defaults to `agent_tool` provenance for live agent activity. Developer diagnostics, owned adapters, and other recorded request sources can be selected separately. The optional cross-workspace monitoring stream is not needed for ordinary local polling.
- The report labels its page size and matching record count. The dashboard requests at most 200 records per view; change date and provenance filters to inspect narrower periods. Aggregate estimated reduction is calculated as `100 × (sum(original) − sum(optimized)) / sum(original)` over reducing candidates in the displayed page.
- Feature Analytics reuses the 48-feature registry and readiness framework. It reports feature classification, supported boundary, eligibility/decision counts, execution, skip/block/failure counts, and latest execution in the selected page. It does not claim every registry feature executes automatically or assign a request's complete reduction to every feature that ran.
- Token estimates use the existing local heuristic estimator. Candidate aggregates sum original and optimized estimates first, then compute `100 × (sum(original) − sum(optimized)) / sum(original)`; they do not average per-request percentages. A request percentage remains an estimate, not provider billed usage.
- Imported host usage remains separate from request estimates. Supported Copilot host journal imports can provide host-reported usage observations. No Codex or Claude usage parser is asserted without a verified host format. Provider billed savings remain unavailable without matched provider evidence.
- JSON and CSV exports contain bounded request metadata. Session, workspace, and native turn references are omitted; CSV formula-leading cells are escaped. Exports are available only through the loopback dashboard API.
- Verification uses a dedicated subprocess, including in the packaged Windows runtime (`ATOF-Runtime.exe verify`). It uses fixed offline checks, does not call a paid model, change saved ON/OFF settings, or add diagnostics to live request history. Live host compatibility and actual provider token savings remain unverified.

## Verification and usage comparison

Use **Verify ATOF** for runtime connectivity/version, dashboard/API availability, registry integrity, the Phase 13 offline feature matrix, dynamic feature selection, controlled OFF/ON delivery fixtures, and available registered-agent evidence. Results show PASS, FAIL, BLOCKED, or NOT_TESTED with details. This checks the running local package and optimizer fixtures; it does not certify an installed external host or a provider account. The evidence levels remain separate: Level 1 is same-estimator context reduction; Level 2 is the documented adapter boundary; Level 3 is independent evidence that the model received the candidate; Level 4 is matched actual provider usage. Phase 13 currently records Levels 1 and controlled Level 2 only; Levels 3 and 4 stay `NOT_VERIFIED`.

The optional journal comparison accepts supported single-session Copilot host JSONL usage evidence, asks the user to attest matched workload and response quality, and reports host-reported input/output/cache observations. It does not verify completeness or billing. Codex and Claude parser support is not inferred. Actual cost savings are shown as unverified because provider pricing and billing evidence are not present.

## Exports, privacy, and troubleshooting

Export schemas carry a version, ATOF version, report ID, generation time, filters, coverage, agent/outcome/feature counts, and verification state. Exports remain on the local machine and are not uploaded to SharePoint. They contain request metadata only; session/workspace/turn references are removed, and CSV cells that could trigger spreadsheet formulas are escaped. Report endpoints require a loopback Host, use parameterized SQLite queries, and enforce a 200-record page limit.

If the dashboard is unreachable, confirm the managed local runtime is running and use the existing IDE **Start or Resume Runtime** action. If a host is registered but not discovered, run its supported connect/setup workflow and issue a normal request; registration alone does not prove tool discovery. If history is empty, local analytics may be disabled or no requests have been retained. The dashboard continues to show agent activity from the existing universal status API without an optional monitoring credential.

## Validation

Run focused dashboard and verification coverage with:

```powershell
python -m pytest tests/test_phase20_dashboard.py tests/test_phase13_quick.py tests/test_quick_verify_packaged.py
```

The package build continues to use the existing PyInstaller Windows runtime and Maven IntelliJ packaging configuration. On this implementation run, Python regression reported 322 passed and 1 skipped, VS Code extension tests reported 26 passed, dashboard/JavaScript checks passed, and Phase 13 returned `PASS_LOCAL` with 32 passed and 16 explicitly blocked registry entries. IntelliJ Maven and Windows standalone package acceptance were unavailable locally because Maven and PyInstaller are not installed; the GitHub package workflow completed Windows installer/lifecycle acceptance and IntelliJ 252/263 builds successfully. A live browser automation framework was not configured in this checkout, so dashboard behavior is covered by API and DOM-safe rendering tests rather than a claimed browser acceptance run.
