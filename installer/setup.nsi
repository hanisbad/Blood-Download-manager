; Per-user setup. Compile via build.ps1.
Unicode true
RequestExecutionLevel user
ManifestDPIAware true
SetCompressor /SOLID zlib
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"
!include "StrFunc.nsh"
${Using:StrFunc} StrRep

!define PRODUCT "Blood Download Manager"
!ifdef TESTDIR
  !define HOME "${TESTDIR}"
  !define LINK "$INSTDIR\Blood Test.lnk"
  !define SOFTWARE "Software\BloodDMSetupTests"
  !define PORTABLE "${TESTDIR}-portable"
!else
  !define HOME "$LOCALAPPDATA\Programs\${PRODUCT}"
  !define LINK "$SMPROGRAMS\${PRODUCT}.lnk"
  !define SOFTWARE "Software"
  !define PORTABLE "$LOCALAPPDATA\${PRODUCT}"
!endif
!define APPKEY "${SOFTWARE}\Microsoft\Windows\CurrentVersion\Uninstall\BloodDM"
!define CHROME "${SOFTWARE}\Google\Chrome\NativeMessagingHosts\org.blooddm.bridge"
!define FIREFOX "${SOFTWARE}\Mozilla\NativeMessagingHosts\org.blooddm.bridge"
Name "${PRODUCT}"
OutFile "${STAGE}\BloodDM.exe"
BrandingText "Blood  ${VERSION}   /   x64"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${PRODUCT}"
VIAddVersionKey "FileDescription" "${PRODUCT} Setup"
VIAddVersionKey "LegalCopyright" "Copyright © Blood Download Manager contributors"
VIAddVersionKey "FileVersion" "${VERSION}"

Var RequestedLang
Var Layout
Var CanKeep
Var ClassicBox
Var ModernBox
Var KeepBox
Var ClassicImage
Var ModernImage
Var ClassicPicture
Var ModernPicture
Var Theme
Var ThemeBox
Var CatIcon
Var BloodIcon
Var ShortcutIcon
Var Chrome
Var Firefox
Var ChromeBox
Var FirefoxBox
Var Upgrade
Var FinishText
!define MUI_ICON "..\src\assets\blooddm.ico"
!define MUI_UNICON "..\src\assets\blooddm.ico"
!define MUI_LANGDLL_ALLLANGUAGES
!define MUI_LANGDLL_WINDOWTITLE "${PRODUCT}"
!define MUI_LANGDLL_INFO "Language"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${STAGE}\finish-neutral.bmp"
!define MUI_FINISHPAGE_RUN "$INSTDIR\BloodDM.exe"
!ifdef TESTDIR
  !define MUI_FINISHPAGE_RUN_NOTCHECKED
!endif
!define MUI_FINISHPAGE_LINK "$(Guide)"
!define GUIDE_PATH "$INSTDIR\docs\$(GuideFile)"
!define MUI_FINISHPAGE_LINK_LOCATION "${GUIDE_PATH}"
!define MUI_FINISHPAGE_LINK_COLOR "1747A2"
!define MUI_FINISHPAGE_TITLE "$(MUI_TEXT_FINISH_TITLE)"
!define MUI_FINISHPAGE_TEXT "$FinishText"
!define MUI_FINISHPAGE_TEXT_LARGE

Page custom LayoutPage LayoutLeave
Page custom BrowserPage BrowserLeave
!insertmacro MUI_PAGE_INSTFILES
!define MUI_PAGE_CUSTOMFUNCTION_SHOW FinishArtwork
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!include "${STAGE}\languages.nsh"
!include "${STAGE}\files.nsh"
!insertmacro MUI_RESERVEFILE_LANGDLL

!macro Fail message
  MessageBox MB_ICONSTOP|MB_OK "${message}" /SD IDOK
  SetErrorLevel 2
  Abort
!macroend

