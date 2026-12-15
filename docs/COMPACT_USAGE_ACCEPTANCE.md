# Compact usage: release and live IDE acceptance

Status: NOT RUN until evidence is attached. CI does not establish native model consumption.

## Package gate
Use the ATOF installable packages workflow on the exact PR head. Require successful Windows runtime, VS Code and both IntelliJ SDK jobs; extract the matching VSIX/ZIP from artifacts and verify SHA256SUMS.txt and BUILD-INFO.json. Use approved installation methods only. Do not bypass security policy.

## Windows pilot (trusted project, approved AI account)
| Check | Expected evidence |
| --- | --- |
| Install VSIX and matching IntelliJ 252 or 263 ZIP | Both load; package version and build captured |
| Shared runtime | Same runtime identity and port in both IDEs |
| Click ATOF | Original tokens, optimized tokens, difference and percentage; latest retained MCP candidate |
| No history / older runtime | Missing values shown as unavailable, not zero |
| Toggle OFF in VS Code | IntelliJ reflects confirmed OFF; new supported requests do not optimize; past candidate remains labeled historical |
| Toggle ON in IntelliJ | VS Code reflects confirmed ON |
| Supported MCP request | Compare counts and candidate request ID from local evidence; both IDEs read same usage |
| Daily / weekly / monthly | Last 24h / 7d / 30d retained totals match /v1/universal/usage; 2,000 activity-event cap means totals may be partial |
| Restart | Same retained history after normal restart; no second runtime |
| Untrusted workspace / policy blocked | No unauthorized collection or override |
| Native Copilot chat | Confirm host tool invocation and actual consumption separately; mark unverified unless evidence exists |
| Offline | UI unavailable, not false zero or ON |
| Updates | Approved higher signed release, notification, deliberate consent, version after restart; same/older release, denial, bad signature/hash fail safely |

## Update limitations
VS Code checks existing InnerSource release metadata using a pinned signing key, and verifies signed size/hash before install. IntelliJ uses the platform's configured plugin repository. Users without access to a private GitLab endpoint need a separately approved distribution/update feed accessible to them; SharePoint download access alone is not a validated update feed. Never embed a maintainer PAT or relax validation. No live release publishing is part of this PR.

Record PASS/FAIL/BLOCKED and sanitized evidence for every row before team distribution. Do not log sensitive prompts or provider credentials.
