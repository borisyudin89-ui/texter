#ifndef MyAppVersion
  #define MyAppVersion "1.0.2"
#endif

[Setup]
AppId={{A7E3C1D4-5B18-4F0A-9C62-8E4D2F6A1B70}
AppName=TEXTER Studio Pro
AppVersion={#MyAppVersion}
AppPublisher=borisyudin89-ui
DefaultDirName={localappdata}\Programs\TEXTER Studio Pro
DefaultGroupName=TEXTER Studio Pro
DisableProgramGroupPage=yes
OutputDir=..\..\dist
OutputBaseFilename=TEXTER-Studio-Pro-Setup-Windows-x64
SetupIconFile=..\..\assets\icon.ico
UninstallDisplayIcon={app}\Texter.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
CloseApplications=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать значок на рабочем столе"; GroupDescription: "Дополнительно:"; Flags: checkedonce

[Files]
Source: "..\..\dist\Texter\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "medium.dat"
Source: "..\..\dist\Texter\_internal\medium.dat"; DestDir: "{app}\_internal"; Flags: ignoreversion nocompression

[Icons]
Name: "{group}\TEXTER Studio Pro"; Filename: "{app}\Texter.exe"
Name: "{userdesktop}\TEXTER Studio Pro"; Filename: "{app}\Texter.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Texter.exe"; Description: "Запустить TEXTER Studio Pro"; Flags: nowait postinstall skipifsilent
