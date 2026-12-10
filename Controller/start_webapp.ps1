# Web dashboard on its own, for development. The Lab Controller shows the same dashboard in its window: use that.
# Only one app may have a data folder open, so this refuses to start while the Lab Controller has lab_data open.
param([int]$Port = 8100, [switch]$Sim, [string]$DataDir)
$repo = Split-Path $PSScriptRoot
$env:MH100_MODE = 'LIVE'
$env:MH100_LIVE_CONTROLLER_FEED = Join-Path $PSScriptRoot "logs\$($Sim ? 'feed-sim' : 'feed')"
$env:MH100_DATA_DIR = $DataDir ? $DataDir : (Join-Path $repo 'lab_data')
python -m uvicorn mh100_app.main:app --app-dir (Join-Path $repo 'backend') --host 127.0.0.1 --port $Port
