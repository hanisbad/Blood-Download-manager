#requires -Version 7.0
# Exercise the actual NSIS setup in a private namespace. Never run the release
# installer, start Blood, create Start menu shortcuts or touch real NativeMessagingHosts.
[CmdletBinding()]
param([string]$MakeNSIS)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$setup = Join-Path $root '.controlled\BloodDM-test-setup.exe'
$install = Join-Path $root '.controlled\Blood Setup 日本語'
$reg = 'HKCU:\Software\BloodDMSetupTests'
$app = "$reg\Microsoft\Windows\CurrentVersion\Uninstall\BloodDM"
$keys = @{
    chrome = "$reg\Google\Chrome\NativeMessagingHosts\org.blooddm.bridge"
    firefox = "$reg\Mozilla\NativeMessagingHosts\org.blooddm.bridge"
}

function Assert-BloodSetup([bool]$Condition, [string]$Message) {
    if (!$Condition) { throw $Message }
}

function Invoke-BloodSetup([string]$Options, [int]$Expected = 0) {
    $process = Start-Process -FilePath $setup -ArgumentList "/S $Options" -WindowStyle Hidden -PassThru
    if (!$process.WaitForExit(30000)) { throw 'Setup timed out' }
    Assert-BloodSetup ($process.ExitCode -eq $Expected) "Setup $Options returned $($process.ExitCode), expected $Expected"
}

function Test-BloodBrowser([string]$Browser, [bool]$Enabled) {
    $key = $keys[$Browser]
    $path = "$install\$Browser-host.json"
    Assert-BloodSetup ((Test-Path -LiteralPath $path) -eq $Enabled) "Unexpected $Browser manifest state"
    Assert-BloodSetup ((Test-Path -LiteralPath "$install\$Browser\manifest.json") -eq $Enabled) "Unexpected $Browser folder state"
    Assert-BloodSetup ((Test-Path -LiteralPath $key) -eq $Enabled) "Unexpected $Browser registration state"
    if (!$Enabled) { return }
    Assert-BloodSetup ((Get-Item $key).GetValue('') -eq $path) "Wrong $Browser registration"
    $bytes = [IO.File]::ReadAllBytes($path)
    Assert-BloodSetup ($bytes[0] -eq 123) 'Native messaging manifest must begin with {'
    $json = [Text.UTF8Encoding]::new($false,$true).GetString($bytes) | ConvertFrom-Json
    Assert-BloodSetup ($json.path -ceq "$install\BloodDM.exe") 'Invalid Unicode path'
    Assert-BloodSetup ($json.name -eq 'org.blooddm.bridge' -and $json.type -eq 'stdio') 'Unexpected host'
    if ($Browser -eq 'chrome') {
        Assert-BloodSetup ($json.allowed_origins -join '' -ceq 'chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/') 'Wrong Chrome ID'
    } else {
        Assert-BloodSetup ($json.allowed_extensions -join '' -ceq 'blooddm@example.invalid') 'Wrong Firefox ID'
    }
}

if ((Test-Path -LiteralPath $install) -or (Test-Path $app) -or (Test-Path $keys.chrome) -or (Test-Path $keys.firefox)) {
    throw "Existing test installation or registry namespace. Refusing to overwrite $install or $reg."
}
& "$PSScriptRoot/build.ps1" -TestMode -MakeNSIS $MakeNSIS | Out-Null
Invoke-BloodSetup '/LANG=unsupported' 3
Invoke-BloodSetup '/BROWSER=unsupported' 3
Invoke-BloodSetup '/LAYOUT=unsupported' 3
Invoke-BloodSetup '/THEME=unsupported' 3
Assert-BloodSetup (!(Test-Path $install)) 'Invalid flags modified the installation'
$catalog = Get-Content -Raw "$root/dist/locales/languages.json" | ConvertFrom-Json
$index = 0
foreach ($entry in $catalog.available) {
    $mode = @('both','chrome','firefox','none')[$index++ % 4]
    $layout = @('classic','modern','keep')[($index - 1) % 3]
    $option = if ($index -eq 1) { '' } else { "/LAYOUT=$layout" }
    $theme = @('neutral','blood','keep')[($index - 1) % 3]
    Invoke-BloodSetup "/LANG=$($entry.id) /BROWSER=$mode $option /THEME=$theme"
    $choice = [IO.File]::ReadAllText("$install\layout.txt")
    if ($layout -eq 'keep') {
        Assert-BloodSetup ($choice -ceq $previous) 'Keep reset a layout selection'
    } else {
        Assert-BloodSetup ($choice -cmatch "^$layout\|\d{12,20}$" -and $choice -ne $previous) 'Invalid layout selection token'
    }
    $previous = $choice
    $themeChoice = [IO.File]::ReadAllText("$install\theme.txt")
    if ($theme -eq 'keep') {
        Assert-BloodSetup ($themeChoice -ceq $previousTheme) 'Keep reset a theme selection'
    } else {
        Assert-BloodSetup ($themeChoice -cmatch "^$theme\|\d{12,20}$") 'Incorrect theme'
    }
    $previousTheme = $themeChoice
    $expectedIcon = if ($themeChoice.StartsWith('blood|')) { 'red' } else { 'blooddm' }
    Assert-BloodSetup ((Get-FileHash "$root\src\assets\$expectedIcon.ico").Hash -eq (Get-FileHash "$install\BloodDM.ico").Hash) 'Incorrect shortcut icon'
    # Shell.Application preserves the Unicode path through IShellLinkW.
    $linkCheck = (New-Object -ComObject Shell.Application).NameSpace($install).ParseName("Blood Test.lnk").GetLink
    $iconPath = ""
    $iconIndex = $linkCheck.GetIconLocation([ref]$iconPath)
    Assert-BloodSetup ($linkCheck.Path -eq "$install\BloodDM.exe" -and $iconPath -eq "$install\BloodDM.ico" -and $iconIndex -eq 0) 'Incorrect shortcut'
    $bytes = [IO.File]::ReadAllBytes("$install\language.txt")
    Assert-BloodSetup ([Text.Encoding]::UTF8.GetString($bytes) -ceq $entry.id) 'Incorrect language.txt'
    $guide = if ($entry.id -eq 'en') { 'browser-install.html' } else { "browser-install-$($entry.id).html" }
    $link = (Get-Item -LiteralPath $app).GetValue('TestGuide')
    Assert-BloodSetup ($link -ceq "$install\docs\$guide") "Incorrect finish link for $($entry.id)"
    Assert-BloodSetup ((Get-FileHash -LiteralPath $link).Hash -eq (Get-FileHash "$root\dist\docs\$guide").Hash) "Wrong guide for $($entry.id)"
    Test-BloodBrowser chrome ($mode -in 'chrome','both')
    Test-BloodBrowser firefox ($mode -in 'firefox','both')
    Write-Host "Verified $($entry.id) with $mode, $layout and $theme"
}

