# GitHub의 일회용 Windows에서만 쓴다: 공개된 버전 위에 설치, 켜진 채로 업데이트, 제거
$ErrorActionPreference = 'Stop'
if (-not $env:CI) { throw 'This changes the computer. Run it in CI only.' }
$setup = Resolve-Path dist/windows/PeerSend-Setup.exe
$folder = "$env:ProgramFiles\PeerSend"
$list = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
$old = "$list\{9E3911B7-1F0D-4A0C-9A02-2D9A6A708521}_is1"

function Install($file, [string[]]$options) {
  $run = Start-Process $file -ArgumentList $options -PassThru
  $null = $run.Handle
  if (-not $run.WaitForExit(180000) -or $run.ExitCode) { throw "$file $options -> $($run.ExitCode)" }
}

curl.exe -fsSL --retry 5 -o published.exe https://api-bucket.rhkr8521.com/peersend/download/windows/x64/PeerSend-Setup.exe
if ($LASTEXITCODE) { throw 'could not download the published version' }
if ((Get-Item published.exe).VersionInfo.FileDescription -match 'PeerSend Setup' -and (Get-Item published.exe).VersionInfo.Comments -match 'Inno') {
  Install "$PWD\published.exe" '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/TASKS=desktopicon'
  if (-not (Test-Path $old)) { throw 'the old version was not registered' }
} else {
  Install "$PWD\published.exe" '/S'
}
$settings = "$env:USERPROFILE\.peersend-web.json"
Set-Content $settings '{"name": "kept"}'
Set-Content "$folder\_internal\old-library.dll" 'old'

Install $setup '/S'
if (Test-Path $old) { throw 'the old version is still registered' }
if (Test-Path "$folder\unins000.exe") { throw 'the old uninstaller was left behind' }
if (Test-Path "$folder\_internal\old-library.dll") { throw 'an old library was left behind' }
$entry = Get-ItemProperty "$list\PeerSend"
$version = [regex]::Match((Get-Content engine/version.py -Raw), 'ENGINE_VERSION = "([^"]+)"').Groups[1].Value
if ($entry.DisplayVersion -ne $version -or (Get-Item "$folder\PeerSend.exe").VersionInfo.ProductVersion -ne $version) { throw 'wrong version' }
if ((Get-ItemPropertyValue 'HKLM:\SOFTWARE\Classes\peersend\shell\open\command' '(default)') -ne "`"$folder\PeerSend.exe`" `"%1`"") { throw 'links do not open PeerSend' }
foreach ($shortcut in "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\PeerSend.lnk", "$env:PUBLIC\Desktop\PeerSend.lnk") {
  if (-not (Test-Path $shortcut)) { throw "$shortcut is missing" }
}
$rule = Get-NetFirewallRule -DisplayName PeerSend
if (@($rule).Count -ne 1 -or "$($rule.Profile)" -match 'Public|Any') { throw "firewall: $($rule.Profile)" }
'ok installed over the published version'

python tests/smoke_program.py "$folder/PeerSend.exe".Replace('\', '/')
if ($LASTEXITCODE) { throw 'the program does not work' }

Start-Process "$folder\PeerSend.exe"
Start-Sleep 8
if (-not (Get-Process PeerSendWindow -ErrorAction SilentlyContinue)) { throw 'PeerSend did not start' }
Install $setup '/S'
if (@(Get-NetFirewallRule -DisplayName PeerSend).Count -ne 1) { throw 'the firewall rule was added twice' }
'ok updated while running'

Start-Process "$folder\PeerSend.exe"
Start-Sleep 5
Set-ItemProperty HKCU:\Software\Microsoft\Windows\CurrentVersion\Run PeerSend 'test'
Start-Process "$folder\uninstall.exe" -ArgumentList '/S', "_?=$folder" -Wait
Remove-Item "$folder\uninstall.exe", $folder -ErrorAction SilentlyContinue
foreach ($left in $folder, "$list\PeerSend", 'HKLM:\SOFTWARE\Classes\peersend', "$env:PUBLIC\Desktop\PeerSend.lnk") {
  if (Test-Path $left) { throw "$left was left behind" }
}
if (Get-NetFirewallRule -DisplayName PeerSend -ErrorAction SilentlyContinue) { throw 'the firewall rule was left behind' }
if (-not (Test-Path $settings)) { throw 'the settings were deleted' }
if ((Get-ItemProperty HKCU:\Software\Microsoft\Windows\CurrentVersion\Run).PeerSend) { throw 'it would still open at login' }
'ok uninstalled, settings kept'
