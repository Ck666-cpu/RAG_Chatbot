<#
.SYNOPSIS
  Runs the KL Property Assistant on this computer and gives it a public https link.

.DESCRIPTION
  1. Checks that Docker Desktop is running.
  2. Creates .env on the first run, with generated master/admin passwords and the demo account.
  3. Uses the Ollama app already installed on this PC if it is running (faster: it can use your GPU);
     otherwise runs Ollama inside Docker and downloads the model.
  4. Builds and starts the app with docker compose, waits until it answers,
     then starts a free Cloudflare quick tunnel and prints the public link.

  Works in Windows PowerShell 5.1 and PowerShell 7. If scripts are blocked, run:
    powershell -ExecutionPolicy Bypass -File .\showcase.ps1
  or double-click showcase.cmd.

.EXAMPLE
  .\showcase.ps1                  # start, print the public link
  .\showcase.ps1 -Stop            # stop everything (your data is kept)
  .\showcase.ps1 -BundledOllama   # run Ollama in Docker even if it is installed on this PC
  .\showcase.ps1 -NoTunnel        # local only: http://localhost:8080
  .\showcase.ps1 -NamedTunnel     # fixed address via CLOUDFLARE_TUNNEL_TOKEN in .env
#>
[CmdletBinding()]
param(
  [switch]$Stop,
  [switch]$BundledOllama,
  [switch]$NoTunnel,
  [switch]$NamedTunnel,
  [int]$Port = 0,
  [int]$StartupTimeoutMinutes = 20
)

Set-StrictMode -Version 2
$ErrorActionPreference = 'Continue'   # native commands report through $LASTEXITCODE
Set-Location -LiteralPath $PSScriptRoot

$AllProfiles = @('--profile', 'bundled-ollama', '--profile', 'tunnel', '--profile', 'tunnel-named')

function Write-Step([string]$Text) { Write-Host "`n==> $Text" -ForegroundColor Cyan }
function Write-Ok([string]$Text) { Write-Host "    $Text" -ForegroundColor Green }
function Write-Note([string]$Text) { Write-Host "    $Text" -ForegroundColor Yellow }
function Fail([string]$Text) { Write-Host "`nERROR: $Text" -ForegroundColor Red; exit 1 }

function New-Secret([int]$Bytes = 18) {
  $buf = New-Object byte[] $Bytes
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  $rng.GetBytes($buf)
  $rng.Dispose()
  $s = [Convert]::ToBase64String($buf) -replace '[+/=]', ''
  if ($s.Length -gt 20) { $s = $s.Substring(0, 20) }
  return $s
}

function Read-DotEnv([string]$Path) {
  $values = @{}
  if (-not (Test-Path -LiteralPath $Path)) { return $values }
  foreach ($line in Get-Content -LiteralPath $Path) {
    $t = $line.Trim()
    if ($t -eq '' -or $t.StartsWith('#') -or -not $t.Contains('=')) { continue }
    $i = $t.IndexOf('=')
    $values[$t.Substring(0, $i).Trim()] = $t.Substring($i + 1).Trim().Trim('"').Trim("'")
  }
  return $values
}

function Get-Setting([hashtable]$Env, [string]$Key, [string]$Default) {
  if ($Env.ContainsKey($Key) -and $Env[$Key] -ne '') { return $Env[$Key] }
  return $Default
}

function Test-Http([string]$Url, [int]$TimeoutSec = 3) {
  try {
    $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec $TimeoutSec -ErrorAction Stop
    return ($r.StatusCode -ge 200 -and $r.StatusCode -lt 300)
  } catch { return $false }
}

# Returns a description of whatever holds the port, or $null if this app can use it.
function Get-PortOwner([int]$P) {
  $names = @(& docker ps --filter "publish=$P" --format '{{.Names}}' 2>$null | Where-Object { $_ })
  if ($names -contains 'crag-nginx') { return $null }          # our own app from a previous start
  if ($names.Count -gt 0) { return "the Docker container '$($names -join "', '")'" }
  $listener = $null
  try {
    $listener = New-Object System.Net.Sockets.TcpListener ([System.Net.IPAddress]::Any), $P
    $listener.Start()
    return $null
  } catch {
    return 'another program'
  } finally {
    if ($listener) { try { $listener.Stop() } catch { } }
  }
}

function Invoke-Compose([string[]]$ComposeArgs) {
  # Out-Host: show docker's output on screen. Without it the output becomes part of
  # this function's return value and the exit-code check misreads success as failure.
  & docker compose @ComposeArgs | Out-Host
  return $LASTEXITCODE
}

