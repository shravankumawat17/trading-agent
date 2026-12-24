param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("Backup", "Restore", "VerifyRoundtrip")]
    [string]$Action,

    [int]$Port = 55432,
    [string]$HostName = "127.0.0.1",
    [string]$UserName = "research_test",
    [string]$DatabaseName = "postgres",
    [string]$BackupPath = ".local/backups/rupeelens.dump",
    [string]$BinaryDirectory = ".local/postgres-test-binary/runtime/bin",
    [string]$PasswordFile = ".local/postgres-test-binary/password.txt"
)

$ErrorActionPreference = "Stop"

function Resolve-PgTool([string]$ToolName) {
    $local = Join-Path $BinaryDirectory "$ToolName.exe"
    if (Test-Path $local) {
        return (Resolve-Path $local).Path
    }
    $cmd = Get-Command $ToolName -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }
    throw "PostgreSQL tool '$ToolName' not found in '$BinaryDirectory' or PATH."
}

if (-not $env:PGPASSWORD -and (Test-Path $PasswordFile)) {
    $env:PGPASSWORD = (Get-Content -LiteralPath $PasswordFile -Raw).Trim()
}

$pgDump = Resolve-PgTool "pg_dump"
$pgRestore = Resolve-PgTool "pg_restore"
$psql = Resolve-PgTool "psql"

if ($Action -eq "Backup") {
    $dir = Split-Path -Parent $BackupPath
    if ($dir -and -not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    & $pgDump -h $HostName -p $Port -U $UserName -d $DatabaseName -Fc -f $BackupPath
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed with exit code $LASTEXITCODE" }
    Write-Output "Backup written to $BackupPath"
}
elseif ($Action -eq "Restore") {
    if (-not (Test-Path $BackupPath)) { throw "Backup file not found: $BackupPath" }
    & $pgRestore -h $HostName -p $Port -U $UserName -d $DatabaseName --clean --if-exists --no-owner $BackupPath
    if ($LASTEXITCODE -ne 0) { throw "pg_restore failed with exit code $LASTEXITCODE" }
    Write-Output "Restored $BackupPath into $DatabaseName"
}
elseif ($Action -eq "VerifyRoundtrip") {
    $tmpDir = Split-Path -Parent $BackupPath
    if ($tmpDir -and -not (Test-Path $tmpDir)) {
        New-Item -ItemType Directory -Path $tmpDir -Force | Out-Null
    }
    & $pgDump -h $HostName -p $Port -U $UserName -d $DatabaseName -Fc -f $BackupPath
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed with exit code $LASTEXITCODE" }

    $verifyDb = "verify_restore_" + ([guid]::NewGuid().ToString("N").Substring(0, 12))
    & $psql -h $HostName -p $Port -U $UserName -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE `"$verifyDb`";"
    if ($LASTEXITCODE -ne 0) { throw "Failed to create verification database $verifyDb" }

    try {
        & $pgRestore -h $HostName -p $Port -U $UserName -d $verifyDb --no-owner $BackupPath
        if ($LASTEXITCODE -ne 0) { throw "pg_restore into $verifyDb failed with exit code $LASTEXITCODE" }

        $srcCount = (& $psql -h $HostName -p $Port -U $UserName -d $DatabaseName -t -A -c "SELECT COUNT(*) FROM research_runs;").Trim()
        $dstCount = (& $psql -h $HostName -p $Port -U $UserName -d $verifyDb -t -A -c "SELECT COUNT(*) FROM research_runs;").Trim()
        if ($srcCount -ne $dstCount) {
            throw "Verification mismatch: source research_runs=$srcCount, restored=$dstCount"
        }
        Write-Output "Backup/restore verified cleanly (source=$srcCount, restored=$dstCount, db=$verifyDb)"
    }
    finally {
        & $psql -h $HostName -p $Port -U $UserName -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$verifyDb';" | Out-Null
        & $psql -h $HostName -p $Port -U $UserName -d postgres -c "DROP DATABASE IF EXISTS `"$verifyDb`";" | Out-Null
    }
}