; Avoid writing files or removing assets through a directory junction.
!macro CheckDirectory path
  System::Call 'kernel32::GetFileAttributesW(w "${path}") i.r0'
  ${If} $0 != -1
    IntOp $0 $0 & 0x410
    ${If} $0 != 16
      !insertmacro Fail "$(Unsafe)$\r$\n${path}"
    ${EndIf}
  ${EndIf}
!macroend

!macro CheckInstall
  !insertmacro CheckDirectory "$INSTDIR"
  !insertmacro CheckDirectory "$INSTDIR\chrome"
  !insertmacro CheckDirectory "$INSTDIR\firefox"
  !insertmacro CheckDirectory "$INSTDIR\locales"
  !insertmacro CheckDirectory "$INSTDIR\notices"
  !insertmacro CheckDirectory "$INSTDIR\docs"
  ${If} ${FileExists} "$INSTDIR\BloodDM.exe"
    System::Call 'kernel32::CreateFileW(w "$INSTDIR\BloodDM.exe", i 0x40000000, i 0, p 0, i 3, i 0, p 0) p.r0'
    ${If} $0 == -1
      !insertmacro Fail "$(Busy)"
    ${EndIf}
    System::Call 'kernel32::CloseHandle(p r0)'
  ${EndIf}
!macroend

Function .onInit
  SetRegView 64
  StrCpy $INSTDIR "${HOME}"
  ${IfNot} ${RunningX64}
    !insertmacro Fail "${PRODUCT} requires Windows x64."
  ${EndIf}
  ReadRegStr $0 HKCU "${APPKEY}" "InstallLocation"
  StrCpy $Upgrade 0
  ${If} $0 == $INSTDIR
    StrCpy $Upgrade 1
    ReadRegDWORD $0 HKCU "${APPKEY}" "Language"
    ${If} $0 != ""
      StrCpy $LANGUAGE $0
    ${EndIf}
  ${ElseIf} $0 != ""
  ${OrIf} ${FileExists} "$INSTDIR\*.*"
    !insertmacro Fail "$(Unsafe)$\r$\n$INSTDIR"
  ${EndIf}
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} "$R0" "/LANG=" $RequestedLang
  ${If} ${Errors}
    !insertmacro MUI_LANGDLL_DISPLAY
  ${Else}
    Call SetRequestedLanguage
  ${EndIf}
  StrCpy $CanKeep 0
  ${If} $Upgrade == 1
  ${OrIf} ${FileExists} "${PORTABLE}\queue.json"
    StrCpy $CanKeep 1
  ${EndIf}
  ClearErrors
  ${GetOptions} "$R0" "/LAYOUT=" $Layout
  ${If} ${Errors}
    StrCpy $Layout "classic"
    ${If} $CanKeep == 1
      StrCpy $Layout "keep"
    ${EndIf}
  ${ElseIf} $Layout == "keep"
    StrCpy $CanKeep 1
  ${ElseIf} $Layout == "classic"
    StrCpy $Layout "classic"
  ${ElseIf} $Layout == "modern"
    StrCpy $Layout "modern"
  ${Else}
    SetErrorLevel 3
    Abort
  ${EndIf}
  ClearErrors
  ${GetOptions} "$R0" "/THEME=" $Theme
  ${If} ${Errors}
    StrCpy $Theme "keep"
    ${If} $CanKeep == 0
      StrCpy $Theme "blood"
    ${EndIf}
  ${ElseIf} $Theme == "neutral"
    StrCpy $Theme "neutral"
  ${ElseIf} $Theme == "blood"
    StrCpy $Theme "blood"
  ${ElseIf} $Theme == "keep"
    StrCpy $Theme "keep"
  ${Else}
    SetErrorLevel 3
    Abort
  ${EndIf}
  StrCpy $Chrome 0
  StrCpy $Firefox 0
  ClearErrors
  ${GetOptions} "$R0" "/BROWSER=" $0
  ${If} ${Errors}
    ${If} $Upgrade == 1
      ReadRegDWORD $Chrome HKCU "${APPKEY}" "Chrome"
      ReadRegDWORD $Firefox HKCU "${APPKEY}" "Firefox"
    ${EndIf}
  ${ElseIf} $0 == "both"
    StrCpy $Chrome 1
    StrCpy $Firefox 1
  ${ElseIf} $0 == "chrome"
    StrCpy $Chrome 1
  ${ElseIf} $0 == "firefox"
    StrCpy $Firefox 1
  ${ElseIf} $0 != "none"
    SetErrorLevel 3
    Abort
  ${EndIf}
