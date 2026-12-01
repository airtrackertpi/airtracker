<#
.SYNOPSIS
    Lanzador de Air Tracker para la instalación local en Windows.

.DESCRIPTION
    Maneja los contenedores de deploy/compose.yml con Docker, que debe estar
    instalado (Docker Desktop u otro compatible). Lo usan el instalador y los
    accesos directos del menú Inicio. Guía: docs/ideam-guides/instalacion-local.md.

    Acciones:
      setup      Configura las claves (primera vez) e inicia la aplicación.
      start      Inicia Air Tracker y lo abre en el navegador.
      stop       Detiene Air Tracker (los datos se conservan).
      configure  Cambia las claves de HYSPLIT y FIRMS y el puerto.
      diagnose   Guarda el estado y los registros en un archivo para soporte.
      uninstall  Elimina los contenedores (lo llama el desinstalador).

.PARAMETER SnapshotPath
    Con configure: guarda una imagen PNG de la ventana de claves y la cierra
    sin guardar (para la documentación).

.PARAMETER NoGui
    Sin ventanas (pruebas automatizadas). Con configure, las claves y el puerto
    se pasan con -HysplitKey, -FirmsKey y -Port.
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('setup', 'start', 'stop', 'configure', 'diagnose', 'uninstall')]
    [string]$Action = 'start',
    [switch]$NoGui,
    [string]$HysplitKey,
    [string]$FirmsKey,
    [int]$Port = 0,
    # Guarda una imagen de la ventana de claves y la cierra (documentación).
    [string]$SnapshotPath
)

# Los errores de los comandos se revisan uno a uno ($LASTEXITCODE).
$ErrorActionPreference = 'Continue'
$AppDir = $PSScriptRoot
$EnvFile = Join-Path $AppDir '.env'
$TemplateFile = Join-Path $AppDir 'env.template'
$ComposeFile = Join-Path $AppDir 'compose.yml'
$VersionFile = Join-Path $AppDir 'VERSION'
$AppTitle = 'Air Tracker'
# El primer arranque descarga las imágenes y carga los límites del DANE.
$StartTimeoutSeconds = 1200
$DockerTimeoutSeconds = 240

if ($SnapshotPath -and -not [System.IO.Path]::IsPathRooted($SnapshotPath)) {
    $SnapshotPath = Join-Path (Get-Location).Path $SnapshotPath
}

if (-not $NoGui) {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    [System.Windows.Forms.Application]::EnableVisualStyles()
}

# --- Mensajes -----------------------------------------------------------------

function Show-Message {
    param([string]$Text, [ValidateSet('Info', 'Warning', 'Error')][string]$Kind = 'Info')
    Write-Host $Text
    if ($NoGui) { return }
    $icon = [System.Windows.Forms.MessageBoxIcon]::$(
        @{ Info = 'Information'; Warning = 'Warning'; Error = 'Error' }[$Kind])
    [void][System.Windows.Forms.MessageBox]::Show($Text, $AppTitle, 'OK', $icon)
}

function Confirm-Question {
    param([string]$Text)
    if ($NoGui) { return $false }
    $answer = [System.Windows.Forms.MessageBox]::Show(
        $Text, $AppTitle, 'YesNo', [System.Windows.Forms.MessageBoxIcon]::Question, 'Button2')
    return $answer -eq [System.Windows.Forms.DialogResult]::Yes
}

function Exit-WithError {
    param([string]$Text)
    Show-Message $Text 'Error'
    exit 1
}

# --- Archivo .env ---------------------------------------------------------------

function New-Secret {
    param([int]$Length = 40)
    $alphabet = 'abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    $bytes = New-Object byte[] $Length
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    return -join ($bytes | ForEach-Object { $alphabet[$_ % $alphabet.Length] })
}

function Write-EnvLines {
    param([string[]]$Lines)
    # UTF-8 sin BOM: Docker Compose no reconoce la primera variable si hay BOM.
    $encoding = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($EnvFile, (($Lines -join "`n") + "`n"), $encoding)
}

function Read-EnvLines {
    if (-not (Test-Path $EnvFile)) { return @() }
    return [System.IO.File]::ReadAllLines($EnvFile)
}

