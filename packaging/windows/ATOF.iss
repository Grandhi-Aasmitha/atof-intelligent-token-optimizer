; ATOF Team Edition per-user installer
#ifndef AtofVersion
#define AtofVersion "0.17.0"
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

[Files]
Source: "runtime\*"; DestDir: "{app}\runtime"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Open ATOF Dashboard"; Filename: "http://127.0.0.1:8080/dashboard"
Name: "{group}\ATOF Runtime Status"; Filename: "{app}\runtime\ATOF-Runtime.exe"; Parameters: "status"

[Run]
Filename: "{app}\runtime\ATOF-Runtime.exe"; Parameters: "register --allow-alternate"; Flags: runhidden; StatusMsg: "Registering the shared ATOF runtime..."
Filename: "{app}\runtime\ATOF-Runtime.exe"; Parameters: "start"; Flags: runhidden; StatusMsg: "Starting the ATOF runtime..."

[UninstallRun]
Filename: "{app}\runtime\ATOF-Runtime.exe"; Parameters: "unregister"; Flags: runhidden
