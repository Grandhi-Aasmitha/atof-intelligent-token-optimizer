# ATOF Team Dashboard import instructions

1. Extract manually uploaded reports to an organization-controlled folder Excel may read.
2. Open `packaging/ATOF-Team-Dashboard.xlsx` and use **Data > Get Data > From File > From JSON**, or import the normalized CSVs in the exported ZIP, including `provider_usage.csv` on Provider Usage.
3. Validate the schema and closed UTC period. Keep one unchanged copy of each `report_key`; exclude both conflicting same-key payloads and same-installation overlapping periods, then investigate them.
4. Append reports across installations. Aggregate counts and estimated tokens. Calculate the weighted reduction from summed original and removed estimates; do not average percentages.
5. Refresh only after placing reviewed exports in the approved folder. No ATOF process refreshes or uploads the workbook.
6. Keep verification levels and provider observations distinct from estimated token fields. Provider savings remain unverified.

Power Query example (replace with an approved local path):

```powerquery
let
    Source = Json.Document(File.Contents("C:\\ATOF-Reports\\sample-report.json")),
    Report = Record.ToTable(Source),
    Selected = Table.SelectRows(Report, each List.Contains({"report_key", "reporting_period", "request_statistics", "agent_statistics", "ide_statistics", "feature_execution_statistics", "daily_trends", "verification_levels", "report_coverage"}, [Name]))
in
    Selected
```

Power Query can use **From Folder** for multiple JSON files after approval. SharePoint Folder is subject to tenant policy and uses the user’s normal Excel authorization; ATOF does not connect to SharePoint.
