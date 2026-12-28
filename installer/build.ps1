#requires -Version 7.0
[CmdletBinding()]
param(
    [switch]$TestMode,
    [string]$MakeNSIS
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root dist
$work = Join-Path $root .controlled
$stage = Join-Path $work ("nsis-" + [guid]::NewGuid())
$version = [regex]::Match((Get-Content -Raw "$root/src/package.blood"), 'version:\s*"(\d+\.\d+\.\d+)"').Groups[1].Value
if (!$version) { throw 'Missing package version' }
$outDir = if ($TestMode) { $work } else { Join-Path $root release }
$outName = if ($TestMode) { 'BloodDM-test-setup.exe' } else { "BloodDM-$version-setup-x64.exe" }

function Get-BloodCompiler {
    if ($MakeNSIS) { return (Get-Item -LiteralPath $MakeNSIS).FullName }
    $zip = Join-Path $work nsis-3.13.zip
    $url = 'https://downloads.sourceforge.net/project/nsis/NSIS%203/3.13/nsis-3.13.zip'
    $hash = 'BA63DFFC4410EE89193E1CB5A41989991BD77C61068DA17E3156D136B7B0B3D8'
    if (!(Test-Path -LiteralPath $zip)) {
        # SourceForge serves a download page to browser-style user agents.
        & curl.exe --proto '=https' --proto-redir '=https' --fail --silent --show-error --location --retry 2 --max-time 120 --output "$stage/nsis.zip" $url
        if ($LASTEXITCODE) { throw 'Could not download NSIS. Supply -MakeNSIS with the path to makensis.exe for an offline build.' }
        if ((Get-FileHash -LiteralPath "$stage/nsis.zip").Hash -ne $hash) { throw 'NSIS download checksum mismatch' }
        Copy-Item -LiteralPath "$stage/nsis.zip" -Destination $zip
    }
    if ((Get-FileHash -LiteralPath $zip).Hash -ne $hash) { throw "NSIS checksum mismatch in $zip" }
    Expand-Archive -LiteralPath $zip -DestinationPath $stage
    return "$stage/nsis-3.13/makensis.exe"
}

function Get-BloodGuide([string]$Id) {
    if ($Id -notmatch '^[a-z]{2}(-[A-Z]{2})?$') { throw "Unexpected guide locale $Id" }
    if ($Id -eq 'en') { return 'browser-install.html' }
    return "browser-install-$Id.html"
}

function Write-BloodLanguages {
    $catalog = Get-Content -Raw "$dist/locales/languages.json" | ConvertFrom-Json
    $labels = Get-Content -Raw "$PSScriptRoot/strings.json" | ConvertFrom-Json -AsHashtable
    $fields = $labels.en.Keys | Where-Object { $_ -ne 'nsis' }
    $options = @()
    foreach ($entry in $catalog.available) {
        $id = $entry.id
        $row = $labels[$id]
        if (!$row.nsis -or $id -notmatch '^[a-z]{2}(-[A-Z]{2})?$') { throw "Missing installer language $id" }
        $lang = $row.nsis
        '!define /redef LANGFILE_LANGDLL_FMT "' + $entry.nativeName + '"'
        '!insertmacro MUI_LANGUAGE "' + $lang + '"'
        'LangString LocaleId $' + '{LANG_' + $lang + '} "' + $id + '"'
        'LangString GuideFile $' + '{LANG_' + $lang + '} "' + (Get-BloodGuide $id) + '"'
        foreach ($field in $fields) {
            if (!$row[$field] -or $row[$field] -match '["$\r\n]') { throw "Invalid installer label $id.$field" }
            'LangString ' + $field + ' $' + '{LANG_' + $lang + '} "' + $row[$field] + '"'
        }
        $options += '  $' + '{If} $RequestedLang == "' + $id + '"'
        $options += '    StrCpy $LANGUAGE $' + '{LANG_' + $lang + '}'
        $options += '    Return'
        $options += '  $' + '{EndIf}'
    }
    'Function SetRequestedLanguage'
    $options
    '  SetErrorLevel 3'
    '  Abort'
    'FunctionEnd'
}

# Generate matching File/Delete instructions. Do not recurse into dist, package local
# data or uninstall files that appeared after setup.
function Write-BloodFiles([string]$group, [string[]]$files) {
    $dirs = @($files | ForEach-Object { Split-Path -Parent $_ } | Sort-Object -Unique)
    foreach ($op in 'Install','Remove') {
        "!macro $op$group"
        foreach ($dir in $dirs) {
            $suffix = if ($dir) { "\$dir" } else { '' }
            if ($op -eq 'Install') { '  SetOutPath "$INSTDIR' + $suffix + '"' }
            foreach ($file in $files) {
                if ((Split-Path -Parent $file) -ne $dir) { continue }
                if ($file -notmatch '^[a-zA-Z0-9_.\\-]+$' -or !(Test-Path -LiteralPath "$dist/$file" -PathType Leaf)) {
                    throw "Missing or invalid release file '$file'. Stage dist with build.ps1 first."
                }
                if ($op -eq 'Install') { '  File "' + $dist + '\' + $file + '"' }
                else { '  Delete "$INSTDIR\' + $file + '"' }
            }
            if ($dir -and $op -eq 'Remove') { '  RMDir "$INSTDIR' + $suffix + '"' }
        }
        '!macroend'
    }
}

function Write-BloodArtwork([string]$theme, [string]$mark) {
    Add-Type -AssemblyName System.Drawing
    # Fit both captured windows inside the same preview area without stretching.
    foreach ($layout in 'classic','modern') {
        $shot = [Drawing.Image]::FromFile("$root/docs/layout-$layout-$theme.png")
        $preview = [Drawing.Bitmap]::new(504,288,[Drawing.Imaging.PixelFormat]::Format24bppRgb)
        $canvas = [Drawing.Graphics]::FromImage($preview)
        try {
            $canvas.Clear([Drawing.Color]::FromArgb(226,231,238))
            $canvas.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $canvas.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $scale = [Math]::Min(500.0/$shot.Width, 284.0/$shot.Height)
            $width = [int]($shot.Width*$scale)
            $height = [int]($shot.Height*$scale)
            $canvas.DrawImage($shot,[int]((504-$width)/2),[int]((288-$height)/2),$width,$height)
            $preview.Save("$stage/$layout-$theme.bmp",[Drawing.Imaging.ImageFormat]::Bmp)
        } finally { $canvas.Dispose(); $preview.Dispose(); $shot.Dispose() }
    }
    $icon = [Drawing.Image]::FromFile("$root/src/assets/${mark}128.png")
    $panel = [Drawing.Bitmap]::new(328,628,[Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $g = [Drawing.Graphics]::FromImage($panel)
    $fill = [Drawing.Drawing2D.LinearGradientBrush]::new(
        [Drawing.Rectangle]::new(0,0,328,628),[Drawing.Color]::FromArgb(239,247,255),
        [Drawing.Color]::FromArgb(196,221,255),90)
    try {
        $g.FillRectangle($fill,0,0,328,628)
        $g.DrawImage($icon,100,234,128,128)
        $panel.Save("$stage/finish-$theme.bmp",[Drawing.Imaging.ImageFormat]::Bmp)
    } finally { $fill.Dispose(); $g.Dispose(); $panel.Dispose(); $icon.Dispose() }
}

New-Item -ItemType Directory -Force -Path $stage,$outDir | Out-Null
try {
    $core = @('BloodDM.exe','BloodPeer.dll','LICENSE','docs\browser-install.html','docs\browser-install.md')
    $catalog = Get-Content -Raw "$dist/locales/languages.json" | ConvertFrom-Json
    foreach ($entry in $catalog.available) {
        if ($entry.id -ne 'en') { $core += "docs\$(Get-BloodGuide $entry.id)" }
    }
    # Keep the offline guide and every screenshot together, using only plain filenames.
    $links = [regex]::Matches((Get-Content -Raw "$dist/docs/browser-install.html"),'<img\s+src="([^"]+)"')
    if ($links.Count -lt 5) { throw 'The browser guide is missing its illustrated steps' }
    foreach ($src in ($links | ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique)) {
        if ($src -notmatch '^[a-zA-Z0-9-]+\.png$') { throw "Unexpected guide image path $src" }
        $core += "docs\$src"
    }
    foreach ($dir in 'notices','locales') {
        $core += Get-ChildItem -LiteralPath "$root/$dir" -File |
            Where-Object { $dir -ne 'locales' -or ($_.Extension -eq '.json' -and $_.Name -notin 'browser.json','guide.json') } |
            ForEach-Object { "$dir\$($_.Name)" }
    }
    $files = Write-BloodFiles Core $core
    foreach ($dir in 'chrome','firefox') {
        $extension = Get-ChildItem -LiteralPath "$root/$dir" -File | Where-Object Extension -in '.json','.js','.html','.svg','.css','.png'
        $files += Write-BloodFiles $dir @($extension | ForEach-Object { "$dir\$($_.Name)" })
    }
    $files | Set-Content -Encoding utf8BOM "$stage/files.nsh"
    Write-BloodLanguages | Set-Content -Encoding utf8BOM "$stage/languages.nsh"
    Write-BloodArtwork neutral icon
    Write-BloodArtwork blood red

    $chrome = Get-Content -Raw "$dist/chrome/manifest.json" | ConvertFrom-Json
    $digest = [Security.Cryptography.SHA256]::HashData([Convert]::FromBase64String($chrome.key))
    $chromeId = -join ([Convert]::ToHexString($digest,0,16).ToCharArray() | ForEach-Object {
        [char](97 + [Convert]::ToInt32([string]$_,16))
    })
    $firefoxId = (Get-Content -Raw "$dist/firefox/manifest.json" | ConvertFrom-Json).browser_specific_settings.gecko.id
    if ($firefoxId -ne 'blooddm@example.invalid') { throw 'Unexpected Firefox extension ID' }

    $compiler = Get-BloodCompiler
    $arguments = @('/V2','/WX',"/DSTAGE=$stage","/DVERSION=$version","/DCHROME_ID=$chromeId","/DFIREFOX_ID=$firefoxId")
    if ($TestMode) { $arguments += "/DTESTDIR=$work\Blood Setup 日本語" }
    & $compiler @arguments "$PSScriptRoot/setup.nsi"
    if ($LASTEXITCODE) { throw "NSIS failed with exit code $LASTEXITCODE" }
    Move-Item -LiteralPath "$stage/BloodDM.exe" -Destination "$outDir/$outName" -Force
    Get-Item -LiteralPath "$outDir/$outName"
} finally {
    if ((Split-Path -Parent $stage) -eq $work -and (Split-Path -Leaf $stage) -match '^nsis-[a-f0-9-]{36}$') {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}
