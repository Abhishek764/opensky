; Inno Setup script for the OpenSky Windows installer.
; Built by packaging\build_windows.ps1, which passes /DAppVersion=x.y.z

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6B1E9C2A-3F4D-4C1B-9A57-0E5D2C7F8A11}
AppName=OpenSky
AppVersion={#AppVersion}
AppPublisher=OpenSky contributors
AppPublisherURL=https://github.com/Abhishek764/opensky
AppSupportURL=https://github.com/Abhishek764/opensky/issues
DefaultDirName={localappdata}\Programs\OpenSky
DefaultGroupName=OpenSky
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=OpenSky-{#AppVersion}-Setup
SetupIconFile=opensky.ico
UninstallDisplayIcon={app}\OpenSky.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "autostart"; Description: "Start OpenSky when I sign in"; GroupDescription: "Startup:"

[Files]
Source: "..\dist\OpenSky\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\OpenSky"; Filename: "{app}\OpenSky.exe"
Name: "{group}\Uninstall OpenSky"; Filename: "{uninstallexe}"
Name: "{autodesktop}\OpenSky"; Filename: "{app}\OpenSky.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "OpenSky"; ValueData: """{app}\OpenSky.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\OpenSky.exe"; Description: "Launch OpenSky"; Flags: nowait postinstall skipifsilent
