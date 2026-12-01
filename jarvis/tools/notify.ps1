param(
    [string]$TaskName
)

# Play notification beeps ONLY
try {
    [console]::beep(800, 300)
    Start-Sleep -Milliseconds 100
    [console]::beep(800, 300)
    Start-Sleep -Milliseconds 100
    [console]::beep(1000, 500)
} catch {}

# Clean up JSON notification file
$scriptDir = $PSScriptRoot
$dataDir = Resolve-Path (Join-Path $scriptDir "..\..\data\notifications") -ErrorAction SilentlyContinue
if (-not $dataDir) {
    $dataDir = Join-Path $scriptDir "..\..\data\notifications"
}
$jsonPath = Join-Path $dataDir "$TaskName.json"
if (Test-Path $jsonPath) {
    Remove-Item -Path $jsonPath -Force -ErrorAction SilentlyContinue
}
