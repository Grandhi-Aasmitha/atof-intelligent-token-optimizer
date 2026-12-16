; ATOF Team Edition per-user installer
#ifndef AtofVersion
#define AtofVersion "0.18.0"
#endif

[Setup]
AppName=ATOF Intelligent Token Optimizer
AppVersion={#AtofVersion}
AppPublisher=ATOF Team Edition
DefaultDirName={localappdata}\ATOF
DefaultGroupName=ATOF
UninstallDisplayName=ATOF Intelligent Token Optimizer
PrivilegesRequired=lowest
OutputDir=..\..\package-out\installer
OutputBaseFilename=ATOF-Windows-Setup
Compression=lzma2
SolidCompression=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Files]
Source: "runtime\*"; DestDir: "{app}\runtime"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Open ATOF Dashboard"; Filename: "http://127.0.0.1:8080/dashboard"
Name: "{group}\ATOF Runtime Status"; Filename: "{app}\runtime\ATOF-Runtime.exe"; Parameters: "status"

[UninstallRun]
Filename: "{app}\runtime\ATOF-Runtime.exe"; Parameters: "unregister"; Flags: runhidden; RunOnceId: "ATOFStopRuntime"

[Code]
var
  RuntimePath: String;
  PreviousRuntimePath: String;
  KeepUserData: Boolean;

function RunRuntime(const Parameters: String; var ExitCode: Integer): Boolean;
begin
  Result := Exec(RuntimePath, Parameters, ExpandConstant('{app}'), SW_HIDE,
    ewWaitUntilTerminated, ExitCode);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ExitCode: Integer;
begin
  RuntimePath := ExpandConstant('{app}\runtime\ATOF-Runtime.exe');
  PreviousRuntimePath := RuntimePath + '.previous';
  Result := '';
  if FileExists(RuntimePath) then begin
    if not RunRuntime('stop', ExitCode) or (ExitCode <> 0) then begin
      Result := 'The existing ATOF runtime could not be stopped safely.';
      exit;
    end;
    if not RunRuntime('validate', ExitCode) or (ExitCode <> 0) then begin
      Result := 'The existing ATOF runtime cannot safely reuse its registered port.';
      exit;
    end;
    DeleteFile(PreviousRuntimePath);
    if not FileCopy(RuntimePath, PreviousRuntimePath, False) then
      Result := 'Could not back up the existing ATOF runtime for rollback.';
  end;
end;

procedure RestorePreviousRuntime;
var
  ExitCode: Integer;
begin
  if FileExists(PreviousRuntimePath) then begin
    DeleteFile(RuntimePath);
    RenameFile(PreviousRuntimePath, RuntimePath);
    RunRuntime('start', ExitCode);
  end else
    DeleteFile(RuntimePath);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ExitCode: Integer;
begin
  if CurStep = ssPostInstall then begin
    if not RunRuntime('register --allow-alternate', ExitCode) or (ExitCode <> 0) then begin
      RestorePreviousRuntime;
      if not WizardSilent then
        MsgBox('ATOF registration failed. The previous runtime was restored where available.',
          mbError, MB_OK);
      Abort;
    end;
    if not RunRuntime('start', ExitCode) or (ExitCode <> 0) then begin
      RestorePreviousRuntime;
      if not WizardSilent then
        MsgBox('ATOF startup verification failed. The previous runtime was restored where available.',
          mbError, MB_OK);
      Abort;
    end;
    DeleteFile(PreviousRuntimePath);
  end;
end;

function InitializeUninstall: Boolean;
begin
  Result := True;
  KeepUserData := True;
  if not UninstallSilent then
    KeepUserData := SuppressibleMsgBox(
      'Keep ATOF configuration, workspace approvals, and analytics history?',
      mbConfirmation, MB_YESNO, IDYES) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataRoot: String;
begin
  if (CurUninstallStep = usPostUninstall) and not KeepUserData then begin
    DataRoot := GetEnv('LOCALAPPDATA') + '\ATOF';
    DeleteFile(DataRoot + '\control-v1.sqlite3');
    DeleteFile(DataRoot + '\analytics-v1.sqlite3');
    DeleteFile(DataRoot + '\universal\clients.sqlite3');
    DeleteFile(DataRoot + '\runtime\runtime.json');
    RemoveDir(DataRoot + '\runtime');
    RemoveDir(DataRoot + '\universal');
    RemoveDir(DataRoot);
  end;
end;
