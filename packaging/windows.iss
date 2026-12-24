; Bộ cài cho Windows — cài cho riêng người dùng, không cần quyền admin. Gọi từ packaging/build.py.
[Setup]
AppId=viehung.{#App}
AppName={#AppName}
AppVersion={#Version}
AppPublisher=VieHung
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Out}
OutputBaseFilename={#Base}
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\{#App}.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; nâng cấp: dọn thư viện của bản cũ (dữ liệu người dùng không nằm ở đây)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#App}.exe"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#App}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#App}.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