foreach ($file in 'BloodDM.exe','BloodPeer.dll','docs\browser-install.html','docs\setup-language.png','docs\setup-layout.png','docs\setup-browsers.png','docs\firefox-install.png','docs\firefox-popup.png','docs\chrome-install.png','docs\browser-folder.png','notices\BloodPeer.txt','locales\languages.json') {
    Assert-BloodSetup ((Get-FileHash "$install\$file").Hash -eq (Get-FileHash "$root\dist\$file").Hash) "Wrong payload for $file"
}
$lock = [IO.File]::Open("$install\BloodDM.exe",'Open','Read','None')
try { Invoke-BloodSetup '/BROWSER=both' 2 } finally { $lock.Dispose() }
$custom = "$install\Blood Test.lnk"
[IO.File]::WriteAllText($custom,'test-only replacement')
[IO.File]::SetLastWriteTimeUtc($custom,[DateTime]::UtcNow.AddHours(-1))
Invoke-BloodSetup '/BROWSER=none'
Assert-BloodSetup ([IO.File]::ReadAllText($custom) -ceq 'test-only replacement') 'Replaced a customized shortcut'
Remove-Item -LiteralPath $custom
Invoke-BloodSetup '/BROWSER=chrome'
Assert-BloodSetup ([IO.File]::ReadAllText("$install\layout.txt") -ceq $previous) 'Silent upgrade changed the layout'
Set-ItemProperty -LiteralPath $keys.chrome -Name Other -Value 'untouched'
Invoke-BloodSetup '/BROWSER=none'
$preserved = Get-Item $keys.chrome
Assert-BloodSetup ($preserved.GetValue('Other') -eq 'untouched' -and $null -eq $preserved.GetValue('')) 'Removed another registry value'
Remove-ItemProperty -LiteralPath $keys.chrome -Name Other
New-Item -Path $keys.chrome -Value 'C:\other\chrome.json' -Force | Out-Null
Invoke-BloodSetup '/BROWSER=both'
Assert-BloodSetup ((Get-Item $keys.chrome).GetValue('') -eq 'C:\other\chrome.json') 'Replaced a foreign host'
Assert-BloodSetup (!(Test-Path "$install\chrome-host.json")) 'Created a skipped host'
Test-BloodBrowser firefox $true
Set-Item -LiteralPath $keys.firefox -Value 'C:\other\firefox.json'
Set-Content -LiteralPath "$install\keep.txt" -Value 'unrelated'
$uninstaller = Start-Process -FilePath "$install\Uninstall.exe" -ArgumentList '/S' -WindowStyle Hidden -PassThru -Wait
Assert-BloodSetup ($uninstaller.ExitCode -eq 0 -and !(Test-Path $app)) 'Uninstaller left registration'
Assert-BloodSetup (((Get-ChildItem $install -Force -Name) -join '') -eq 'keep.txt') 'Unexpected files after uninstall'
Assert-BloodSetup ((Get-Content "$install\keep.txt") -eq 'unrelated') 'Uninstaller altered an unrelated file'
foreach ($browser in $keys.Keys) {
    $key = Get-Item $keys[$browser]
    Assert-BloodSetup ($key.GetValue('') -eq "C:\other\$browser.json") "Uninstaller altered external $browser registration"
    if ($key.ValueCount -eq 1 -and $key.SubKeyCount -eq 0) { Remove-Item -LiteralPath $key.PSPath }
}
# Remove only the exact sentinel and empty test containers.
Remove-Item -LiteralPath "$install\keep.txt"
[IO.Directory]::Delete($install)
$branches = @(Get-ChildItem $reg -Recurse | Sort-Object -Property { $_.Name.Length } -Descending)
foreach ($branch in $branches + @(Get-Item $reg)) {
    if ($branch.ValueCount -eq 0 -and $branch.SubKeyCount -eq 0) { Remove-Item -LiteralPath $branch.PSPath }
}
Write-Host 'Verified invalid input, upgrades, locked executable, foreign registrations and uninstall.'
