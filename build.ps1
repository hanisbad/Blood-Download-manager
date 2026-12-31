#requires -Version 7.0
[CmdletBinding()]
param(
    [switch]$PackageOnly,
    [string]$PeerCache = "$PSScriptRoot\.peer-cache",
    [string]$VcpkgRoot
)

$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
$oldPath = $env:Path
$oldCc = $env:BLOOD_CC
try {
    $env:Path = "$env:LOCALAPPDATA\Programs\Blood\bin;$env:ProgramFiles\LLVM\bin;$oldPath"
    $env:BLOOD_CC = 'clang'
    $version = [regex]::Match((Get-Content -Raw src/package.blood), 'version:\s*"([0-9.]+)"').Groups[1].Value
    if (!$version) { throw 'Missing package version' }
    New-Item -ItemType Directory -Force -Path dist,dist\chrome,dist\firefox,dist\locales,dist\docs,dist\notices,release | Out-Null
    if (!$PackageOnly) {
        Push-Location src
        try {
            foreach ($action in 'test','check','lint') {
                & blood $action
                if ($LASTEXITCODE) { throw "blood $action failed" }
            }
            & blood build blooddm.main -o "$PSScriptRoot\dist\BloodDM.exe"
            if ($LASTEXITCODE) { throw 'blood build failed' }
        } finally { Pop-Location }

        # Build the optional torrent module separately to isolate vcpkg's environment.
        $peerArgs = @('-Cache', $PeerCache, '-Destination', "$PSScriptRoot\dist")
        if ($VcpkgRoot) { $peerArgs += @('-VcpkgRoot', $VcpkgRoot) }
        & pwsh -NoProfile -File "$PSScriptRoot\src\peer\build.ps1" @peerArgs
        if ($LASTEXITCODE) { throw 'BloodPeer build failed' }
    }
    foreach ($required in 'dist\BloodDM.exe','dist\BloodPeer.dll','notices\BloodPeer.txt') {
        if (!(Test-Path -LiteralPath $required -PathType Leaf)) { throw "Build $required first" }
    }

    $assets = @('README.md', 'LICENSE')
    # Keep current release screenshots, charts and reports. Old captures may contain local test paths.
    $screens = @(
        'classic-blood-idm.png','classic-blood-narrow.png','classic-neutral-idm.png','classic-neutral-narrow.png',
        'layout-classic-neutral.png','layout-modern-neutral.png','layout-classic-blood.png','layout-modern-blood.png',
        'cat-progress.png','drop-progress.png',
        'benchmark-1gib.svg','benchmark-256mib.svg','benchmark-24mib.svg',
        'setup-language.png','setup-layout.png','setup-blood.png','setup-browsers.png','setup-finish.png',
        'chrome-install.png','firefox-install.png',
        'firefox-popup.png','browser-folder.png','extension.png','disabled.png'
    )
    $assets += $screens | ForEach-Object { "docs/$_" }
    $assets += Get-ChildItem -File -LiteralPath docs |
        Where-Object Extension -in '.md','.json','.txt','.html' | ForEach-Object { "docs/$($_.Name)" }
    foreach ($folder in 'chrome','firefox','notices') {
        $assets += Get-ChildItem -File -LiteralPath $folder | ForEach-Object { "$folder/$($_.Name)" }
    }
    $assets += Get-ChildItem -File -LiteralPath locales -Filter '*.json' | Where-Object Name -notin 'browser.json','guide.json' | ForEach-Object { "locales/$($_.Name)" }
    foreach ($file in $assets) { Copy-Item -LiteralPath $file -Destination "dist/$file" -Force }
    $code = @('.gitignore','.gitattributes','PRODUCT.md','DESIGN.md','GLOSSARY.md','build.ps1','blood-lint.json','src/ui_scale.c','src/file_drag.c')
    $code += 'workspace.blood'
    $code += Get-ChildItem -LiteralPath vendor/bloodbridge -File -Filter *.blood | ForEach-Object { "vendor/bloodbridge/$($_.Name)" }
    $code += @('vendor/bloodbridge/adapter.js','vendor/bloodbridge/bundle.mjs','vendor/bloodbridge/README.md')
    $code += Get-ChildItem -LiteralPath src -File -Filter *.blood | ForEach-Object { "src/$($_.Name)" }
    $code += @('locales/generate.mjs','locales/guides.mjs','locales/README.md','locales/browser.json','locales/guide.json')
    foreach ($folder in 'src/assets','tests','src/peer','installer') {
        $code += Get-ChildItem -File -LiteralPath $folder | ForEach-Object { "$folder/$($_.Name)" }
    }

    # Explicit file lists exclude local profiles, dependency caches and test artifacts.
    function Write-BloodArchive([string]$name, [string]$root, [string[]]$files) {
        $path = Join-Path $PSScriptRoot "release/BloodDM-$version-$name.zip"
        $stream = [System.IO.File]::Create($path)
        try {
            $zip = [System.IO.Compression.ZipArchive]::new($stream, 'Create')
            try {
                $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
                foreach ($file in $files) {
                    if (!$seen.Add($file)) { throw "Duplicate archive path $file" }
                    $inputFile = Join-Path $root $file
                    [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                        $zip, $inputFile, $file, [IO.Compression.CompressionLevel]::Optimal) | Out-Null
                }
            } finally { $zip.Dispose() }
        } finally { $stream.Dispose() }
        Get-Item -LiteralPath $path
    }

    $binary = Write-BloodArchive 'windows-x64' "$PSScriptRoot/dist" (@('BloodDM.exe','BloodPeer.dll') + $assets)
    $source = Write-BloodArchive 'source' $PSScriptRoot ($code + $assets)
    $setup = & "$PSScriptRoot/installer/build.ps1"
    if ($setup -isnot [System.IO.FileInfo]) { throw 'Installer build did not produce a file' }
    @($setup, $binary, $source) | ForEach-Object {
        "$((Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName).Hash.ToLowerInvariant())  $($_.Name)"
    } | Set-Content -Encoding ascii release\SHA256SUMS
    Get-Content release\SHA256SUMS
} finally {
    $env:Path = $oldPath
    $env:BLOOD_CC = $oldCc
    Pop-Location
}
