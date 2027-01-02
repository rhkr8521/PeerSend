param(
    [string]$OutputDir = ""
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Resolve-Path (Join-Path $ScriptDir "..\..")

if ([string]::IsNullOrWhiteSpace($OutputDir)) {
    $OutputDir = Join-Path $RootDir "dist\windows"
}

$SpecPath = Join-Path $ScriptDir "PeerSendStandalone.spec"
$BuildDir = Join-Path $OutputDir "build"
$DistDir = Join-Path $OutputDir "dist"
$AppDir = Join-Path $DistDir "PeerSend"
$InstallerScript = Join-Path $ScriptDir "installer.nsi"
$VersionPath = Join-Path $RootDir "engine\version.py"

function Get-PeerSendVersion {
    param(
        [Parameter(Mandatory = $true)][string]$VersionFile
    )

    if (-not (Test-Path $VersionFile)) {
        return "1.0.0"
    }

    $content = Get-Content -Path $VersionFile -Raw
    $match = [regex]::Match($content, 'ENGINE_VERSION\s*=\s*"([^"]+)"')
    if ($match.Success) {
        return $match.Groups[1].Value
    }
    return "1.0.0"
}

function Resolve-MakeNsis {
    $command = Get-Command makensis.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $path = Join-Path ${env:ProgramFiles(x86)} "NSIS\makensis.exe"
    if (Test-Path $path) { return $path }
    return $null
}

if (-not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
    throw "pyinstaller is not installed. Run: python -m pip install pyinstaller"
}

Push-Location $RootDir
try {
    $appVersion = Get-PeerSendVersion -VersionFile $VersionPath

    # Always rebuild the screen so that an old one is never packaged
    Push-Location (Join-Path $RootDir "web")
    try {
        npm ci --no-fund
        if ($LASTEXITCODE) { throw "npm ci failed" }
        npm run build
        if ($LASTEXITCODE) { throw "npm run build failed" }
    }
    finally {
        Pop-Location
    }

    Remove-Item $BuildDir, $DistDir -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force -Path $BuildDir, $DistDir | Out-Null

    & (Join-Path $ScriptDir "build_window.ps1")

    pyinstaller --noconfirm --clean `
        --distpath $DistDir `
        --workpath $BuildDir `
        $SpecPath
    if ($LASTEXITCODE) { throw "pyinstaller failed" }

    Write-Host "Created standalone Windows app:"
    Write-Host "  $AppDir"

    $makensis = Resolve-MakeNsis
    if ($makensis) {
        $setup = Join-Path $OutputDir "PeerSend-Setup.exe"
        & $makensis /V2 "/DVERSION=$appVersion" "/DSOURCE=$AppDir" "/DOUTPUT=$setup" "/DWEBVIEW2=$(Join-Path $RootDir "dist\MicrosoftEdgeWebview2Setup.exe")" $InstallerScript
        if ($LASTEXITCODE) { throw "makensis failed" }
        Write-Host "Created Windows installer:"
        Write-Host "  $setup"
    }
    else {
        Write-Warning "NSIS was not found. The app is ready, but the installer was not built. Install it with: choco install nsis"
    }
}
finally {
    Pop-Location
}