FunctionEnd

Function PickClassic
  Pop $0
  SendMessage $ClassicBox 0xF5 0 0
  ${NSD_SetFocus} $ClassicBox
FunctionEnd

Function PickModern
  Pop $0
  SendMessage $ModernBox 0xF5 0 0
  ${NSD_SetFocus} $ModernBox
FunctionEnd

; Until someone opts into graphic artwork, use only the cat in both previews.
Function RefreshPreview
  ; Clearing an SS_BITMAP first collapses its bounds to zero. Replace the
  ; image in place and release the previous handle only after the swap.
  StrCpy $3 $ClassicImage
  StrCpy $4 $ModernImage
  StrCpy $0 "neutral"
  StrCpy $1 $CatIcon
  ${If} $Theme == "blood"
    StrCpy $0 "blood"
    StrCpy $1 $BloodIcon
  ${EndIf}
  ${NSD_SetStretchedBitmap} $ClassicPicture "$PLUGINSDIR\classic-$0.bmp" $ClassicImage
  ${NSD_SetStretchedBitmap} $ModernPicture "$PLUGINSDIR\modern-$0.bmp" $ModernImage
  ${NSD_FreeBitmap} $3
  ${NSD_FreeBitmap} $4
  SendMessage $HWNDPARENT 0x80 0 $1
  SendMessage $HWNDPARENT 0x80 1 $1
  GetDlgItem $2 $HWNDPARENT 1039
  SendMessage $2 0x170 $1 0
FunctionEnd

Function ChangeTheme
  Pop $0
  SendMessage $ThemeBox 0x147 0 0 $0
  ${If} $0 == 0
    StrCpy $Theme "neutral"
  ${ElseIf} $0 == 1
    StrCpy $Theme "blood"
  ${Else}
    StrCpy $Theme "keep"
  ${EndIf}
  Call RefreshPreview
FunctionEnd

Function FinishArtwork
  ${If} $Theme == "blood"
    StrCpy $3 $mui.FinishPage.Image.Bitmap
    ${NSD_SetStretchedBitmap} $mui.FinishPage.Image "$PLUGINSDIR\finish-blood.bmp" $mui.FinishPage.Image.Bitmap
    ${NSD_FreeBitmap} $3
  ${EndIf}
FunctionEnd

