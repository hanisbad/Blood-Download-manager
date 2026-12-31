#requires -Version 7.0
# Run sequentially because the Win32 tests share the isolated test window class.
[CmdletBinding()]
param(
    [string] $Exe = "$PSScriptRoot\..\dist\BloodDM.exe",
    [string[]] $Suites = @('transfers','retry','large_paths','handoff_race','handoff_visibility','queue_speed','parallel','stalls','desktop',
        'folders','download_info','resize','repaint','scaling','checksummed','files','limits','layout','queue_tools','waves','appearance','layout_shots','host','languages_live','classic_live','phases')
)
$ErrorActionPreference = 'Stop'
$exePath = (Resolve-Path -LiteralPath $Exe).Path
$logDir = Join-Path (Split-Path -Parent $PSScriptRoot) .controlled
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$failures = @()
foreach ($test in $Suites) {
    if ($test -notmatch '^[a-z_]+$') { throw "Invalid suite $test" }
    $log = Join-Path $logDir "rc-$test.log"
    $timer = [Diagnostics.Stopwatch]::StartNew()
    & py -X utf8 -B "$PSScriptRoot/$test.py" $exePath *> $log
    if ($LASTEXITCODE) {
        $failures += $test
        Write-Host "FAIL $test"
        Get-Content $log -Tail 9
    } else { Write-Host "PASS $test ($([Math]::Round($timer.Elapsed.TotalSeconds,1)) s)" }
}
if ($failures.Count) { throw "Failed suites $($failures -join ', ')" }
