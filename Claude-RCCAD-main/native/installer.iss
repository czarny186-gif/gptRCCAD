; Skojarzenie .rccadx program rejestruje sam przy uruchomieniu.
; Instalator RCCAD Desktop (Inno Setup). Instalacja na koncie użytkownika - bez uprawnień administratora,
; skrót w menu Start, opcjonalnie na pulpicie, wpis w „Aplikacje i funkcje”.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "RCCAD Desktop"

[Setup]
AppId={{6F1B7C52-3D0E-4C7A-9A64-5CCAD0DE5C70}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=RCCAD
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=dist
OutputBaseFilename=RCCAD-Desktop-Setup
SetupIconFile=rccad\assets\rccad.ico
UninstallDisplayIcon={app}\{#AppName}.exe
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppName}.exe"
Name: "{group}\Odinstaluj {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppName}.exe"; Description: "Uruchom {#AppName}"; Flags: nowait postinstall skipifsilent