; The screenshot and description are also click targets for the radio buttons.
Function LayoutPage
  !insertmacro MUI_HEADER_TEXT "$(LayoutTitle)" "$(LayoutHint)"
  nsDialogs::Create 1018
  Pop $0
  ${If} $0 == error
    Abort
  ${EndIf}
  InitPluginsDir
  ${If} $CatIcon == ""
    File "/oname=$PLUGINSDIR\cat.ico" "..\src\assets\blooddm.ico"
    File "/oname=$PLUGINSDIR\blood.ico" "..\src\assets\red.ico"
    File "/oname=$PLUGINSDIR\classic-neutral.bmp" "${STAGE}\classic-neutral.bmp"
    File "/oname=$PLUGINSDIR\modern-neutral.bmp" "${STAGE}\modern-neutral.bmp"
    File "/oname=$PLUGINSDIR\classic-blood.bmp" "${STAGE}\classic-blood.bmp"
    File "/oname=$PLUGINSDIR\modern-blood.bmp" "${STAGE}\modern-blood.bmp"
    File "/oname=$PLUGINSDIR\finish-blood.bmp" "${STAGE}\finish-blood.bmp"
    System::Call 'user32::LoadImageW(p 0,w "$PLUGINSDIR\cat.ico",i 1,i 0,i 0,i 0x50)p.r0'
    StrCpy $CatIcon $0
    System::Call 'user32::LoadImageW(p 0,w "$PLUGINSDIR\blood.ico",i 1,i 0,i 0,i 0x50)p.r0'
    StrCpy $BloodIcon $0
  ${EndIf}
  ${NSD_CreateBitmap} 0 0u 48% 68u ""
  Pop $ClassicPicture
  ${NSD_OnClick} $ClassicPicture PickClassic
  ${NSD_CreateBitmap} 52% 0u 48% 68u ""
  Pop $ModernPicture
  ${NSD_OnClick} $ModernPicture PickModern
  ${NSD_CreateFirstRadioButton} 0 70u 48% 14u "$(Classic)"
  Pop $ClassicBox
  ${NSD_CreateAdditionalRadioButton} 52% 70u 48% 14u "$(Modern)"
  Pop $ModernBox
  ${If} $CanKeep == 1
    ${NSD_CreateAdditionalRadioButton} 0 106u 100% 13u "$(KeepLayout)"
    Pop $KeepBox
  ${EndIf}
  ${NSD_CreateLabel} 0 85u 48% 21u "$(ClassicHint)"
  Pop $0
  ${NSD_OnClick} $0 PickClassic
  ${NSD_CreateLabel} 52% 85u 48% 21u "$(ModernHint)"
  Pop $0
  ${NSD_OnClick} $0 PickModern
  ${NSD_CreateLabel} 0 124u 21% 13u "$(ThemeLabel)"
  Pop $0
  ${NSD_CreateDropList} 22% 121u 78% 55u ""
  Pop $ThemeBox
  ${NSD_CB_AddString} $ThemeBox "$(ThemeNeutral)"
  ${NSD_CB_AddString} $ThemeBox "$(ThemeBlood)"
  ${If} $CanKeep == 1
  ${OrIf} $Theme == "keep"
    ${NSD_CB_AddString} $ThemeBox "$(ThemeKeep)"
  ${EndIf}
  ${If} $Theme == "blood"
    SendMessage $ThemeBox 0x14E 1 0
  ${ElseIf} $Theme == "keep"
    SendMessage $ThemeBox 0x14E 2 0
  ${Else}
    SendMessage $ThemeBox 0x14E 0 0
  ${EndIf}
  ${NSD_OnChange} $ThemeBox ChangeTheme
  Call RefreshPreview
  ${If} $Layout == "modern"
    ${NSD_Check} $ModernBox
    ${NSD_SetFocus} $ModernBox
  ${ElseIf} $Layout == "keep"
    ${NSD_Check} $KeepBox
    ${NSD_SetFocus} $KeepBox
  ${Else}
    ${NSD_Check} $ClassicBox
    ${NSD_SetFocus} $ClassicBox
  ${EndIf}
  nsDialogs::Show
  ${NSD_FreeBitmap} $ClassicImage
  ${NSD_FreeBitmap} $ModernImage
  StrCpy $ClassicImage ""
  StrCpy $ModernImage ""
FunctionEnd

Function LayoutLeave
  ${NSD_GetState} $ClassicBox $0
  ${NSD_GetState} $ModernBox $1
  ${If} $0 == ${BST_CHECKED}
    StrCpy $Layout "classic"
  ${ElseIf} $1 == ${BST_CHECKED}
    StrCpy $Layout "modern"
  ${ElseIf} $CanKeep == 1
    StrCpy $Layout "keep"
  ${Else}
    Abort
  ${EndIf}
FunctionEnd