function Initialize-EnvFile {
    if (Test-Path $EnvFile) { return }
    if (-not (Test-Path $TemplateFile)) { Exit-WithError "Falta el archivo $TemplateFile. Reinstale Air Tracker." }
    $text = [System.IO.File]::ReadAllText($TemplateFile)
    $text = $text.Replace('__DJANGO_SECRET_KEY__', (New-Secret 50))
    $text = $text.Replace('__POSTGRES_PASSWORD__', (New-Secret 32))
    Write-EnvLines ($text.TrimEnd() -split "`r?`n")
}

function Get-EnvValue {
    param([string]$Name)
    foreach ($line in Read-EnvLines) {
        if ($line -match "^\s*$([regex]::Escape($Name))=(.*)$") { return $Matches[1].Trim() }
    }
    return ''
}

function Set-EnvValues {
    param([hashtable]$Values)
    $lines = [System.Collections.Generic.List[string]](Read-EnvLines)
    foreach ($name in $Values.Keys) {
        $newLine = "$name=$($Values[$name])"
        $index = -1
        for ($i = 0; $i -lt $lines.Count; $i++) {
            if ($lines[$i] -match "^\s*$([regex]::Escape($name))=") { $index = $i; break }
        }
        if ($index -ge 0) { $lines[$index] = $newLine } else { $lines.Add($newLine) }
    }
    # Quita las líneas vacías del final para no acumularlas.
    while ($lines.Count -gt 0 -and $lines[$lines.Count - 1].Trim() -eq '') { $lines.RemoveAt($lines.Count - 1) }
    Write-EnvLines $lines.ToArray()
}

function Get-AppPort {
    $value = Get-EnvValue 'HTTP_PORT'
    if ($value -match '^\d+$') { return [int]$value }
    return 8080
}

function Test-Configured {
    return (Test-Path $EnvFile) -and (Get-EnvValue 'HYSPLIT_API_KEY') -ne ''
}

# --- Ventana de claves --------------------------------------------------------------

