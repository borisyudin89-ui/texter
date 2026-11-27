#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif

[Setup]
AppId={{A7E3C1D4-5B18-4F0A-9C62-8E4D2F6A1B70}
AppName=Texter
AppVersion={#MyAppVersion}
AppPublisher=borisyudin89-ui
DefaultDirName={localappdata}\Programs\Texter
DefaultGroupName=Texter
DisableProgramGroupPage=yes
OutputDir=..\..\dist
OutputBaseFilename=Texter-Setup-Windows-x64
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
Source: "..\..\dist\Texter\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Texter"; Filename: "{app}\Texter.exe"
Name: "{userdesktop}\Texter"; Filename: "{app}\Texter.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Texter.exe"; Description: "Запустить Texter"; Flags: nowait postinstall skipifsilent
