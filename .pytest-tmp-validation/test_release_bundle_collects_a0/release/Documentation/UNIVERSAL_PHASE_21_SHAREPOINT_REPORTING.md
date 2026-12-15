# Phase 21: SharePoint reporting and team dashboard

ATOF Team Edition produces optional, local, metadata-only reports for manually managed SharePoint reporting. Reporting is disabled until a user opts in. ATOF does not upload reports or authenticate to Microsoft Graph. An administrator must approve a destination, and the user uploads the reviewed export using the organization’s normal SharePoint access.

## Report scope and privacy

The `atof-team-report/1` JSON schema contains a random, persistent per-installation UUID, deterministic period-scoped report UUID, closed UTC daily or weekly period, ATOF version, aggregate request counts, estimated context-token arithmetic, registry feature execution counts, approved agent and IDE labels, delivery/fidelity classifications, data coverage, and verification status. It excludes prompts, source code, file paths, workspace/repository names, native session/turn references, account identifiers, credentials, and model content. Reports describe retained local metadata and do not imply complete organization activity. Reports from the same installation and period have one deterministic report key; imports deduplicate exact matches and quarantine conflicts.

Provider observations remain separate from optimizer estimates. Provider savings and live model consumption are always reported as unverified unless a future authorized evidence source supports them. The Phase 21 exporter does not convert local estimates into actual savings.

## Local workflow

1. Open **Team Reporting** in the local dashboard and opt in on this device.
2. Set the period and, if configured by an administrator, the approved SharePoint URL. The local service accepts only exact HTTPS URLs allow-listed in `ATOF_APPROVED_SHAREPOINT_URLS`.
3. Generate and review the report. Export JSON or the normalized CSV ZIP. Keep the original JSON as the canonical import format.
4. Upload the export manually to the organization’s approved SharePoint library using the user’s normal sign-in and permissions.
5. Only after upload, select the confirmation checkbox and record that manual action. This is a user statement; ATOF cannot independently verify the SharePoint upload.
6. Use `python -m atof.team_reporting validate report.json` before import, and `python -m atof.team_reporting aggregate report1.json report2.json ...` for offline aggregation. The aggregator deduplicates unchanged repeated exports, excludes both sides of same-key conflicts and same-installation overlapping periods, and reports rejected inputs.

Automatic upload intentionally remains blocked: there is no Graph credential flow, tenant authorization, background scheduler, or upload implementation. Selecting automatic mode is rejected; no credentials are collected or stored.

## Workbook

`packaging/ATOF-Team-Dashboard.xlsx` is a local workbook template. Import JSON exports into Power Query using **Data > Get Data > From File > From JSON**, or import the normalized CSV files after extracting the ZIP. Use **Data > Get Data > From SharePoint Folder** only if allowed by the tenant and the user’s existing Excel sign-in. Apply the transformations described in the workbook’s **Import Instructions** sheet. The workbook is a team-side aggregation tool, not a live SharePoint connection. De-duplicate on `report_key` before summarizing.

The workbook contains Overview, Request Statistics, Agent Analytics, IDE Analytics, Feature Analytics, Daily Trends, Verification Status, Provider Usage, Report Coverage, Data Quality, and Import Instructions sheets. Metrics are aggregate and do not show individual prompts or sessions.

The release bundle includes the guide, JSON schema, synthetic sample, workbook template, and import instructions. The sample contains no production data or credentials.