function Show-KeysDialog {
    $form = New-Object System.Windows.Forms.Form
    $form.Text = "$AppTitle - Claves de los servicios"
    $form.StartPosition = 'CenterScreen'
    $form.FormBorderStyle = 'FixedDialog'
    $form.MaximizeBox = $false
    $form.MinimizeBox = $false
    $form.TopMost = $true
    $form.AutoScaleMode = 'Font'
    $form.Font = New-Object System.Drawing.Font('Segoe UI', 9)
    $form.ClientSize = New-Object System.Drawing.Size(560, 392)
    $iconPath = Join-Path $AppDir 'air-tracker.ico'
    if (Test-Path $iconPath) { $form.Icon = New-Object System.Drawing.Icon($iconPath) }

    $y = 16
    function Add-Label([string]$text, [int]$top, [bool]$bold = $false, [int]$height = 20) {
        $label = New-Object System.Windows.Forms.Label
        $label.Text = $text
        $label.Location = New-Object System.Drawing.Point(20, $top)
        $label.Size = New-Object System.Drawing.Size(520, $height)
        if ($bold) { $label.Font = New-Object System.Drawing.Font('Segoe UI', 9, [System.Drawing.FontStyle]::Bold) }
        $form.Controls.Add($label)
    }
    function Add-Link([string]$text, [string]$url, [int]$top) {
        $link = New-Object System.Windows.Forms.LinkLabel
        $link.Text = $text
        $link.Location = New-Object System.Drawing.Point(20, $top)
        $link.Size = New-Object System.Drawing.Size(520, 20)
        $link.Add_LinkClicked({ Start-Process $url }.GetNewClosure())
        $form.Controls.Add($link)
    }
    function Add-TextBox([string]$value, [int]$top) {
        $box = New-Object System.Windows.Forms.TextBox
        $box.Location = New-Object System.Drawing.Point(20, $top)
        $box.Size = New-Object System.Drawing.Size(520, 24)
        $box.Text = $value
        $box.UseSystemPasswordChar = $true
        $form.Controls.Add($box)
        return $box
    }

    Add-Label ('Las claves son personales de cada usuario o entidad. Se guardan solo en este ' +
        'computador (archivo .env de la carpeta de instalación).') $y $false 36
    $y += 46

    Add-Label 'Key de la READY Web API de HYSPLIT (NOAA) - obligatoria' $y $true
    $y += 22
    $hysplitBox = Add-TextBox (Get-EnvValue 'HYSPLIT_API_KEY') $y
    $y += 28
    Add-Label 'Se solicita a NOAA (ARL) por correo: arl.webmaster@noaa.gov.' $y
    $y += 20
    Add-Link 'Más información sobre la READY Web API' 'https://www.ready.noaa.gov/' $y
    $y += 34

    Add-Label 'MAP_KEY de FIRMS (NASA) - opcional, gratuita' $y $true
    $y += 22
    $firmsBox = Add-TextBox (Get-EnvValue 'FIRMS_MAP_KEY') $y
    $y += 28
    Add-Label 'Sin esta clave la aplicación funciona, pero no muestra los puntos de calor.' $y
    $y += 20
    Add-Link 'Solicitar la MAP_KEY de FIRMS' 'https://firms.modaps.eosdis.nasa.gov/api/map_key/' $y
    $y += 32

    $show = New-Object System.Windows.Forms.CheckBox
    $show.Text = 'Mostrar las claves'
    $show.Location = New-Object System.Drawing.Point(20, $y)
    $show.Size = New-Object System.Drawing.Size(200, 22)
    $show.Add_CheckedChanged({
            $hysplitBox.UseSystemPasswordChar = -not $show.Checked
            $firmsBox.UseSystemPasswordChar = -not $show.Checked
        })
    $form.Controls.Add($show)
    $y += 34

    $portLabel = New-Object System.Windows.Forms.Label
    $portLabel.Text = 'Puerto (cámbielo solo si 8080 ya está en uso)'
    $portLabel.Location = New-Object System.Drawing.Point(20, $y)
    $portLabel.Size = New-Object System.Drawing.Size(275, 20)
    $form.Controls.Add($portLabel)
    $portBox = New-Object System.Windows.Forms.NumericUpDown
    $portBox.Minimum = 1024
    $portBox.Maximum = 65535
    $portBox.Value = Get-AppPort
    $portBox.Location = New-Object System.Drawing.Point(300, ($y - 3))
    $portBox.Size = New-Object System.Drawing.Size(90, 24)
    $form.Controls.Add($portBox)

    $save = New-Object System.Windows.Forms.Button
    $save.Text = 'Guardar'
    $save.Location = New-Object System.Drawing.Point(354, 348)
    $save.Size = New-Object System.Drawing.Size(90, 30)
    $form.Controls.Add($save)
    $form.AcceptButton = $save

    $cancel = New-Object System.Windows.Forms.Button
    $cancel.Text = 'Cancelar'
    $cancel.Location = New-Object System.Drawing.Point(450, 348)
    $cancel.Size = New-Object System.Drawing.Size(90, 30)
    $cancel.DialogResult = [System.Windows.Forms.DialogResult]::Cancel
    $form.Controls.Add($cancel)
    $form.CancelButton = $cancel

    $save.Add_Click({
            if ($hysplitBox.Text.Trim() -eq '') {
                [void][System.Windows.Forms.MessageBox]::Show(
                    'Escriba la key de HYSPLIT: sin ella la aplicación no puede calcular trayectorias.',
                    $AppTitle, 'OK', [System.Windows.Forms.MessageBoxIcon]::Warning)
                return
            }
            if ($hysplitBox.Text.Trim() -match '\s' -or $firmsBox.Text.Trim() -match '\s') {
                [void][System.Windows.Forms.MessageBox]::Show(
                    'Las claves no pueden tener espacios. Revise que las copió completas.',
                    $AppTitle, 'OK', [System.Windows.Forms.MessageBoxIcon]::Warning)
                return
            }
            $form.DialogResult = [System.Windows.Forms.DialogResult]::OK
            $form.Close()
        })

    if ($SnapshotPath) {
        # Imagen de la ventana para la documentación; se cierra sin guardar.
        $form.Add_Shown({
                $image = New-Object System.Drawing.Bitmap($form.Width, $form.Height)
                $form.DrawToBitmap($image, (New-Object System.Drawing.Rectangle(0, 0, $form.Width, $form.Height)))
                $image.Save($SnapshotPath, [System.Drawing.Imaging.ImageFormat]::Png)
                $form.Close()
            })
    }
    if ($form.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { return $false }
    Set-EnvValues @{
        HYSPLIT_MODE    = 'live'
        HYSPLIT_API_KEY = $hysplitBox.Text.Trim()
        FIRMS_MAP_KEY   = $firmsBox.Text.Trim()
        HTTP_PORT       = [string][int]$portBox.Value
    }
    return $true
}

function Update-Keys {
    # La imagen para la documentación no crea ni cambia el .env.
    if ($SnapshotPath) { return Show-KeysDialog }
    Initialize-EnvFile
    if ($NoGui) {
        $values = @{ HYSPLIT_MODE = 'live' }
        if ($HysplitKey) { $values.HYSPLIT_API_KEY = $HysplitKey.Trim() }
        if ($FirmsKey) { $values.FIRMS_MAP_KEY = $FirmsKey.Trim() }
        if ($Port -gt 0) { $values.HTTP_PORT = [string]$Port }
        Set-EnvValues $values
        return $true
    }
    return Show-KeysDialog
}

# --- Docker ----------------------------------------------------------------------

function Test-DockerCli {
    return [bool](Get-Command docker -ErrorAction SilentlyContinue)
}

function Test-DockerEngine {
    # Por cmd para que la salida de error de docker no se vuelva error de PowerShell.
    cmd /c "docker info >nul 2>&1"
    return $LASTEXITCODE -eq 0
}

function Find-DockerDesktop {
    <# Docker Desktop se instala para todos (Archivos de programa) o por usuario. #>
    $candidates = @(
        (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe')
    )
    # También junto al docker.exe que esté en el PATH (...\resources\bin\docker.exe).
    $cli = Get-Command docker -ErrorAction SilentlyContinue
    if ($cli) {
        $root = Split-Path (Split-Path (Split-Path $cli.Source -Parent) -Parent) -Parent
        $candidates += (Join-Path $root 'Docker Desktop.exe')
    }
    return $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}

function Wait-Docker {
    if (-not (Test-DockerCli)) {
        Exit-WithError ("No se encontró Docker en este computador.`n`n" +
            'Air Tracker necesita Docker Desktop (u otro compatible, como Rancher Desktop) ' +
            'instalado y en ejecución. Instálelo y vuelva a intentar.')
    }
    if (Test-DockerEngine) { return }
    $desktop = Find-DockerDesktop
    if ($desktop) {
        Write-Host 'Abriendo Docker Desktop...'
        Start-Process $desktop
    }
    Write-Host 'Esperando a que Docker esté listo' -NoNewline
    $deadline = (Get-Date).AddSeconds($DockerTimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 3
        Write-Host '.' -NoNewline
        if (Test-DockerEngine) { Write-Host ''; return }
    }
    Write-Host ''
    Exit-WithError ('Docker está instalado, pero no responde. Ábralo (Docker Desktop u otro), ' +
        'espere a que diga que está en ejecución y vuelva a intentar.')
}

function Set-ImageVersion {
    # La versión de las imágenes la fija el instalador en el archivo VERSION.
    if (Test-Path $VersionFile) {
        $env:AIR_TRACKER_VERSION = ([System.IO.File]::ReadAllText($VersionFile)).Trim()
    }
}

function Invoke-Compose {
    <# Ejecuta docker compose mostrando su salida; devuelve el código de salida. #>
    param([string[]]$Arguments)
    Set-ImageVersion
    & docker compose --project-directory $AppDir -f $ComposeFile --env-file $EnvFile @Arguments | Out-Host
    return $LASTEXITCODE
}

function Get-ComposeOutput {
    <# Ejecuta docker compose y devuelve su salida (normal y de error) como texto. #>
    param([string[]]$Arguments)
    Set-ImageVersion
    $quoted = ($Arguments | ForEach-Object { "`"$_`"" }) -join ' '
    return cmd /c "docker compose --project-directory `"$AppDir`" -f `"$ComposeFile`" --env-file `"$EnvFile`" $quoted 2>&1"
}

function Test-WebRunning {
    return [bool](Get-ComposeOutput @('ps', '--status', 'running', '-q', 'web') |
            Where-Object { $_ -match '^[0-9a-f]{12,}$' })
}

function Test-PortFree {
    param([int]$Number)
    try {
        $listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Number)
        $listener.Start()
        $listener.Stop()
        return $true
    }
    catch { return $false }
}

function Test-AppHealthy {
    param([int]$Number)
    try {
        $response = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "http://localhost:$Number/api/health/"
        return $response.StatusCode -eq 200
    }
    catch { return $false }
}

# --- Acciones -------------------------------------------------------------------

function Start-App {
    if (-not (Test-Configured)) {
        Initialize-EnvFile
        if ($NoGui) { Exit-WithError 'Falta la key de HYSPLIT en .env (use la acción configure).' }
        if (-not (Show-KeysDialog)) {
            Show-Message ('Air Tracker no se inició porque falta la key de HYSPLIT. Puede ' +
                'configurarla con "Configurar claves de Air Tracker" en el menú Inicio.') 'Warning'
            exit 1
        }
    }
    Wait-Docker
    $appPort = Get-AppPort
    if (-not (Test-WebRunning) -and -not (Test-PortFree $appPort)) {
        Exit-WithError ("El puerto $appPort ya lo usa otro programa. Cámbielo con " +
            '"Configurar claves de Air Tracker" en el menú Inicio y vuelva a intentar.')
    }

    Write-Host ''
    Write-Host 'Iniciando Air Tracker. La primera vez descarga unos 2 GB y prepara la base de'
    Write-Host 'datos (límites del DANE), lo que puede tardar varios minutos. No cierre esta ventana.'
    Write-Host ''
    $started = (Invoke-Compose @('up', '-d', '--remove-orphans')) -eq 0
    if (-not $started) {
        # Un corte de red en la descarga o un servicio que tardó en arrancar: un
        # segundo intento retoma desde donde quedó.
        Write-Host ''
        Write-Host 'Reintentando en 15 segundos...'
        Start-Sleep -Seconds 15
        $started = (Invoke-Compose @('up', '-d', '--remove-orphans')) -eq 0
    }
    if (-not $started) {
        Exit-WithError ('No se pudo iniciar Air Tracker. Revise la conexión a internet y que Docker ' +
            'esté en ejecución. Si el problema sigue, use "Diagnóstico de Air Tracker" en el menú ' +
            'Inicio y envíe el archivo que genera.')
    }

    Write-Host 'Esperando a que la aplicación responda' -NoNewline
    $deadline = (Get-Date).AddSeconds($StartTimeoutSeconds)
    while (-not (Test-AppHealthy $appPort)) {
        if ((Get-Date) -gt $deadline) {
            Write-Host ''
            Exit-WithError ('Air Tracker no respondió a tiempo. Use "Diagnóstico de Air Tracker" ' +
                'en el menú Inicio y envíe el archivo que genera.')
        }
        Start-Sleep -Seconds 3
        Write-Host '.' -NoNewline
    }
    Write-Host ''
    $url = "http://localhost:$appPort/"
    Write-Host "Air Tracker está listo en $url"
    if (-not $NoGui) { Start-Process $url }
}

function Stop-App {
    if (-not (Test-DockerCli) -or -not (Test-DockerEngine)) {
        Show-Message 'Docker no está en ejecución, así que Air Tracker ya está detenido.'
        return
    }
    if ((Invoke-Compose @('stop')) -ne 0) { Exit-WithError 'No se pudo detener Air Tracker.' }
    Show-Message 'Air Tracker se detuvo. Sus corridas y datos se conservan.'
}

function Set-Keys {
    if ($SnapshotPath) { [void](Update-Keys); return }
    $wasRunning = (Test-DockerCli) -and (Test-DockerEngine) -and (Test-Path $EnvFile) -and (Test-WebRunning)
    if (-not (Update-Keys)) { return }
    if ($wasRunning) {
        Write-Host 'Aplicando la nueva configuración...'
        # Compose vuelve a crear los contenedores cuyo .env cambió.
        Start-App
    }
    else {
        Show-Message 'Configuración guardada. Se aplicará al iniciar Air Tracker.'
    }
}

function Invoke-Setup {
    <# Al terminar la instalación: pide las claves (ya llenas si es una actualización) e inicia. #>
    Initialize-EnvFile
    if (-not $NoGui) { [void](Show-KeysDialog) }
    if (-not (Test-Configured)) {
        Show-Message ('Air Tracker quedó instalado, pero falta la key de HYSPLIT. Configúrela con ' +
            '"Configurar claves de Air Tracker" en el menú Inicio.') 'Warning'
        return
    }
    Start-App
}

function Save-Diagnostics {
    $file = Join-Path ([Environment]::GetFolderPath('Desktop')) (
        'air-tracker-diagnostico-{0:yyyyMMdd-HHmm}.txt' -f (Get-Date))
    $report = New-Object System.Collections.Generic.List[string]
    $report.Add("Air Tracker - diagnóstico $(Get-Date -Format 'yyyy-MM-dd HH:mm')")
    $report.Add("Versión: $(if (Test-Path $VersionFile) { ([IO.File]::ReadAllText($VersionFile)).Trim() })")
    $report.Add("Windows: $([Environment]::OSVersion.VersionString)")
    $report.Add("Configurado: $(Test-Configured)  Puerto: $(if (Test-Path $EnvFile) { Get-AppPort })")
    if (Test-DockerCli) {
        $report.Add(''); $report.Add('== docker version ==')
        $report.AddRange([string[]](cmd /c 'docker version 2>&1'))
        if ((Test-DockerEngine) -and (Test-Path $EnvFile)) {
            $report.Add(''); $report.Add('== contenedores ==')
            $report.AddRange([string[]](Get-ComposeOutput @('ps', '-a')))
            $report.Add(''); $report.Add('== registros (últimas 300 líneas por servicio) ==')
            $report.AddRange([string[]](Get-ComposeOutput @('logs', '--no-color', '--tail', '300')))
        }
    }
    else { $report.Add('Docker no está instalado.') }
    # Por si acaso, nunca deja las claves en el archivo.
    $text = $report -join "`r`n"
    foreach ($name in 'HYSPLIT_API_KEY', 'FIRMS_MAP_KEY', 'POSTGRES_PASSWORD', 'DJANGO_SECRET_KEY') {
        $secret = if (Test-Path $EnvFile) { Get-EnvValue $name } else { '' }
        if ($secret) { $text = $text.Replace($secret, '***') }
    }
    [System.IO.File]::WriteAllText($file, $text, (New-Object System.Text.UTF8Encoding($true)))
    Show-Message "Se guardó el diagnóstico en:`n$file`n`nNo contiene sus claves."
}

function Remove-App {
    if (-not (Test-DockerCli) -or -not (Test-DockerEngine) -or -not (Test-Path $EnvFile)) {
        Write-Host 'Docker no está disponible: no se eliminan contenedores.'
        return
    }
    $deleteData = Confirm-Question ("¿Desea borrar también los datos de Air Tracker (histórico de " +
        "corridas y caché)?`n`nSi responde No, se conservan y vuelven a aparecer si instala " +
        'Air Tracker de nuevo.')
    $arguments = @('down', '--remove-orphans', '--rmi', 'all')
    if ($deleteData) { $arguments += '--volumes' }
    [void](Invoke-Compose $arguments)
    # Sin datos, el .env (contraseña de la base de datos) ya no sirve.
    if ($deleteData) { Remove-Item $EnvFile -Force -ErrorAction SilentlyContinue }
}

switch ($Action) {
    'setup' { Invoke-Setup }
    'start' { Start-App }
    'stop' { Stop-App }
    'configure' { Set-Keys }
    'diagnose' { Save-Diagnostics }
    'uninstall' { Remove-App }
}
