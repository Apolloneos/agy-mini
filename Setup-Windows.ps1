[CmdletBinding()]
param(
    [string]$ClaudeConfigDirectory = $(if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path ([Environment]::GetFolderPath('UserProfile')) '.claude' }),
    [ValidateSet(1, 2, 3)][int]$DefaultLevel,
    [switch]$ReplaceExisting,
    [switch]$OpenBrowserSetup
)

$ErrorActionPreference = 'Stop'

$agyProject = $PSScriptRoot
$agyExtension = Join-Path $agyProject 'extension'
$agyManifest = Join-Path $agyExtension 'manifest.json'
$agySource = Join-Path $agyProject 'claude-advisor/gemini-advisor'
$agyTarget = Join-Path $ClaudeConfigDirectory 'skills/gemini-advisor'
$agyFiles = @('SKILL.md', 'scripts/consult.py', 'scripts/advisor_bridge.py', 'scripts/delegation.py')

if (-not (Test-Path -LiteralPath $agyManifest -PathType Leaf)) {
    throw "Missing browser extension manifest: $agyManifest"
}
$agyVersionInfo = Get-Content -LiteralPath $agyManifest -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($agyName in $agyFiles) {
    if (-not (Test-Path -LiteralPath (Join-Path $agySource $agyName) -PathType Leaf)) {
        throw "Missing packaged skill file: $agyName"
    }
}

$agyPython = $null
foreach ($agyCandidate in @('python.exe', 'py.exe')) {
    if (-not (Get-Command $agyCandidate -ErrorAction SilentlyContinue)) { continue }
    $agyLeading = @()
    if ($agyCandidate -eq 'py.exe') { $agyLeading = @('-3') }
    try {
        $agyVersion = & $agyCandidate @agyLeading -c 'import sys; print(sys.version.split()[0]); sys.exit(sys.version_info < (3, 10))' 2>$null
        if ($LASTEXITCODE -eq 0) {
            $agyPython = $agyCandidate
            $agyPythonArgs = $agyLeading
            Write-Host "Python $agyVersion"
            break
        }
    } catch { continue }
}
if (-not $agyPython) {
    throw 'Python 3.10 or later is required. Install Python for Windows, then rerun setup.'
}

function Get-AgyHash([string]$FilePath) {
    $agyStream = [IO.File]::OpenRead($FilePath)
    $agySha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($agySha.ComputeHash($agyStream)) }
    finally {
        $agyStream.Dispose()
        $agySha.Dispose()
    }
}

$agyChanged = @()
foreach ($agyName in $agyFiles) {
    $agyInput = Join-Path $agySource $agyName
    $agyOutput = Join-Path $agyTarget $agyName
    if ((Test-Path -LiteralPath $agyOutput -PathType Leaf) -and
        (Get-AgyHash $agyInput) -ne (Get-AgyHash $agyOutput)) {
        $agyChanged += $agyName
    }
}
if ($agyChanged.Count) {
    if (-not $ReplaceExisting) {
        throw "This skill already has different files: $($agyChanged -join ', '). Review them, then rerun with -ReplaceExisting to back up and update."
    }
    $agyBackups = Join-Path $ClaudeConfigDirectory 'agy-mini-backups'
    $agyBackup = Join-Path $agyBackups ("gemini-advisor-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
    foreach ($agyName in $agyChanged) {
        $agyBackupFile = Join-Path $agyBackup $agyName
        New-Item -ItemType Directory -Path (Split-Path -Parent $agyBackupFile) -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $agyTarget $agyName) -Destination $agyBackupFile
    }
    Write-Host "Saved previous skill files to $agyBackup"
}

foreach ($agyName in $agyFiles) {
    $agyOutput = Join-Path $agyTarget $agyName
    if ((Test-Path -LiteralPath $agyOutput -PathType Leaf) -and $agyName -notin $agyChanged) { continue }
    New-Item -ItemType Directory -Path (Split-Path -Parent $agyOutput) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $agySource $agyName) -Destination $agyOutput -Force
}
$agyConsult = Join-Path $agyTarget 'scripts/consult.py'
if ($PSBoundParameters.ContainsKey('DefaultLevel')) {
    & $agyPython @agyPythonArgs -B $agyConsult --set-level $DefaultLevel
} else {
    & $agyPython @agyPythonArgs -B $agyConsult --show-level
}
if ($LASTEXITCODE -ne 0) { throw 'The skill was copied, but its local settings could not be verified.' }

Write-Host "Installed Agy Mini $($agyVersionInfo.version) Claude Code skill in $agyTarget"
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    Write-Warning 'Claude Code is not on PATH yet. Install it and configure the existing provider before testing.'
}
Write-Host "Browser: open edge://extensions, enable Developer mode, and Load unpacked: $agyExtension"
Write-Host 'Use the same Edge profile for the extension and Gemini sign-in. Reload skills or restart Claude Code.'
if ($OpenBrowserSetup) {
    Start-Process -FilePath 'explorer.exe' -ArgumentList ('"' + $agyExtension + '"')
    $agyEdge = @($env:ProgramFiles, [Environment]::GetEnvironmentVariable('ProgramFiles(x86)'), $env:LOCALAPPDATA) |
        Where-Object { $_ } | ForEach-Object { Join-Path $_ 'Microsoft/Edge/Application/msedge.exe' } |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    if ($agyEdge) { Start-Process -FilePath $agyEdge -ArgumentList 'edge://extensions/' }
    else { Write-Warning 'Edge executable not found. Open your browser extension manager manually.' }
}

