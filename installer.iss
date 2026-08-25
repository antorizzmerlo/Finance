#define MyAppName "Gestionale Finanziario v3"
#define MyAppVersion "1.0.0"
#define MyAppExeName "GestionaleFinanziarioV3.exe"

[Setup]
AppId={{A74BD7D2-7FD3-45D5-A750-3431EE137A12}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\Gestionale Finanziario v3
DefaultGroupName={#MyAppName}
OutputDir=installer_output
OutputBaseFilename=GestionaleFinanziarioV3_Setup_1.0.0
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
WizardStyle=modern

[Files]
Source: "dist\GestionaleFinanziarioV3\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Crea un collegamento sul desktop"; GroupDescription: "Collegamenti:"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Avvia {#MyAppName}"; Flags: nowait postinstall skipifsilent
