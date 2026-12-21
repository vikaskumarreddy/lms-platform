param([string]$BackupDir = ".\backups")
$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

$DbFile = Join-Path $BackupDir "axisora_db_$Stamp.sql"
Write-Host "Backing up PostgreSQL database to $DbFile..."
docker compose exec -T postgres pg_dump -U axisora axisora_media > $DbFile

$MediaArchive = (Resolve-Path $BackupDir).Path
Write-Host "Backing up persistent media volume..."
docker run --rm -v axisora-media-engine_media_data:/media:ro -v "${MediaArchive}:/backup" alpine tar czf "/backup/axisora_media_$Stamp.tar.gz" -C /media .
Write-Host "Backup complete!"