Function BrowserPage
  !insertmacro MUI_HEADER_TEXT "$(Integration)" "$(Account)"
  nsDialogs::Create 1018
  Pop $0
  ${If} $0 == error
    Abort
  ${EndIf}
  ${NSD_CreateLabel} 0 4u 100% 20u "$(Choose)"
  Pop $0
  CreateFont $1 "$(^Font)" "$(^FontSize)" 700
  SendMessage $0 ${WM_SETFONT} $1 1
  ${NSD_CreateCheckbox} 3u 28u 90% 14u "Google &Chrome"
  Pop $ChromeBox
  ${NSD_CreateCheckbox} 3u 48u 90% 14u "Mozilla &Firefox"
  Pop $FirefoxBox
  ${NSD_SetState} $ChromeBox $Chrome
  ${NSD_SetState} $FirefoxBox $Firefox
  ${NSD_CreateLabel} 0 75u 100% 40u "$(Manual)"
  Pop $0
  ${NSD_CreateLabel} 0 117u 100% 22u "%LOCALAPPDATA%\Programs\${PRODUCT}"
  Pop $0
  ${NSD_OnBack} BrowserLeave
  ${NSD_SetFocus} $ChromeBox
  nsDialogs::Show
FunctionEnd

Function BrowserLeave
  ${NSD_GetState} $ChromeBox $Chrome
  ${NSD_GetState} $FirefoxBox $Firefox
FunctionEnd

; Convert the native host manifest to UTF-8 without BOM or terminating NUL.
Function WriteHost
  Pop $0
  Pop $1
  System::Call 'kernel32::WideCharToMultiByte(i 65001,i 0,w r1,i -1,p 0,i 0,p 0,p 0) i.r2'
  ${If} $2 <= 1
    !insertmacro Fail "$(Unsafe)$\r$\n$0"
  ${EndIf}
  System::Alloc $2
  Pop $3
  System::Call 'kernel32::WideCharToMultiByte(i 65001,i 0,w r1,i -1,p r3,i r2,p 0,p 0) i.r4'
  IntOp $2 $2 - 1
  ClearErrors
  FileOpen $5 "$0" w
  ${IfNot} ${Errors}
    System::Call 'kernel32::WriteFile(p r5,p r3,i r2,*i .r4,p 0) i.r6'
    FileClose $5
  ${Else}
    StrCpy $6 0
  ${EndIf}
  System::Free $3
  ${If} $6 != 1
  ${OrIf} $4 != $2
    !insertmacro Fail "$(Unsafe)$\r$\n$0"
  ${EndIf}
FunctionEnd

!macro Unregister key name
  ReadRegStr $0 HKCU "${key}" ""
  ${If} $0 == "$INSTDIR\${name}-host.json"
    ReadRegDWORD $1 HKCU "${APPKEY}" "Portable-${name}"
    ${If} $1 == 1
    ${AndIf} ${FileExists} "${PORTABLE}\${name}-host.json"
      WriteRegStr HKCU "${key}" "" "${PORTABLE}\${name}-host.json"
    ${Else}
      DeleteRegValue HKCU "${key}" ""
      ${If} HKCU ${RegKeyIsEmpty} "${key}"
        DeleteRegKey /ifempty HKCU "${key}"
      ${EndIf}
    ${EndIf}
  ${EndIf}
  DeleteRegValue HKCU "${APPKEY}" "Portable-${name}"
!macroend

!macro RemoveValue name
  DeleteRegValue HKCU "${APPKEY}" "${name}"
!macroend

