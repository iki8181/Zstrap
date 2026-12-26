#define MyAppName "Zstrap"
#define MyAppVersion "2.5"
#define MyAppPublisher "Zstrap"
#define MyAppExeName "Zstrap.exe"

[Setup]
AppId={{04C25D43-A6D5-44A0-841A-C063F5D9FAD1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppComments=Roblox launcher with live FastFlag injection and overlay
DefaultDirName={localappdata}\Programs\Zstrap
DefaultGroupName=Zstrap
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\build_installer
OutputBaseFilename=Zstrap-Setup-2.5
SetupIconFile=..\zstrap\Resources\zxoos_logo.ico
UninstallDisplayIcon={app}\Zstrap.exe
UninstallDisplayName=Zstrap
LicenseFile=..\LICENSE
WizardStyle=modern
WizardImageFile=zstrap_wizard.bmp
WizardSmallImageFile=zstrap_small.bmp
WizardImageBackColor=$16060B
WizardSmallImageBackColor=$FFFFFF
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
VersionInfoVersion=2.5.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=Zstrap Setup
VersionInfoProductName={#MyAppName}
VersionInfoCopyright=MIT License

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: checkedonce

[Files]
Source: "..\build_nuitka\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Zstrap"; Filename: "{app}\{#MyAppExeName}"; Comment: "Zstrap"
Name: "{autodesktop}\Zstrap"; Filename: "{app}\{#MyAppExeName}"; Comment: "Zstrap"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Zstrap"; Flags: nowait postinstall skipifsilent shellexec