# ------------------------------------------------------------------ stop
if ($Stop) {
  Write-Step 'Stopping the app (documents, users and chats are kept)'
  $code = Invoke-Compose ($AllProfiles + @('down'))
  if ($code -ne 0) { Fail 'docker compose down failed.' }
  Write-Ok 'Stopped.'
  exit 0
}

# ------------------------------------------------------------------ 1. Docker
Write-Step 'Checking Docker'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Fail 'Docker is not installed. Install Docker Desktop from https://www.docker.com/products/docker-desktop/ and run this again.'
}
& docker info *> $null
if ($LASTEXITCODE -ne 0) { Fail 'Docker is not running. Start Docker Desktop, wait until it says "Engine running", then run this again.' }
& docker compose version *> $null
if ($LASTEXITCODE -ne 0) { Fail 'docker compose is not available. Update Docker Desktop.' }
Write-Ok 'Docker is running.'

# ------------------------------------------------------------------ 2. .env
Write-Step 'Checking settings (.env)'
$envPath = Join-Path $PSScriptRoot '.env'
if (-not (Test-Path -LiteralPath $envPath)) {
  $master = New-Secret
  $admin = New-Secret
  $lines = @(
    '# Created by showcase.ps1. Keep this file private: it holds the admin passwords.',
    'APP_ENV=production',
    "MASTER_PASSWORD=$master",
    "ADMIN_PASSWORD=$admin",
    '',
    '# Public demo account shown on the login page (staff role, sample KL documents)',
    'DEMO_MODE=true',
    'DEMO_USERNAME=demo',
    'DEMO_PASSWORD=kl-demo-2026',
    'DEMO_SHOW_CREDENTIALS=true',
    '',
    '# Local address of the app (8080 avoids clashes with other programs on port 80)',
    'HTTP_PORT=8080',
    '',
    '# Ollama model used for answers',
    'LLM_MODEL=phi3:3.8b-instruct',
    '',
    '# Optional: fixed public address (see README, "Fixed address")',
    'CLOUDFLARE_TUNNEL_TOKEN='
  )
  # UTF-8 without BOM so docker compose reads the first line correctly
  [System.IO.File]::WriteAllLines($envPath, [string[]]$lines, (New-Object System.Text.UTF8Encoding($false)))
  Write-Ok 'Created .env with new master and admin passwords.'
} else {
  Write-Ok 'Using the existing .env.'
}
$settings = Read-DotEnv $envPath
$model = Get-Setting $settings 'LLM_MODEL' 'phi3:3.8b-instruct'
$portFromUser = $Port -gt 0
if (-not $portFromUser) { $Port = [int](Get-Setting $settings 'HTTP_PORT' '80') }
$owner = Get-PortOwner $Port
if ($owner) {
  if ($portFromUser) { Fail "Port $Port is already used by $owner. Pick another one with -Port, e.g. -Port 8090." }
  $wanted = $Port
  for ($candidate = $wanted + 1; $candidate -le $wanted + 50; $candidate++) {
    if (-not (Get-PortOwner $candidate)) { $Port = $candidate; break }
  }
  if ($Port -eq $wanted) { Fail "Port $wanted is used by $owner and no free port was found nearby. Set HTTP_PORT in .env." }
  Write-Note "Port $wanted is already used by $owner, so this app will use port $Port."
  Write-Note "(To keep it, change HTTP_PORT in .env to $Port.)"
}
$env:HTTP_PORT = "$Port"
if ((Get-Setting $settings 'APP_ENV' 'development') -eq 'production') {
  foreach ($k in 'MASTER_PASSWORD', 'ADMIN_PASSWORD') {
    if ((Get-Setting $settings $k '') -eq '') { Fail "$k is empty in .env. Set it (or delete .env to generate a new one)." }
  }
}
if ($NamedTunnel -and (Get-Setting $settings 'CLOUDFLARE_TUNNEL_TOKEN' '') -eq '') {
  Fail 'CLOUDFLARE_TUNNEL_TOKEN is empty in .env. Add the token of your Cloudflare tunnel, or run without -NamedTunnel.'
}

# ------------------------------------------------------------------ 3. Ollama
Write-Step 'Choosing where the language model runs'
$profiles = @()
$useHostOllama = (-not $BundledOllama) -and (Test-Http 'http://localhost:11434/api/tags')
if ($useHostOllama) {
  $env:OLLAMA_BASE_URL = 'http://host.docker.internal:11434'
  Write-Ok 'Using the Ollama app installed on this computer.'
  $tags = $null
  try { $tags = Invoke-RestMethod -Uri 'http://localhost:11434/api/tags' -TimeoutSec 5 } catch { }
  $names = @()
  if ($tags -and $tags.models) { $names = @($tags.models | ForEach-Object { $_.name }) }
  if ($names -notcontains $model) {
    if (Get-Command ollama -ErrorAction SilentlyContinue) {
      Write-Note "Downloading model $model (about 2-5 GB, one time only)..."
      & ollama pull $model
      if ($LASTEXITCODE -ne 0) { Fail "Could not download $model with Ollama." }
    } else {
      Fail "Ollama is running but does not have $model. Run:  ollama pull $model"
    }
  }
  Write-Ok "Model $model is available."
} else {
  Remove-Item Env:OLLAMA_BASE_URL -ErrorAction SilentlyContinue
  $profiles += @('--profile', 'bundled-ollama')
  Write-Ok 'Running Ollama inside Docker (CPU). Installing the Ollama app makes answers faster.'
}

