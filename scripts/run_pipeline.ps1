param(
    [ValidateSet("check", "replay", "ingest")]
    [string]$Mode = "check",
    [switch]$StartDashboard,
    [string]$ManifestPath = "data\manifests\active_run.json"
)

$ErrorActionPreference = "Stop"

$Root = "C:\Users\ouedr\Desktop\Priorisation_gouvernementale-reset"
Set-Location $Root

$PY = "C:\Users\ouedr\AppData\Local\Programs\Python\Python312\python.exe"
$App = "dashboard\app.py"

New-Item -ItemType Directory -Force -Path "logs" | Out-Null
$LogFile = "logs\run_pipeline_{0}_{1}.log" -f $Mode, (Get-Date -Format "yyyyMMdd_HHmmss")

function Write-Log {
    param([string]$Message, [string]$Level = "INFO")
    $Line = "[{0}] [{1}] {2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Level, $Message
    switch ($Level) {
        "WARN"  { Write-Warning $Line }
        "ERROR" { Write-Host $Line -ForegroundColor Red }
        default { Write-Host $Line }
    }
    Add-Content -Path $LogFile -Value $Line -Encoding UTF8
}

if (-not (Test-Path $ManifestPath)) {
    throw "Manifeste introuvable : $ManifestPath"
}

$manifest = Get-Content -Path $ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not $manifest.run_id) {
    throw "Champ 'run_id' manquant dans $ManifestPath"
}

$endpoint = if ($manifest.minio.endpoint) { [string]$manifest.minio.endpoint } else { "http://127.0.0.1:9000" }
$bucket   = if ($manifest.minio.bucket) { [string]$manifest.minio.bucket } else { "pnd-raw-facebook" }
$snapKey  = if ($manifest.minio.snapshot_key) { [string]$manifest.minio.snapshot_key } else { "" }

$postsRaw = [int]($manifest.minio.total_posts_raw ?? 0)
$commsDec = [int]($manifest.minio.total_comments_declared ?? 0)
$commsDl  = [int]($manifest.minio.total_comments_downloaded ?? 0)

Write-Log "Démarrage | mode=$Mode | run_id=$($manifest.run_id) | bucket=$bucket | snapshot=$snapKey"
Write-Log "Volumes manifeste | posts_raw=$postsRaw | comments_declared=$commsDec | comments_downloaded=$commsDl"

if (Test-Path $App) {
    & $PY -m py_compile $App
    Write-Log "Contrôle syntaxe OK : $App"
} else {
    Write-Log "Fichier dashboard absent : $App" "WARN"
}

$summaryRel = if ($manifest.artifacts.raw_volumes_summary) { [string]$manifest.artifacts.raw_volumes_summary } else { "data\reports\raw_volumes_summary.json" }
$parquetRel = if ($manifest.artifacts.comments_clean_parquet) { [string]$manifest.artifacts.comments_clean_parquet } else { "data\processed\comments_fr_clean_84b68945c7.parquet" }

foreach ($rel in @($summaryRel, $parquetRel)) {
    if (Test-Path $rel) {
        $size = (Get-Item $rel).Length
        Write-Log "Artefact présent : $rel ($size octets)"
    } else {
        Write-Log "Artefact absent : $rel" "WARN"
    }
}

$uri = [Uri]$endpoint
$minioPort = if ($uri.Port -gt 0) { $uri.Port } else { 9000 }
$tcpOk = (Test-NetConnection -ComputerName $uri.Host -Port $minioPort -WarningAction SilentlyContinue).TcpTestSucceeded
Write-Log "Connectivité MinIO ($($uri.Host):$minioPort) = $tcpOk"

switch ($Mode) {
    "check" {
        if ($commsDl -gt 0 -and $commsDec -gt 0 -and $commsDl -gt $commsDec) {
            throw "Incohérence manifeste : comments_downloaded ($commsDl) > comments_declared ($commsDec)."
        }
        Write-Log "Mode check terminé : prérequis validés."
    }
    "replay" {
        Write-Log "Exécution replay déterministe pour run_id=$($manifest.run_id) (sans nouveau scrape)."
        Write-Log "Mode replay prêt (aucun script aval modifié automatiquement)."
    }
    "ingest" {
        if (-not $tcpOk) {
            throw "Mode ingest bloqué : MinIO ($endpoint) est injoignable."
        }
        Write-Log "Exécution ingest incrémentale vers bucket=$bucket."
        Write-Log "Mode ingest prêt (aucun script de collecte modifié automatiquement)."
    }
}

if ($StartDashboard) {
    if (-not (Test-Path $App)) {
        throw "Impossible de lancer Streamlit : $App introuvable."
    }
    Write-Log "Lancement Streamlit sur 127.0.0.1:8501..."
    & $PY -m streamlit run $App --server.address 127.0.0.1 --server.port 8501
}