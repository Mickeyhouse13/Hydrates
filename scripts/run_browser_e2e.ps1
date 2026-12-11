# Browser end-to-end tests, run locally the way CI's "Browser E2E" job runs them.
# The regular test run skips these 38 tests on purpose: they need a SIMULATION server on port 8100 and headless Chromium.
# This starts that server on a throwaway data folder (never lab_data), runs the tests, and stops the server.
# One-time setup:  .\.venv-backend\Scripts\python.exe -m pip install playwright==1.56.0
#                  .\.venv-backend\Scripts\python.exe -m playwright install chromium
#                  (and build the frontend once: cd frontend; npm run build)
param([string]$K = '')          # optional pytest -k filter
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot
$py = Join-Path $repo '.venv-backend\Scripts\python.exe'
if (Get-NetTCPConnection -State Listen -LocalPort 8100 -ErrorAction SilentlyContinue) {
    throw 'Port 8100 is in use (the web app or Lab Controller?). Close it first: these tests need their own simulation server.'
}
$work = Join-Path ([IO.Path]::GetTempPath()) "mh100-e2e-$([guid]::NewGuid().ToString('N').Substring(0, 8))"
New-Item -ItemType Directory -Force (Join-Path $work 'data'), (Join-Path $work 'artifacts') | Out-Null
$env:MH100_MODE = 'SIMULATION'
$env:MH100_API_KEY = 'mh100-ci-simulation-only'          # the same simulation-only key CI uses
$env:MH100_DATA_DIR = Join-Path $work 'data'
$env:MH100_BROWSER_ARTIFACT = Join-Path $work 'artifacts\experiments.png'
$log = Join-Path $work 'artifacts\server.log'
$server = Start-Process -FilePath $py -PassThru -NoNewWindow -RedirectStandardOutput $log -RedirectStandardError "$log.err" `
    -ArgumentList '-m', 'uvicorn', 'mh100_app.main:app', '--app-dir', (Join-Path $repo 'backend'), '--host', '127.0.0.1', '--port', '8100'
try {
    $up = $false
    foreach ($n in 1..60) {
        try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8100/api/auth/status | Out-Null; $up = $true; break } catch { Start-Sleep 1 }
    }
    if (-not $up) { throw "The simulation server did not start; see $log.err" }
    $tests = 'browser_e2e', 'revb_portal_browser_e2e', 'instrument_setup_e2e', 'run_control_e2e', 'portal_e2e', 'live_monitoring_e2e',
             'user_roles_e2e', 'evidence_review_e2e', 'front_propagation_e2e', 'front_conditions_e2e' | ForEach-Object { Join-Path $repo "backend\tests\test_$_.py" }
    $extra = $K ? @('-k', $K) : @()
    & $py -m pytest -q -p no:cacheprovider @tests -m browser @extra
    $code = $LASTEXITCODE
} finally {
    Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
}
Write-Host "Screenshots and server log: $(Join-Path $work 'artifacts')"
exit $code
