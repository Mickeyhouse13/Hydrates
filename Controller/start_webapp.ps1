# Web dashboard fed by the desktop controller. Start the controller first; open http://127.0.0.1:8100
param([int]$Port = 8100, [switch]$Sim, [string]$DataDir)
$repo = Split-Path $PSScriptRoot
$env:MH100_MODE = 'LIVE'
$env:MH100_LIVE_CONTROLLER_FEED = Join-Path $PSScriptRoot "logs\$($Sim ? 'feed-sim' : 'feed')"
$env:MH100_DATA_DIR = $DataDir ? $DataDir : (Join-Path $repo 'mh100_data')
python -m uvicorn mh100_app.main:app --app-dir (Join-Path $repo 'backend') --host 127.0.0.1 --port $Port