!macro Browser name selected key policy
  ${If} ${selected} == 1
    ReadRegStr $0 HKCU "${key}" ""
    ; Recognize only Blood's fixed per-user portable location. Never take it
    ; over on silent install or restore over a registration changed by the user.
    ${If} $0 == "${PORTABLE}\${name}-host.json"
    ${AndIf} ${FileExists} "$0"
      MessageBox MB_ICONQUESTION|MB_YESNO|MB_DEFBUTTON2 "${name}$\r$\n$(SwitchPortable)" /SD IDNO IDYES switch_${name}
      StrCpy ${selected} 0
      Goto keep_${name}
      switch_${name}:
        WriteRegDWORD HKCU "${APPKEY}" "Portable-${name}" 1
      keep_${name}:
    ${ElseIf} $0 != ""
    ${AndIf} $0 != "$INSTDIR\${name}-host.json"
      MessageBox MB_ICONINFORMATION|MB_OK "${name}$\r$\n$(Conflict)" /SD IDOK
      StrCpy ${selected} 0
    ${EndIf}
  ${EndIf}
  ${If} ${selected} == 1
    !insertmacro Install${name}
    ${StrRep} $0 "$INSTDIR\BloodDM.exe" "\" "\\"
    Push '{"name":"org.blooddm.bridge","description":"${PRODUCT}","type":"stdio","path":"$0",${policy}}'
    Push "$INSTDIR\${name}-host.json"
    Call WriteHost
    ClearErrors
    WriteRegStr HKCU "${key}" "" "$INSTDIR\${name}-host.json"
    ${If} ${Errors}
      !insertmacro Fail "$(Unsafe)$\r$\n${name}"
    ${EndIf}
    StrCpy $FinishText "$(Manual)"
  ${ElseIf} $Upgrade == 1
    ReadRegDWORD $0 HKCU "${APPKEY}" "${name}"
    ${If} $0 == 1
      !insertmacro Unregister "${key}" "${name}"
      Delete "$INSTDIR\${name}-host.json"
      !insertmacro Remove${name}
    ${EndIf}
  ${EndIf}
  WriteRegDWORD HKCU "${APPKEY}" "${name}" ${selected}
!macroend

Section "${PRODUCT}"
  !insertmacro CheckInstall
  SetOutPath "$INSTDIR"
  ClearErrors
  WriteRegStr HKCU "${APPKEY}" "InstallLocation" "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${APPKEY}" "DisplayName" "${PRODUCT}"
  WriteRegStr HKCU "${APPKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${APPKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${APPKEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${APPKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${APPKEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${APPKEY}" "Language" $LANGUAGE
  FileOpen $0 "$INSTDIR\language.txt" w
  FileWrite $0 "$(LocaleId)"
  FileClose $0
  ; Preserve the last selection token on upgrades. Only an explicit selection
  ; creates a new one. The desktop keeps later View changes in the profile.
  ${If} $Layout != "keep"
    System::Call 'kernel32::GetSystemTimeAsFileTime(*l .r2)'
    FileOpen $0 "$INSTDIR\layout.txt" w
    FileWrite $0 "$Layout|$2"
    FileClose $0
  ${EndIf}
  ${If} $Theme != "keep"
    System::Call 'kernel32::GetSystemTimeAsFileTime(*l .r2)'
    FileOpen $0 "$INSTDIR\theme.txt" w
    FileWrite $0 "$Theme|$2"
    FileClose $0
  ${EndIf}
  ${If} ${Errors}
    !insertmacro Fail "$(Unsafe)$\r$\n$INSTDIR"
  ${EndIf}
  ; Never patch the program binary. Choose a standalone icon for the
  ; installer-owned shortcut and preserve it during a normal upgrade.
  File "/oname=cat.ico" "..\src\assets\blooddm.ico"
  File "/oname=red.ico" "..\src\assets\red.ico"
  ${If} $Theme == "blood"
    File "/oname=BloodDM.ico" "..\src\assets\red.ico"
  ${ElseIf} $Theme == "neutral"
  ${OrIfNot} ${FileExists} "$INSTDIR\BloodDM.ico"
    File "/oname=BloodDM.ico" "..\src\assets\blooddm.ico"
  ${EndIf}
  StrCpy $ShortcutIcon "$INSTDIR\BloodDM.ico"
  WriteRegStr HKCU "${APPKEY}" "DisplayIcon" "$ShortcutIcon"
  !insertmacro InstallCore
  !ifdef TESTDIR
    ; Inspect the actual finish link without opening a user's personal browser.
    WriteRegStr HKCU "${APPKEY}" "TestGuide" "${GUIDE_PATH}"
  !endif
  StrCpy $FinishText "$(MUI_TEXT_FINISH_INFO_TEXT)"
  !insertmacro Browser chrome $Chrome "${CHROME}" '"allowed_origins":["chrome-extension://${CHROME_ID}/"]'
  !insertmacro Browser firefox $Firefox "${FIREFOX}" '"allowed_extensions":["${FIREFOX_ID}"]'
  SetOutPath "$INSTDIR"
  ReadRegStr $2 HKCU "${APPKEY}" "ShortcutTime"
  GetFileTime "${LINK}" $0 $1
  ${IfNot} ${FileExists} "${LINK}"
  ${OrIf} $2 == "$0-$1"
    CreateShortcut "${LINK}" "$INSTDIR\BloodDM.exe" "" "$ShortcutIcon" 0
    GetFileTime "${LINK}" $0 $1
    WriteRegStr HKCU "${APPKEY}" "ShortcutTime" "$0-$1"
  ${EndIf}
