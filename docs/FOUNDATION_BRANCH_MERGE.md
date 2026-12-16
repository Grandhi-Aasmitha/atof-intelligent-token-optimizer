# Foundation branch integration

Source: feature/phase-1-foundation at ffef9ff23212d74ad9ca006c582db5a0804a2133
Target before integration: feature/universal-phase-1-consolidation at acb789a0028acdcaec4bbed0680eccf890cb6b22
Common ancestor: 85cd241b0c1012f1fb9240c3672d89d53f794920

This merge retains Phase 1–4 implementation and the IntelliJ 263 Maven profile. The source branch's grouped module names are supported by compatibility imports that point to one canonical implementation; the REST API implementation now lives in the api package with the same app object for both imports. Flat core modules remain canonical. Duplicate JSON catalog and dashboard assets are not installed. Original root README and config guide remain available (including packaging readme reference); incoming guides and reports are retained as historical source-branch documentation, not new verification evidence.

Incoming UI improvements: grouped features, retain latest positive candidate when newest record is native observation, usage popup with retained Copilot candidate estimates, and usage-menu regression. Existing connection status, history, advanced diagnostics, readiness counts and MCP usage endpoint remain. The report adds diagnostic_decisions for unsuccessful attempts while decisions/executed_features remain applied-only for backwards compatibility; stored diagnostic traces and actual usage remain separate. No claim of model consumption or billed savings.

Conflict resolution: source machine-specific .github/hooks/atof-native-local.json is deliberately excluded and gitignored; Phase 4 generates the approved file locally. Source reorganization scripts (reorganize_structure.py, create_wrappers.py, update_imports.py) and endpoint comparison scratch script are not installed or executed; their exact originals remain in the source commit history. Source added duplicate implementation files and assets are replaced by module aliases or omitted to avoid import shadowing. Source changes consisting solely of rewritten imports are superseded by the alias contract; existing regression tests preserved, new behavior tests added. Source documentation of its earlier structure and results may not match this resolved tree.

Validation: run python -m atof.foundation, python -m pytest -q, python -m atof.review_runtime and npm test under ide/vscode. Package workflows verify the Windows lifecycle and Maven builds. Live host acceptance still requires separate testing.

Runtime and VS Code patch version 0.13.1 identifies this merged build. Upgrade the managed runtime from the corresponding Windows bundle and install the matching VSIX. IntelliJ's existing plugin version and Maven compatibility profile remain unchanged.
