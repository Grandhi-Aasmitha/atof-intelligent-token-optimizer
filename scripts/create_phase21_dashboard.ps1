$ErrorActionPreference = 'Stop'
$outFile = Join-Path $PSScriptRoot '..\packaging\ATOF-Team-Dashboard.xlsx'
$outFile = [IO.Path]::GetFullPath($outFile)
$excel = New-Object -ComObject Excel.Application
$excel.Visible = $false
$excel.DisplayAlerts = $false
$book = $excel.Workbooks.Add()
try {
  $names = @('Overview','Request Statistics','Agent Analytics','IDE Analytics','Feature Analytics','Daily Trends','Verification Status','Provider Usage','Report Coverage','Data Quality','Import Instructions')
  while ($book.Worksheets.Count -lt $names.Count) { $null = $book.Worksheets.Add() }
  while ($book.Worksheets.Count -gt $names.Count) { $book.Worksheets.Item($book.Worksheets.Count).Delete() }
  $headers = @{
    'Request Statistics' = @('report_id','report_key','installation_id','agent','surface','total_recorded_requests','reducing_candidate_count','original_estimated_context_tokens','optimized_estimated_context_tokens','estimated_tokens_removed','estimated_reduction_percent')
    'Agent Analytics' = @('report_id','report_key','installation_id','agent','requests','reducing_candidates','original_estimated_tokens','optimized_estimated_tokens','estimated_tokens_removed')
    'IDE Analytics' = @('report_id','report_key','installation_id','surface','requests','reducing_candidates','original_estimated_tokens','optimized_estimated_tokens','estimated_tokens_removed')
    'Feature Analytics' = @('report_id','report_key','installation_id','feature_id','eligible_requests','executed','skipped','blocked','failed')
    'Daily Trends' = @('report_id','report_key','installation_id','date_utc','requests','reducing_candidates','original_estimated_tokens','optimized_estimated_tokens','estimated_tokens_removed')
    'Verification Status' = @('report_id','report_key','installation_id','level_1','level_2','level_3','level_4','model_consumption_verified','provider_savings_verified')
    'Provider Usage' = @('report_id','report_key','installation_id','status','observations_available','copilot_host_journal_observations','codex_gateway_upstream_observations','tokens_saved','billing_savings_verified')
    'Report Coverage' = @('report_id','report_key','installation_id','period_start_utc','period_end_utc','status','complete','retained_records_in_period','matching_records','truncated','pagination')
    'Data Quality' = @('report_key','installation_id','schema_valid','duplicate','conflict','rejected','coverage_status','notes')
  }
  $tableNames = @{'Request Statistics'='RequestData';'Agent Analytics'='AgentData';'IDE Analytics'='IDEData';'Feature Analytics'='FeatureData';'Daily Trends'='DailyData';'Verification Status'='VerificationData';'Provider Usage'='UsageData';'Report Coverage'='CoverageData';'Data Quality'='QualityData'}
  for ($i=0; $i -lt $names.Count; $i++) {
    $sheet = $book.Worksheets.Item($i+1); $sheet.Name = $names[$i]
    $sheet.Cells.Font.Name = 'Aptos'; $sheet.Cells.Font.Size = 10
    $sheet.Cells.Interior.Color = 16777215
    $sheet.Rows.Item(1).RowHeight = 30
    if ($headers.ContainsKey($names[$i])) {
      $cols = $headers[$names[$i]]
      for ($c=0; $c -lt $cols.Count; $c++) { $sheet.Cells.Item(1,$c+1).Value2 = $cols[$c] }
      $last = $cols.Count
      $range = $sheet.Range($sheet.Cells.Item(1,1),$sheet.Cells.Item(1,$last))
      $range.Font.Bold = $true; $range.Font.Color = 16777215; $range.Interior.Color = 2839855
      $tableRange = $sheet.Range($sheet.Cells.Item(1,1),$sheet.Cells.Item(2,$last))
      $table = $sheet.ListObjects.Add(1,$tableRange,$null,1)
      $table.Name = $tableNames[$names[$i]]
      $table.TableStyle = 'TableStyleMedium2'
      $sheet.Columns.AutoFit() | Out-Null
      $sheet.Application.ActiveWindow.SplitRow = 1; $sheet.Application.ActiveWindow.FreezePanes = $true
      $sheet.Tab.Color = 2839855
    }
  }
  $overview = $book.Worksheets.Item('Overview')
  $overview.Range('A1:F1').Merge() | Out-Null
  $overview.Range('A1').Value2 = 'ATOF Team Dashboard'
  $overview.Range('A1:F1').Font.Size = 20; $overview.Range('A1:F1').Font.Bold = $true
  $overview.Range('A1:F1').Interior.Color = 2839855; $overview.Range('A1:F1').Font.Color = 16777215
  $overview.Range('A3').Value2 = 'Aggregate requests'; $overview.Range('B3').Formula = '=IFERROR(SUM(RequestData[total_recorded_requests]),0)'
  $overview.Range('C3').Value2 = 'Reducing candidates'; $overview.Range('D3').Formula = '=IFERROR(SUM(RequestData[reducing_candidate_count]),0)'
  $overview.Range('E3').Value2 = 'Estimated tokens removed'; $overview.Range('F3').Formula = '=IFERROR(SUM(RequestData[estimated_tokens_removed]),0)'
  $overview.Range('A4').Value2 = 'Weighted estimated reduction'; $overview.Range('B4').Formula = '=IFERROR(SUM(RequestData[estimated_tokens_removed])/SUM(RequestData[original_estimated_context_tokens]),0)'
  $overview.Range('B4').NumberFormat = '0.00%'
  $overview.Range('C4').Value2 = 'Verified provider savings'; $overview.Range('D4').Value2 = 'No · unverified'
  $overview.Range('E4').Value2 = 'Live model use'; $overview.Range('F4').Value2 = 'Not verified'
  $overview.Range('A6:F8').Merge() | Out-Null
  $overview.Range('A6').Value2 = 'Estimated context-token reductions are local estimates. They do not establish live model consumption, provider-billed tokens, or cost savings. Import reviewed, schema-valid reports and deduplicate exact report_key values before refreshing these totals.'
  $overview.Range('A6').WrapText = $true; $overview.Range('A6:F8').Interior.Color = 15790320
  $overview.Range('A3:F4').Font.Bold = $true; $overview.Range('A3:F4').Interior.Color = 15790320
  $overview.Columns('A:F').ColumnWidth = 22; $overview.Rows.Item(6).RowHeight = 45
  $overview.Tab.Color = 5287936
  $instructions = $book.Worksheets.Item('Import Instructions')
  $text = @(
    @('ATOF Team Dashboard · Import Instructions'),
    @('1','Enable reporting locally only after the user opts in. Generate JSON or a normalized CSV ZIP.'),
    @('2','Review the privacy scope and closed UTC period before manually uploading to an approved SharePoint library.'),
    @('3','In Excel choose Data > Get Data > From File > From JSON. For CSV use From Text/CSV after extracting the ZIP.'),
    @('4','Map request_statistics, agent_statistics, ide_statistics, feature_execution_statistics, daily_trends, verification_levels, and report_coverage into the matching data sheets.'),
    @('5','Deduplicate exact report_key matches. Exclude and investigate conflicting same-key payloads before totals.'),
    @('6','Aggregate sums. Calculate weighted reduction from summed estimated_tokens_removed divided by summed original estimates. Never average percentages.'),
    @('7','Refresh only after reviewed reports are in the approved folder. ATOF performs no upload or workbook refresh.'),
    @('8','Keep provider usage and verification separate from estimates. Provider savings and live model use remain unverified.'),
    @('Privacy','No prompts, source code, paths, workspace/account IDs, session references, credentials, or model content are in the team report.'),
    @('SharePoint','SharePoint Folder queries use the user’s normal Excel sign-in and remain subject to tenant policy. ATOF does not connect to SharePoint.'),
    @('Power Query M','let Source = Json.Document(File.Contents("C:\ATOF-Reports\report.json")), Report = Record.ToTable(Source) in Report')
  )
  for ($r=0; $r -lt $text.Count; $r++) { for ($c=0; $c -lt $text[$r].Count; $c++) { $instructions.Cells.Item($r+1,$c+1).Value2 = $text[$r][$c] } }
  $instructions.Columns('A').ColumnWidth = 20; $instructions.Columns('B').ColumnWidth = 110
  $instructions.Columns('A:B').WrapText = $true; $instructions.Rows.AutoFit() | Out-Null
  $instructions.Range('A1:B1').Merge() | Out-Null; $instructions.Range('A1:B1').Font.Bold = $true; $instructions.Range('A1:B1').Font.Size = 18; $instructions.Range('A1:B1').Interior.Color = 2839855; $instructions.Range('A1:B1').Font.Color = 16777215
  $book.SaveAs($outFile,51)
  $book.Close($true)
  Write-Output $outFile
} finally {
  $excel.Quit()
  [Runtime.InteropServices.Marshal]::ReleaseComObject($excel) | Out-Null
}
