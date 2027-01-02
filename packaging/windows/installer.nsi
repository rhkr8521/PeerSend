; makensis -DVERSION=2.0.0 -DSOURCE=<PyInstaller 결과 폴더의 절대 경로> -DOUTPUT=<PeerSend-Setup.exe의 절대 경로> installer.nsi
; 조용히 설치: PeerSend-Setup.exe /S
; 이 파일은 BOM이 있는 UTF-8로 저장한다. BOM이 없으면 Windows의 makensis가 한글을 깨뜨린다
Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"
!include "WinVer.nsh"

!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PeerSend"
!define OLD "Software\Microsoft\Windows\CurrentVersion\Uninstall\{9E3911B7-1F0D-4A0C-9A02-2D9A6A708521}_is1"
!define LINK "Software\Classes\peersend"
Name "PeerSend"
OutFile "${OUTPUT}"
InstallDir "$PROGRAMFILES64\PeerSend"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
ManifestDPIAware true
BrandingText "PeerSend ${VERSION}"

!define MUI_ICON "PeerSend.ico"
!define MUI_UNICON "PeerSend.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "installer.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "installer.bmp"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TEXT "$(WelcomeText)"
!define MUI_FINISHPAGE_TEXT "$(FinishText)"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION Open
!define MUI_FINISHPAGE_RUN_TEXT "$(RunText)"
!define MUI_FINISHPAGE_SHOWREADME
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION DesktopShortcut
!define MUI_FINISHPAGE_SHOWREADME_TEXT "$(ShortcutText)"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "Korean"

LangString WelcomeText ${LANG_ENGLISH} "PeerSend sends files straight to computers and phones nearby or far away."
LangString WelcomeText ${LANG_KOREAN} "가까이 있거나 멀리 있는 컴퓨터와 휴대폰으로 파일을 바로 보냅니다."
LangString FinishText ${LANG_ENGLISH} "PeerSend is installed."
LangString FinishText ${LANG_KOREAN} "설치했습니다."
LangString ShortcutText ${LANG_ENGLISH} "Create a desktop shortcut"
LangString ShortcutText ${LANG_KOREAN} "바탕 화면에 바로 가기 만들기"
LangString RunText ${LANG_ENGLISH} "Open PeerSend"
LangString RunText ${LANG_KOREAN} "PeerSend 열기"
LangString Unsupported ${LANG_ENGLISH} "PeerSend needs 64-bit Windows 10 or later."
LangString Unsupported ${LANG_KOREAN} "64비트 Windows 10 이상에서 쓸 수 있습니다."
LangString StopFailed ${LANG_ENGLISH} "The running PeerSend could not be stopped. Restart the computer and try again."
LangString StopFailed ${LANG_KOREAN} "실행 중인 PeerSend를 멈추지 못했습니다. 컴퓨터를 다시 시작한 뒤 시도하세요."

VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=${LANG_ENGLISH} "ProductName" "PeerSend"
VIAddVersionKey /LANG=${LANG_ENGLISH} "FileDescription" "PeerSend Setup"
VIAddVersionKey /LANG=${LANG_ENGLISH} "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=${LANG_ENGLISH} "LegalCopyright" "rhkr8521"

; 끝난 프로그램이 파일을 놓을 때까지 기다린다. 기다리지 않으면 조용히 설치할 때 그 파일만 옛것으로 남는다
!macro WaitUnlocked NAME
  ${If} ${FileExists} "$INSTDIR\${NAME}"
    StrCpy $1 0
    ${Do}
      ClearErrors
      FileOpen $0 "$INSTDIR\${NAME}" a
      ${IfNot} ${Errors}
        FileClose $0
        ${ExitDo}
      ${EndIf}
      IntOp $1 $1 + 1
      ${If} $1 > 60
        MessageBox MB_ICONSTOP "$(StopFailed)" /SD IDOK
        SetErrorLevel 1
        Abort
      ${EndIf}
      Sleep 250
    ${Loop}
  ${EndIf}
!macroend

; 켜져 있으면 파일을 잡고 있으므로 닫는다
!macro StopRunning
  nsExec::Exec '"$SYSDIR\taskkill.exe" /F /IM PeerSend.exe'
  Pop $0
  !insertmacro WaitUnlocked "PeerSend.exe"
!macroend

