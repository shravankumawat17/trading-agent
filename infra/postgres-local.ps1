[CmdletBinding()]
param(
    [ValidateSet('Start','Test','TestAll','Stop')]
    [string]$Action = 'Test',
    [ValidateRange(1024,65535)]
    [int]$Port = 55432,
    [string]$BinaryDirectory = ''
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$local = Join-Path $root '.local\postgres-test-binary'
$cluster = Join-Path $local 'cluster'
$passwordFile = Join-Path $local 'password.txt'
if (!$BinaryDirectory) { $BinaryDirectory = Join-Path $local 'runtime\bin' }
$bin = (Resolve-Path -LiteralPath $BinaryDirectory).Path
$ctl = Join-Path $bin 'pg_ctl.exe'
$initdb = Join-Path $bin 'initdb.exe'
if (!(Test-Path -LiteralPath $ctl) -or !(Test-Path -LiteralPath $initdb)) {
    throw "Supply a local PostgreSQL bin directory with pg_ctl.exe and initdb.exe."
}
if ($Action -eq 'Stop') {
    if (!(Test-Path -LiteralPath (Join-Path $cluster 'PG_VERSION'))) { return }
    & $ctl -D $cluster status | Out-Null
    if ($LASTEXITCODE -eq 0) {
        & $ctl -D $cluster -m fast -w stop
        if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL shutdown failed.' }
    }
    return
}
New-Item -ItemType Directory -Path $local -Force | Out-Null
if (!(Test-Path -LiteralPath (Join-Path $cluster 'PG_VERSION'))) {
    $password=[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')
    [IO.File]::WriteAllText($passwordFile,$password+[Environment]::NewLine,[Text.Encoding]::ASCII)
    & $initdb -D $cluster -U research_test -A scram-sha-256 "--pwfile=$passwordFile" --encoding=UTF8 --locale=C
    if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL initdb failed.' }
}
if (!(Test-Path -LiteralPath $passwordFile)) { throw "Missing local cluster credentials. The cluster will not be modified." }
& $ctl -D $cluster status | Out-Null
if ($LASTEXITCODE -ne 0) {
    & $ctl -D $cluster -l (Join-Path $local 'postgres.log') -o "-h 127.0.0.1 -p $Port" -w start
    if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL startup failed.' }
} else {
    $pidFile = Join-Path $cluster 'postmaster.pid'
    $actual = (Get-Content -LiteralPath $pidFile)[3]
    if ([int]$actual -ne $Port) { throw "Cluster already uses port $actual. Select that port or stop the cluster first." }
}
& (Join-Path $bin 'postgres.exe') --version
if ($Action -eq 'Start') { return }

$priorPassword=$env:PGPASSWORD
$priorTestUrl=$env:TEST_DATABASE_URL
$priorPort=$env:G0_PG_PORT
$priorPythonPath=$env:PYTHONPATH
$priorDbName=$env:G0_PG_DATABASE
Push-Location (Join-Path $root 'backend')
try {
    $env:PGPASSWORD=(Get-Content -LiteralPath $passwordFile -Raw).Trim()
    $env:G0_PG_PORT=[string]$Port
    $env:G0_PG_DATABASE='research_g0_'+[guid]::NewGuid().ToString('N')
    $env:PYTHONPATH='src'
    @"
import os
import psycopg
from psycopg import sql
with psycopg.connect(host="127.0.0.1", port=int(os.environ["G0_PG_PORT"]),
                     user="research_test", dbname="postgres", autocommit=True) as conn:
    conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(os.environ["G0_PG_DATABASE"])))
"@ | uv run python -
    if ($LASTEXITCODE -ne 0) { throw 'Could not create an isolated test database.' }
    Write-Output "Created blank test database $env:G0_PG_DATABASE on 127.0.0.1:$Port"
    $env:TEST_DATABASE_URL="postgresql+psycopg://research_test@127.0.0.1:$Port/$env:G0_PG_DATABASE"
    if ($Action -eq 'TestAll') {
        uv run pytest -q --tb=short
    } else {
        uv run pytest tests/db/test_postgres_foundation.py -q --tb=short
    }
    if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL tests failed.' }
} finally {
    $env:PGPASSWORD=$priorPassword
    $env:TEST_DATABASE_URL=$priorTestUrl
    $env:G0_PG_PORT=$priorPort
    $env:PYTHONPATH=$priorPythonPath
    $env:G0_PG_DATABASE=$priorDbName
    Pop-Location
}
