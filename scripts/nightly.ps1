# Nightly runner for The Daily Smile. With --publish it pushes the built site to the gh-pages branch only (never master).
# Task Scheduler calls this at 18:45, 19:45 and 21:15 IST; the command is idempotent, so a later
# trigger on a day that already succeeded changes nothing. Output is appended to logs\nightly\.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$log = Join-Path $root ("logs\nightly\run-" + (Get-Date -Format "yyyy-MM-dd") + ".log")
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
"=== $(Get-Date -Format o) nightly start" | Add-Content -Path $log -Encoding utf8
uv run volsurface nightly --publish 2>&1 | ForEach-Object { "$_" } | Add-Content -Path $log -Encoding utf8
$code = $LASTEXITCODE
"=== $(Get-Date -Format o) exit $code" | Add-Content -Path $log -Encoding utf8
exit $code