!macro CloseFirewall
  nsExec::Exec '"$SYSDIR\netsh.exe" advfirewall firewall delete rule name="PeerSend" program="$INSTDIR\PeerSend.exe"'
  Pop $0
!macroend

; 1.x는 다른 설치 프로그램으로 깔렸다. 남겨 두면 목록에 두 개로 보이고 옛 파일이 섞이므로 먼저 지운다
!macro RemoveOld
  ReadRegStr $0 HKLM "${OLD}" "UninstallString"
  ${If} $0 != ""
    ExecWait '$0 /VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
    StrCpy $1 0
    ${Do}
      ReadRegStr $0 HKLM "${OLD}" "UninstallString"  ; 지우는 일은 뒤에서 이어지므로 끝날 때까지 본다
      ${If} $0 == ""
        ${ExitDo}
      ${EndIf}
      IntOp $1 $1 + 1
      ${If} $1 > 240
        MessageBox MB_ICONSTOP "$(StopFailed)" /SD IDOK
        SetErrorLevel 1
        Abort
      ${EndIf}
      Sleep 250
    ${Loop}
  ${EndIf}
!macroend

Function DesktopShortcut
  CreateShortcut "$DESKTOP\PeerSend.lnk" "$INSTDIR\PeerSend.exe"
FunctionEnd

; 설치는 관리자 권한으로 하지만 프로그램은 쓰던 사용자로 연다
Function Open
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\PeerSend.exe"'
FunctionEnd

Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "$(Unsupported)" /SD IDOK
    SetErrorLevel 1
    Quit
  ${EndIf}
  ; 지울 때 폴더를 통째로 지우므로 위치는 바꿀 수 없다
  StrCpy $INSTDIR "$PROGRAMFILES64\PeerSend"
  SetShellVarContext all
  SetRegView 64
FunctionEnd

Function un.onInit
  StrCpy $INSTDIR "$PROGRAMFILES64\PeerSend"
  SetShellVarContext all
  SetRegView 64
FunctionEnd

Section
  !insertmacro StopRunning
  StrCpy $R0 0
  ${If} ${FileExists} "$DESKTOP\PeerSend.lnk"
    StrCpy $R0 1
  ${EndIf}
  !insertmacro RemoveOld
  RMDir /r "$INSTDIR\_internal"
  SetOutPath "$INSTDIR"
  File /r "${SOURCE}\*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\PeerSend.lnk" "$INSTDIR\PeerSend.exe"
  ${If} $R0 == 1
    Call DesktopShortcut
  ${EndIf}
  ; 집이나 회사 네트워크에서 다른 기기가 파일을 보낼 수 있게 한다. 공용 네트워크는 열지 않는다
  !insertmacro CloseFirewall
  nsExec::Exec '"$SYSDIR\netsh.exe" advfirewall firewall add rule name="PeerSend" dir=in action=allow program="$INSTDIR\PeerSend.exe" profile=private,domain'
  Pop $0
  ; 웹사이트의 "PeerSend 열기"
  WriteRegStr HKLM "${LINK}" "" "URL:PeerSend"
  WriteRegStr HKLM "${LINK}" "URL Protocol" ""
  WriteRegStr HKLM "${LINK}\DefaultIcon" "" "$INSTDIR\PeerSend.exe,0"
  WriteRegStr HKLM "${LINK}\shell\open\command" "" '"$INSTDIR\PeerSend.exe" "%1"'
  WriteRegStr HKLM "${KEY}" "DisplayName" "PeerSend"
  WriteRegStr HKLM "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${KEY}" "Publisher" "rhkr8521"
  WriteRegStr HKLM "${KEY}" "DisplayIcon" "$INSTDIR\PeerSend.exe"
  WriteRegStr HKLM "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKLM "${KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKLM "${KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKLM "${KEY}" "EstimatedSize" $0
SectionEnd

; 받은 파일과 설정은 그대로 둔다
Section "Uninstall"
  !insertmacro StopRunning
  Delete "$SMPROGRAMS\PeerSend.lnk"
  Delete "$DESKTOP\PeerSend.lnk"
  !insertmacro CloseFirewall
  RMDir /r "$INSTDIR"
  DeleteRegKey HKLM "${LINK}"
  DeleteRegKey HKLM "${KEY}"
SectionEnd
