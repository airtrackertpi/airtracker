; Instalador de Air Tracker para Windows (Inno Setup 6).
;
; No instala Docker: es un requisito que cada equipo resuelve por su cuenta
; (ver requisitos.txt). Copia el compose, el lanzador y los límites del DANE, y
; al terminar abre la ventana de claves e inicia la aplicación.
;
; Compilar (lo hace .github/workflows/release.yml):
;   ISCC.exe /DAppVersion=1.0.0 /DDaneDir=<carpeta MGN2021> deploy\windows\air-tracker.iss
; Guía para el equipo: docs/publicar-version.md

#ifndef AppVersion
  #define AppVersion "0.0.0-local"
#endif
#ifndef DaneDir
  #define DaneDir "..\..\data\dane\MGN2021"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\build"
#endif

#define PowerShell "{sys}\WindowsPowerShell\v1.0\powershell.exe"
; Comillas dobles duplicadas: así quedan como comillas dentro de Parameters.
#define Launcher '-NoProfile -ExecutionPolicy Bypass -File ""{app}\air-tracker.ps1""'

[Setup]
AppId={{BE614387-52A4-4179-9F9C-3DFAA49A48A5}
AppName=Air Tracker
AppVersion={#AppVersion}
AppPublisher=Universidad Nacional de Colombia - TPI, equipo 77
AppPublisherURL=https://github.com/airtrackertpi/airtracker
AppSupportURL=https://github.com/airtrackertpi/airtracker/blob/main/docs/ideam-guides/instalacion-local.md
; Instalación por usuario: no pide permisos de administrador.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Air Tracker
DefaultGroupName=Air Tracker
DisableProgramGroupPage=yes
OutputDir={#OutputDir}
OutputBaseFilename=AirTracker-Setup-{#AppVersion}
SetupIconFile=air-tracker.ico
UninstallDisplayIcon={app}\air-tracker.ico
UninstallDisplayName=Air Tracker
InfoBeforeFile=requisitos.txt
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
ShowLanguageDialog=no
CloseApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"

[Files]
Source: "air-tracker.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "air-tracker.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "requisitos.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\compose.yml"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\env.template"; DestDir: "{app}"; Flags: ignoreversion
; Límites administrativos del DANE (MGN 2021); se cargan en el primer arranque.
Source: "{#DaneDir}\MGN_DPTO_POLITICO.*"; DestDir: "{app}\data\dane\MGN2021"; Flags: ignoreversion
Source: "{#DaneDir}\MGN_MPIO_POLITICO.*"; DestDir: "{app}\data\dane\MGN2021"; Flags: ignoreversion

[Icons]
Name: "{group}\Air Tracker"; Filename: "{#PowerShell}"; Parameters: "{#Launcher} start"; WorkingDir: "{app}"; IconFilename: "{app}\air-tracker.ico"; Comment: "Inicia Air Tracker y lo abre en el navegador"
Name: "{group}\Detener Air Tracker"; Filename: "{#PowerShell}"; Parameters: "{#Launcher} stop"; WorkingDir: "{app}"; IconFilename: "{app}\air-tracker.ico"; Comment: "Detiene Air Tracker (los datos se conservan)"
Name: "{group}\Configurar claves de Air Tracker"; Filename: "{#PowerShell}"; Parameters: "{#Launcher} configure"; WorkingDir: "{app}"; IconFilename: "{app}\air-tracker.ico"; Comment: "Claves de HYSPLIT y FIRMS, y puerto"
Name: "{group}\Diagnóstico de Air Tracker"; Filename: "{#PowerShell}"; Parameters: "{#Launcher} diagnose"; WorkingDir: "{app}"; IconFilename: "{app}\air-tracker.ico"; Comment: "Guarda un archivo con el estado para soporte (sin claves)"
Name: "{group}\Desinstalar Air Tracker"; Filename: "{uninstallexe}"
Name: "{userdesktop}\Air Tracker"; Filename: "{#PowerShell}"; Parameters: "{#Launcher} start"; WorkingDir: "{app}"; IconFilename: "{app}\air-tracker.ico"; Comment: "Inicia Air Tracker y lo abre en el navegador"; Tasks: desktopicon

[Run]
Filename: "{#PowerShell}"; Parameters: "{#Launcher} setup"; WorkingDir: "{app}"; Description: "Configurar las claves e iniciar Air Tracker"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\VERSION"

[Code]
function DockerAvailable(): Boolean;
var
  ResultCode: Integer;
begin
  Result := Exec(ExpandConstant('{cmd}'), '/c docker --version', '', SW_HIDE,
    ewWaitUntilTerminated, ResultCode) and (ResultCode = 0);
end;

function InitializeSetup(): Boolean;
var
  Br: String;
begin
  Result := True;
  Br := #13#10#13#10;
  if not DockerAvailable() then
    Result := MsgBox('No se encontró Docker en este computador.' + Br +
      'Air Tracker necesita Docker Desktop (u otro compatible) instalado y en ejecución. ' +
      'Puede continuar con la instalación e instalar Docker después, antes de abrir Air Tracker.' +
      Br + '¿Desea continuar?', mbConfirmation, MB_YESNO) = IDYES;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  // Versión de las imágenes de Docker que usará el lanzador.
  if CurStep = ssPostInstall then
    SaveStringToFile(ExpandConstant('{app}\VERSION'), '{#AppVersion}', False);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Params: String;
  ResultCode: Integer;
begin
  // Antes de borrar los archivos: elimina los contenedores. El lanzador pregunta
  // si se borran también los datos; en una desinstalación silenciosa los conserva.
  // (Se hace aquí y no en [UninstallRun] porque allí Check se evalúa al instalar.)
  if CurUninstallStep = usUninstall then
  begin
    // Aquí las comillas van sencillas ({#Launcher} las trae duplicadas para [Icons]).
    Params := '-NoProfile -ExecutionPolicy Bypass -File "' +
      ExpandConstant('{app}\air-tracker.ps1') + '" uninstall';
    if UninstallSilent() then
      Params := Params + ' -NoGui';
    if Exec(ExpandConstant('{#PowerShell}'), Params, ExpandConstant('{app}'), SW_HIDE,
      ewWaitUntilTerminated, ResultCode) then
      Log(Format('Contenedores de Air Tracker eliminados (código %d).', [ResultCode]))
    else
      Log('No se pudo ejecutar el lanzador para eliminar los contenedores.');
  end;
end;
