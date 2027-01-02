#requires -Version 7.0
[CmdletBinding()]
param(
    [string]$Cache = "$PSScriptRoot\..\..\.peer-cache",
    [string]$VcpkgRoot,
    [string]$Destination = "$PSScriptRoot\..\..\dist",
    [string]$Notices = "$PSScriptRoot\..\..\notices"
)
$ErrorActionPreference = 'Stop'
$revision = 'd7d5eee2611cd25a114e65ac4d148738f206be81'
$digest = 'E4A22FDFD32F3E5D352BEA8C5D0BEE556424A7DA4B95E4993DA87C695CD4D2EB'
$Cache = [IO.Path]::GetFullPath($Cache)
$Destination = [IO.Path]::GetFullPath($Destination)
$Notices = [IO.Path]::GetFullPath($Notices)
New-Item -ItemType Directory -Path $Cache,$Destination,$Notices -Force | Out-Null
if (!$VcpkgRoot) {
    $VcpkgRoot = Join-Path $Cache "vcpkg-$revision"
    if (!(Test-Path -LiteralPath "$VcpkgRoot\bootstrap-vcpkg.bat")) {
        $zip = Join-Path $Cache "vcpkg-$revision.zip"
        Invoke-WebRequest "https://codeload.github.com/microsoft/vcpkg/zip/$revision" -OutFile $zip
        if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $digest) {
            throw 'Unexpected vcpkg archive. Verify its source before rebuilding.'
        }
        Expand-Archive -LiteralPath $zip -DestinationPath $Cache -Force
        Remove-Item -LiteralPath $zip
    }
}
$base = (Resolve-Path -LiteralPath $VcpkgRoot).Path
$env:VCPKG_ROOT = $base
$env:VCPKG_DISABLE_METRICS = '1'
$env:VCPKG_MAX_CONCURRENCY = '4'
$env:VCPKG_BINARY_SOURCES = 'clear'
$env:VCPKG_DOWNLOADS = "$base\downloads"
if (!(Test-Path -LiteralPath "$base\vcpkg.exe")) {
    & "$base\bootstrap-vcpkg.bat" -disableMetrics
    if ($LASTEXITCODE) { throw 'vcpkg bootstrap failed' }
}
# Do not add triplets to someone else's vcpkg installation.
$tripletDir = Join-Path $Cache 'triplets'
New-Item -ItemType Directory -Path $tripletDir -Force | Out-Null
Copy-Item -LiteralPath "$PSScriptRoot\x64-blood.cmake" -Destination $tripletDir -Force
& "$base\vcpkg.exe" install 'libtorrent[core]:x64-blood' "--overlay-triplets=$tripletDir" --clean-buildtrees-after-build --clean-packages-after-build --no-print-usage --disable-metrics
if ($LASTEXITCODE) { throw 'libtorrent build failed' }
$cm = Get-ChildItem "$base\downloads\tools\cmake-*\*\bin\cmake.exe" -File |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
if (!$cm) { $cm = (Get-Command cmake.exe).Source }
$build = "$Cache\build\peer"
# windows-latest is Visual Studio 2026. Keep Visual Studio 2022 for older images.
$generator = 'Visual Studio 17 2022'
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (Test-Path -LiteralPath $vswhere) {
    $vsVersion = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationVersion
    if ($vsVersion -match '^18\.') { $generator = 'Visual Studio 18 2026' }
}
& $cm -S $PSScriptRoot -B $build -G $generator -A x64 `
    "-DCMAKE_TOOLCHAIN_FILE=$base\scripts\buildsystems\vcpkg.cmake" `
    "-DVCPKG_OVERLAY_TRIPLETS=$tripletDir" '-DVCPKG_TARGET_TRIPLET=x64-blood' `
    '-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded'
if ($LASTEXITCODE) { throw 'Peer configuration failed' }
& $cm --build $build --config Release --parallel 2
if ($LASTEXITCODE) { throw 'Peer build failed' }
Copy-Item -LiteralPath "$build\Release\BloodPeer.dll" -Destination "$Destination\BloodPeer.dll" -Force

$share = "$base\installed\x64-blood\share"
$credits = @("BloodPeer.dll dependencies", "vcpkg $revision", '')
$seen = @{}
foreach ($file in (Get-ChildItem -LiteralPath $share -Filter copyright -File -Recurse | Sort-Object FullName)) {
    $dir = $file.Directory.Name
    if ($dir -like 'vcpkg-*') { continue }
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $file.FullName).Hash
    if (!$seen.ContainsKey($hash)) {
        $seen[$hash] = [PSCustomObject]@{ File=$file; Names=@() }
    }
    $seen[$hash].Names += $dir
}
foreach ($item in ($seen.Values | Sort-Object { $_.File.FullName })) {
    $credits += ('='*70), ($item.Names -join ', '), ''
    $credits += [IO.File]::ReadAllText($item.File.FullName).TrimEnd(), ''
}
$credits | Set-Content -Encoding utf8 "$Notices\BloodPeer.txt"
