; momoeditor のインストーラー (Inno Setup 6)
; ビルド:  ISCC.exe /DMyAppVersion=0.1.0 installer\momoeditor.iss

#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif
#define MyAppName "momoeditor"
#define MyAppExe "momoeditor.exe"

[Setup]
AppId={{8F3C6A2E-5B1D-4C7A-9E2F-6D4B3A1C0E57}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Reo
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=momoeditor-setup-{#MyAppVersion}
SetupIconFile=..\momoeditor\resources\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
; 「プログラムから開く」の登録を変えたことを Windows に知らせる
ChangesAssociations=yes

[Languages]
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
japanese.ContextMenu=右クリックメニューに「momoeditor で開く」を追加する
english.ContextMenu=Add "Open with momoeditor" to the right-click menu
japanese.OpenWith=momoeditor で開く
english.OpenWith=Open with momoeditor

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "contextmenu"; Description: "{cm:ContextMenu}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; 更新のときは、古いバージョンの部品を先に消してから入れ直す (古いファイルが残らないように)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\momoeditor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Registry]
; 右クリックメニュー
Root: HKCU; Subkey: "Software\Classes\*\shell\momoeditor"; ValueType: string; ValueName: ""; ValueData: "{cm:OpenWith}"; Tasks: contextmenu; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\momoeditor"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\{#MyAppExe}"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\momoeditor\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExe}"" ""%1"""; Tasks: contextmenu
; 「プログラムから開く」の一覧に出す
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExe}"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "{#MyAppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExe}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExe}"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\Applications\{#MyAppExe}"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\{#MyAppExe},0"
; momoeditor 用のファイルの種類 (ProgID)
Root: HKCU; Subkey: "Software\Classes\momoeditor.file"; ValueType: string; ValueName: ""; ValueData: "{#MyAppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\momoeditor.file"; ValueType: string; ValueName: "FriendlyTypeName"; ValueData: "{#MyAppName}"
Root: HKCU; Subkey: "Software\Classes\momoeditor.file\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExe},0"
Root: HKCU; Subkey: "Software\Classes\momoeditor.file\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExe}"" ""%1"""
#include "openwith.iss"

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
; アプリの中から更新したときは、終わったら自動で開き直す
Filename: "{app}\{#MyAppExe}"; Flags: nowait; Check: IsUpdate

[Code]
function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|0}') = '1';
end;
