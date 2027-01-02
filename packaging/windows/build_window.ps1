# dist/window에 창 프로그램(PeerSendWindow.exe)과 WebView2 설치 파일을 만든다. 컴파일러는 Windows에 들어 있는 .NET Framework의 것이다
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Out = Join-Path $Root "dist\window"
$Work = Join-Path ([IO.Path]::GetTempPath()) "peersend-webview2"
$Version = "1.0.4443.33"
$Hash = "a570cb0767db31c525040c4f889aa32cedbd71ff92d5fc2e0e98b85f9530d44b"

Remove-Item $Out, $Work -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $Out, $Work | Out-Null
$package = Join-Path $Work "webview2.zip"
Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$Version/microsoft.web.webview2.$Version.nupkg" -OutFile $package -UseBasicParsing
if ((Get-FileHash $package -Algorithm SHA256).Hash -ne $Hash) { throw "the WebView2 package is not the expected one" }
Expand-Archive $package (Join-Path $Work "package")
$library = Join-Path $Work "package\lib\net462"
Copy-Item "$library\Microsoft.Web.WebView2.Core.dll", "$library\Microsoft.Web.WebView2.WinForms.dll", "$Work\package\runtimes\win-x64\native\WebView2Loader.dll" $Out
Copy-Item "$Work\package\LICENSE.txt" "$Out\WebView2-LICENSE.txt"

& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 /optimize /warnaserror+ /target:winexe /platform:x64 "/out:$Out\PeerSendWindow.exe" `
    "/win32icon:$PSScriptRoot\PeerSend.ico" "/win32manifest:$PSScriptRoot\window.manifest" `
    /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll "/r:$Out\Microsoft.Web.WebView2.Core.dll" "/r:$Out\Microsoft.Web.WebView2.WinForms.dll" `
    "$Root\desktop\Window.cs"
if ($LASTEXITCODE) { throw "csc failed" }

# WebView2가 없는 Windows 10에서 설치 프로그램이 실행하는 Microsoft의 설치 파일
$setup = Join-Path $Root "dist\MicrosoftEdgeWebview2Setup.exe"
Invoke-WebRequest "https://go.microsoft.com/fwlink/p/?LinkId=2124703" -OutFile $setup -UseBasicParsing
$signature = Get-AuthenticodeSignature $setup
if ($signature.Status -ne "Valid" -or $signature.SignerCertificate.Subject -notmatch "O=Microsoft Corporation,") { throw "the WebView2 installer is not signed by Microsoft" }
Write-Host "Created $Out"
