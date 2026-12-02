# Optional ATOF usage guidance

For read-only code explanations, dependency analysis, error diagnostics, test-log analysis and diff review, prefer the authorized ATOF MCP `atof_read_context` tool before opening full raw file contents, if the server is connected and the files are within its explicitly approved scope.

Pass only the actual task, project-relative paths and evidence kind. Do not send source contents as arguments. Do not use ATOF for edits, exact full-file reproduction, unapproved files, secrets, or tasks that require information not retained by the optimizer. If ATOF is OFF, unavailable, rejects evidence, or returns insufficient context, continue using normal authorized IDE tools.

This is optional guidance, not a forced tool call or a guarantee of reduced model usage. Retain the host's usual permission and confirmation settings. Review alongside existing project instructions; do not replace them.
