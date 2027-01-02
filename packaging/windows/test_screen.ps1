# 설치 창을 한국어와 영어로 띄워 글자가 깨지지 않는지 본다. 화면은 setup-screens에 남긴다 (GitHub의 일회용 Windows에서만)
$ErrorActionPreference = 'Stop'
if (-not $env:CI) { throw 'Run it in CI only.' }
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text;
public static class Win {
  public struct Rect { public int Left, Top, Right, Bottom; }
  delegate bool Each(IntPtr window, IntPtr data);
  [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent, Each each, IntPtr data);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int SendMessageW(IntPtr window, int message, IntPtr size, StringBuilder text);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr window, out Rect rect);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);
  public static string Texts(IntPtr parent) {
    var all = new List<string>();
    EnumChildWindows(parent, (window, data) => { var text = new StringBuilder(2000); SendMessageW(window, 13, (IntPtr)2000, text); all.Add(text.ToString()); return true; }, IntPtr.Zero);
    return string.Join("\n", all);
  }
}
'@
$makensis = (Get-Command makensis.exe -ErrorAction SilentlyContinue).Source
if (-not $makensis) { $makensis = Join-Path ${env:ProgramFiles(x86)} 'NSIS\makensis.exe' }
$out = (New-Item -ItemType Directory -Force setup-screens).FullName
$app = (New-Item -ItemType Directory -Force "$env:RUNNER_TEMP\setup-app").FullName
Set-Content "$app\PeerSend.exe" 'test'
foreach ($case in @(@('korean', 1042, '가까이 있거나 멀리 있는 컴퓨터와 휴대폰으로 파일을 바로 보냅니다.'), @('english', 1033, 'PeerSend sends files straight to computers and phones nearby or far away.'))) {
  $name, $language, $expected = $case
  $setup = "$env:RUNNER_TEMP\setup-$name.exe"
  & $makensis /V2 /DVERSION=0.0.0 "/DSOURCE=$app" "/DOUTPUT=$setup" "/DTEST_LANGUAGE=$language" packaging/windows/installer.nsi
  if ($LASTEXITCODE) { throw 'makensis failed' }
  $run = Start-Process $setup -PassThru
  try {
    $texts = ''
    for ($i = 0; $i -lt 60 -and -not $texts.Contains($expected); $i++) {
      Start-Sleep -Milliseconds 500
      $run.Refresh()
      if ($run.MainWindowHandle -ne 0) { $texts = [Win]::Texts($run.MainWindowHandle) -replace '\s+', ' ' }
    }
    if ($run.MainWindowHandle -ne 0) {
      $null = [Win]::SetForegroundWindow($run.MainWindowHandle)
      Start-Sleep 1
      $rect = New-Object Win+Rect
      $null = [Win]::GetWindowRect($run.MainWindowHandle, [ref]$rect)
      $picture = New-Object Drawing.Bitmap ($rect.Right - $rect.Left), ($rect.Bottom - $rect.Top)
      [Drawing.Graphics]::FromImage($picture).CopyFromScreen($rect.Left, $rect.Top, 0, 0, $picture.Size)
      $picture.Save("$out\$name.png")
    }
    if (-not $texts.Contains($expected)) { throw "$name window shows: $texts" }
  } finally { Stop-Process $run -Force -ErrorAction SilentlyContinue }
  "ok $name"
}
