; DaJuZi per-user Windows installer (Inno Setup 6)

#define MyAppName "DaJuZi"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "DaJuZi"
#define MyAppExeName "DaJuZi.exe"

[Setup]
AppId={{6D9CB184-3511-4E3E-874D-D6A8FE241305}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist\installer
OutputBaseFilename=DaJuZi-Setup-0.1.0
SetupIconFile=dajuzhi.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\dist\DaJuZi\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"

[Registry]
; Keep uninstaller ownership of the Run value. Actual path is written in [Code]
; after {app} is fully resolved (avoids empty values with spaced user profiles).
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; \
    ValueType: string; ValueName: "DaJuZi"; ValueData: "pending"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  Command: String;
begin
  if CurStep = ssPostInstall then
  begin
    Command := ExpandConstant('"{app}\{#MyAppExeName}"');
    Log('DaJuZi startup command: ' + Command);
    if not RegWriteStringValue(HKEY_CURRENT_USER,
        'Software\Microsoft\Windows\CurrentVersion\Run',
        'DaJuZi',
        Command) then
      Log('ERROR: failed to write DaJuZi Run value')
    else
      Log('OK: wrote DaJuZi Run value');
  end;
end;
