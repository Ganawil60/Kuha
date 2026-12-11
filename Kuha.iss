; Inno Setup script. build.bat compiles it automatically if Inno Setup is installed.
#define AppName "Kuha"
#define AppVersion "1.1.0"

[Setup]
AppId={{6F1B7D52-3C0A-4E8B-9A41-0A1B2C3D4E5F}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=dist
OutputBaseFilename=KuhaSetup
SetupIconFile=assets\kuha.ico
UninstallDisplayIcon={app}\Kuha.exe
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
DisableProgramGroupPage=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "dist\Kuha.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\Kuha.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Kuha.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Kuha.exe"; Description: "Open Kuha"; Flags: nowait postinstall skipifsilent
