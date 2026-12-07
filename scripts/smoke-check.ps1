# Starts the database, waits until healthy, prints OK or FAIL per check.
# Docker calls go through cmd.exe so Windows PowerShell 5.1 does not turn
# docker's stderr progress output into errors or change exit codes.
Set-Location (Split-Path -Parent $PSScriptRoot)
$script:fail = $false

function Ok($m)  { Write-Host "OK    $m" }
function Bad($m) { Write-Host "FAIL  $m"; $script:fail = $true }

# Runs a command line through cmd.exe; returns stdout text, sets $script:code.
function Run($cmdline) {
  $out = cmd /c "$cmdline 2>nul"
  $script:code = $LASTEXITCODE
  return ($out -join "`n").Trim()
}

if (-not (Test-Path .env)) {
  Copy-Item .env.example .env
  Write-Host "INFO  .env was missing; created it from .env.example"
}

Run 'docker compose up -d db' | Out-Null
if ($script:code -eq 0) { Ok "docker compose up -d db" }
else { Bad "docker compose up -d db"; Write-Host "FAIL  PostgreSQL is not healthy"; exit 1 }

$cid = Run 'docker compose ps -q db'
$status = ''
for ($i = 0; $i -lt 30; $i++) {
  $status = Run "docker inspect -f ""{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}"" $cid"
  if ($status -eq 'healthy') { break }
  Start-Sleep -Seconds 2
}
if ($status -eq 'healthy') { Ok "container healthcheck is healthy" } else { Bad "container healthcheck (status: $status)" }

# Credentials come from the container's own environment, not from this script.
$r = Run 'docker compose exec -T db sh -c "psql -U $POSTGRES_USER -d $POSTGRES_DB -tAc ''select 1''"'
if ($r -eq '1') { Ok "can run a query" } else { Bad "can run a query" }

$r = Run 'docker compose exec -T db sh -c "psql -U $POSTGRES_USER -d $POSTGRES_DB -tAc ''show server_version''"'
if ($r -match '^16') { Ok "server is PostgreSQL 16" } else { Bad "server is PostgreSQL 16" }

if ($script:fail) { Write-Host "FAIL  PostgreSQL is not healthy"; exit 1 }
Write-Host "PostgreSQL is healthy"
exit 0
