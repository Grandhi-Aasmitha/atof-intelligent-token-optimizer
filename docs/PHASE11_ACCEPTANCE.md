# Phase 11 acceptance framework

Run deterministic synthetic acceptance with no paid AI calls:

```powershell
python -m atof.phase11_acceptance --output-dir phase11-out
```

The command writes JSON and Markdown feature, security, performance, and live IDE checklist reports for all 48 catalog features. It reuses the feature readiness catalog,
offline text and structured fixtures, and owned-runtime simulated review. The
report distinguishes implementation from verification and uses
`PASS_LOCAL`, `PASS_INTEGRATION`, `PASS_LIVE`, `FAILED`, `BLOCKED`,
and `NOT_TESTED`. Local success never implies IDE acceptance or provider use.

Run the regression suite separately:

```powershell
python -m pytest -q
```

CI publishes all five report files as one downloadable artifact. Azure Pipelines calls
the same module and publishes the same report outputs.

## Manual IDE acceptance

For VS Code, IntelliJ IDEA, Eclipse, and STS: install the matching package,
preserve existing Copilot authentication, complete one-time approved MCP
configuration, enable ATOF, and use ordinary Copilot Chat without mentioning
ATOF in every prompt. Record host-selected tool usage separately from explicit
tool requests. Correlate request, candidate, fidelity, delivery acknowledgment,
notification, and dashboard activity. Disable ATOF and confirm normal Copilot
still works. Leave live acceptance pending if the host does not expose evidence.

IntelliJ remains Maven-based for 252 and 263. Windows runtime, VSIX, Eclipse p2,
and IntelliJ builds require successful package workflow results. STS still needs
host compatibility evidence. Dependency and secret scan results must be taken
from actual CI runs. No production release is automatically published.

## Consolidated Phase 1–10 gaps

See [the current Phase 1–10 audit](UNIVERSAL_PHASE_1_10_AUDIT.md) for the verified
branch baseline and inherited fixes. The remaining gaps are not converted into
success claims by local tests: legacy API/stdio/native authorization, authenticated
native event streaming, cross-IDE notifications, Windows adversarial filesystem
race coverage, full event coverage, enterprise identity/TLS, configurable
retention/exclusions, live Copilot acceptance, and host-exposed provider usage.
Dependency and secret scans are configured in GitHub Actions; their result stays
pending until the workflow run completes. The 16 runtime/provider-dependent
catalog features stay blocked until a supported contract exists.