if ($NamedTunnel) { $profiles += @('--profile', 'tunnel-named') }
elseif (-not $NoTunnel) { $profiles += @('--profile', 'tunnel') }

# ------------------------------------------------------------------ 4. start
Write-Step 'Building and starting the app (the first run takes 10-20 minutes)'
$code = Invoke-Compose ($profiles + @('up', '-d', '--build', '--remove-orphans'))
if ($code -ne 0) { Fail 'docker compose up failed. Scroll up for the error.' }

if (-not $useHostOllama) {
  Write-Step "Making sure Ollama in Docker has $model"
  for ($i = 0; $i -lt 60; $i++) {
    & docker compose @profiles exec -T ollama ollama list *> $null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 2
  }
  & docker compose @profiles exec -T ollama ollama pull $model
  if ($LASTEXITCODE -ne 0) { Fail "Could not download $model inside Docker." }
}

Write-Step 'Waiting for the app to answer (the first start downloads the search models)'
$local = "http://localhost:$Port"
$deadline = (Get-Date).AddMinutes($StartupTimeoutMinutes)
while (-not (Test-Http "$local/api/health")) {
  # a backend that crashes on startup is restarted by Docker over and over: stop early
  $restarts = 0
  [int]::TryParse(((& docker inspect -f '{{.RestartCount}}' crag-backend 2>$null) | Select-Object -First 1), [ref]$restarts) | Out-Null
  if ($restarts -ge 3) {
    Write-Host ''
    & docker compose @profiles logs --tail 40 backend
    Fail "The backend keeps crashing on startup (restarted $restarts times). Its log is above; send it for help."
  }
  if ((Get-Date) -gt $deadline) {
    & docker compose @profiles logs --tail 40 backend
    Fail "The app did not start within $StartupTimeoutMinutes minutes. The backend log is above."
  }
  Write-Host '.' -NoNewline
  Start-Sleep -Seconds 5
}
Write-Host ''
Write-Ok "Running locally at $local"

# ------------------------------------------------------------------ 5. public link
$publicUrl = $null
if ($NamedTunnel) {
  Write-Ok 'Named tunnel started: use the hostname you configured in Cloudflare.'
} elseif (-not $NoTunnel) {
  Write-Step 'Opening the public link (Cloudflare quick tunnel)'
  for ($i = 0; $i -lt 45 -and -not $publicUrl; $i++) {
    $log = (& docker compose @profiles logs tunnel 2>&1 | Out-String)
    $m = [regex]::Match($log, 'https://[a-z0-9-]+\.trycloudflare\.com')
    if ($m.Success) { $publicUrl = $m.Value } else { Start-Sleep -Seconds 2 }
  }
  if (-not $publicUrl) {
    Write-Note 'Could not read the link yet. Run:  docker compose logs tunnel   and look for trycloudflare.com'
  }
}

# ------------------------------------------------------------------ summary
Write-Host ''
Write-Host '==============================================================' -ForegroundColor Green
Write-Host ' KL Property Assistant is running' -ForegroundColor Green
Write-Host '==============================================================' -ForegroundColor Green
Write-Host " This computer : $local"
if ($publicUrl) {
  Write-Host " Public link   : $publicUrl" -ForegroundColor Cyan
  try { Set-Clipboard -Value $publicUrl; Write-Host '                 (copied to the clipboard)' } catch { }
  Write-Host '                 A new link is created each time the app starts.'
}
if ((Get-Setting $settings 'DEMO_MODE' 'false') -eq 'true') {
  Write-Host (" Demo login    : {0} / {1}  (or the 'Use demo account' button)" -f (Get-Setting $settings 'DEMO_USERNAME' 'demo'), (Get-Setting $settings 'DEMO_PASSWORD' ''))
}
Write-Host ' Admin logins  : master / admin, passwords in .env (MASTER_PASSWORD, ADMIN_PASSWORD)'
Write-Host ''
Write-Host ' Keep this computer awake and connected while people use the link.'
Write-Host ' Stop with     : .\showcase.ps1 -Stop'
Write-Host ''
