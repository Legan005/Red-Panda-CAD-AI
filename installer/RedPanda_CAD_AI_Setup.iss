; Script de Inno Setup para Red Panda CAD AI Assistant
; Instala el paquete oficial directamente en AutoCAD (SIN ícono en el Escritorio) y SIN requerir administrador.

#define MyAppName "Red Panda CAD AI Assistant"
#define MyAppVersion "1.1.0"
#define MyAppPublisher "Legan · Red Panda CAD AI (Open Source MIT)"
#define MyAppURL "https://github.com/Legan005/Red-Panda-CAD-AI"

[Setup]
AppId={{8A4E6F2B-9C1D-4E7A-B352-7D1F4A8C9E01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
AppMutex=Local\RedPandaCADAI_SingleInstance_v1
CloseApplications=force
DefaultDirName={userappdata}\Autodesk\ApplicationPlugins\RedPandaCADAI.bundle
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=RedPanda_CAD_AI_Setup_Inno
SetupIconFile=..\assets\red_panda.ico
UninstallDisplayIcon={app}\Contents\red_panda.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[InstallDelete]
Type: files; Name: "{app}\Contents\Uninstall_RedPanda.exe"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\RedPandaCADAI"; Flags: deletekey dontcreatekey

[Files]
Source: "..\dist\RedPandaCADAI.bundle\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  Exec('taskkill.exe', '/F /IM RedPandaCADAI.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill.exe', '/F /IM RedPandaWorker.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Result := '';
end;

[Messages]
FinishedLabel=¡Red Panda CAD AI Assistant quedó instalado en AutoCAD!%n%nCierra y vuelve a abrir AutoCAD. Encontrarás el botón «Red Panda AI» en la barra superior o puedes escribir el comando REDPANDA.