SectionEnd

Function un.onInit
  SetRegView 64
  ReadRegStr $0 HKCU "${APPKEY}" "InstallLocation"
  ${If} $0 != "${HOME}"
  ${OrIf} $INSTDIR != $0
    !insertmacro Fail "$(Unsafe)$\r$\n$INSTDIR"
  ${EndIf}
  ReadRegDWORD $LANGUAGE HKCU "${APPKEY}" "Language"
FunctionEnd

Section "Uninstall"
  !insertmacro CheckInstall
  ReadRegDWORD $0 HKCU "${APPKEY}" "chrome"
  ${If} $0 == 1
    !insertmacro Unregister "${CHROME}" chrome
    Delete "$INSTDIR\chrome-host.json"
    !insertmacro Removechrome
  ${EndIf}
  ReadRegDWORD $0 HKCU "${APPKEY}" "firefox"
  ${If} $0 == 1
    !insertmacro Unregister "${FIREFOX}" firefox
    Delete "$INSTDIR\firefox-host.json"
    !insertmacro Removefirefox
  ${EndIf}
  ReadRegStr $2 HKCU "${APPKEY}" "ShortcutTime"
  GetFileTime "${LINK}" $0 $1
  ${If} $2 == "$0-$1"
    Delete "${LINK}"
  ${EndIf}
  !insertmacro RemoveCore
  Delete "$INSTDIR\language.txt"
  Delete "$INSTDIR\layout.txt"
  Delete "$INSTDIR\theme.txt"
  Delete "$INSTDIR\BloodDM.ico"
  Delete "$INSTDIR\cat.ico"
  Delete "$INSTDIR\red.ico"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  !insertmacro RemoveValue "InstallLocation"
  !insertmacro RemoveValue "DisplayName"
  !insertmacro RemoveValue "DisplayVersion"
  !insertmacro RemoveValue "DisplayIcon"
  !insertmacro RemoveValue "UninstallString"
  !insertmacro RemoveValue "QuietUninstallString"
  !insertmacro RemoveValue "NoModify"
  !insertmacro RemoveValue "NoRepair"
  !insertmacro RemoveValue "Language"
  !insertmacro RemoveValue "chrome"
  !insertmacro RemoveValue "firefox"
  !insertmacro RemoveValue "ShortcutTime"
  !ifdef TESTDIR
    !insertmacro RemoveValue "TestGuide"
  !endif
  ${If} HKCU ${RegKeyIsEmpty} "${APPKEY}"
    DeleteRegKey /ifempty HKCU "${APPKEY}"
  ${EndIf}
SectionEnd
