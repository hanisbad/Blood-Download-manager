# Invoke the video command through Windows UI Automation inside the test browser only.
param(
    [Parameter(Mandatory)][ValidatePattern('^blood-menu-[0-9a-f]{16}$')][string]$Token,
    [Parameter(Mandatory)][ValidateSet('on','off')][string]$Mode
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$ae = [System.Windows.Automation.AutomationElement]
$tree = [System.Windows.Automation.TreeScope]
$root = $ae::RootElement
$condition = [System.Windows.Automation.PropertyCondition]::new($ae::ClassNameProperty, 'Chrome_WidgetWin_1')
$windows = $root.FindAll($tree::Children,$condition)
$matchesForTest = @($windows | Where-Object { $_.Current.Name.StartsWith($Token) })
if ($matchesForTest.Count -ne 1) { throw "Missing isolated Chrome test window" }
$processId = $matchesForTest[0].Current.ProcessId
$fromTest = [System.Windows.Automation.PropertyCondition]::new($ae::ProcessIdProperty, $processId)
$menuItem = [System.Windows.Automation.PropertyCondition]::new($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::MenuItem)
foreach ($testWindow in $root.FindAll($tree::Children,$fromTest)) {
    $items = @($testWindow.FindAll($tree::Descendants,$menuItem) | Where-Object { !$_.Current.IsOffscreen })
    if (!$items.Count) { continue }
    $names = @($items | ForEach-Object { $_.Current.Name })
    if (!($names -match 'video|Video|Picture in picture|Picture-in-picture')) {continue}
    $command = @($items | Where-Object { $_.Current.Name -eq 'Download video with Blood' })
    $expected = [int]($Mode -eq 'on')
    if ($command.Count -ne $expected) { throw "Expected $expected video command(s), found $($names -join ', ')" }
    if ($expected) {
        $invoke = $command[0].GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        $invoke.Invoke()
    }
    Write-Host "Chrome native menu verified with video capture $Mode"
    exit 0
}
throw 'No native video menu in the isolated test window.'
