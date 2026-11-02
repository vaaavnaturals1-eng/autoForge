<#
.SYNOPSIS
    Runs the AutoForge Windows Worker manually.

.DESCRIPTION
    Executes the worker script with the configured Python environment.
    Useful for testing and manual runs outside of Task Scheduler.

.PARAMETER Headed
    Run browser in headed (visible) mode for debugging.

.PARAMETER Query
    Single search query to process (for testing).

.PARAMETER MaxPosts
    Maximum posts per query (for testing).

.PARAMETER LogLevel
    Logging level: DEBUG, INFO, WARNING, ERROR. Default: INFO.

.PARAMETER PythonPath
    Path to Python executable. Default: .venv/Scripts/python.exe in repo root.

.PARAMETER RepoPath
    Path to AutoForge repository. Default: Current directory.

.EXAMPLE
    .\scripts\run_windows_worker.ps1

.EXAMPLE
    .\scripts\run_windows_worker.ps1 -Headed -Query "Playwright hiring" -MaxPosts 5 -LogLevel DEBUG

.EXAMPLE
    .\scripts\run_windows_worker.ps1 -PythonPath "C:\Python312\python.exe"
#>

param(
    [Parameter(Mandatory=$false)]
    [switch]$Headed,
    
    [Parameter(Mandatory=$false)]
    [string]$Query = "",
    
    [Parameter(Mandatory=$false)]
    [int]$MaxPosts = 0,
    
    [Parameter(Mandatory=$false)]
    [ValidateSet("DEBUG", "INFO", "WARNING", "ERROR")]
    [string]$LogLevel = "INFO",
    
    [Parameter(Mandatory=$false)]
    [string]$PythonPath = "",
    
    [Parameter(Mandatory=$false)]
    [string]$RepoPath = ""
)

# Determine paths
if (-not $RepoPath) {
    $RepoPath = (Get-Location).Path
}
$RepoPath = Resolve-Path $RepoPath

if (-not $PythonPath) {
    $PythonPath = Join-Path $RepoPath ".venv\Scripts\python.exe"
    if (-not (Test-Path $PythonPath)) {
        Write-Error "Python not found at $PythonPath. Specify -PythonPath parameter."
        exit 1
    }
}

$WorkerScript = Join-Path $RepoPath "worker\windows_worker.py"
if (-not (Test-Path $WorkerScript)) {
    Write-Error "Worker script not found at $WorkerScript"
    exit 1
}

# Build arguments
$Args = @()
if ($Headed) { $Args += "--headed" }
if ($Query) { $Args += "--query", $Query }
if ($MaxPosts -gt 0) { $Args += "--max-posts", $MaxPosts }
$Args += "--log-level", $LogLevel

Write-Host "Starting AutoForge Windows Worker..."
Write-Host "  Python: $PythonPath"
Write-Host "  Script: $WorkerScript"
Write-Host "  Args: $($Args -join ' ')"
Write-Host "  Working Dir: $RepoPath"
Write-Host ""

# Load .env file if exists
$EnvFile = Join-Path $RepoPath ".env"
if (Test-Path $EnvFile) {
    Write-Host "Loading environment from $EnvFile"
    $envContent = Get-Content $EnvFile -Raw
    foreach ($line in $envContent -split "`n") {
        $line = $line.Trim()
        if ($line -and -not $line.StartsWith("#")) {
            $parts = $line -split "=", 2
            if ($parts.Count -eq 2) {
                $env:$parts[0] = $parts[1].Trim('"')
            }
        }
    }
}

# Run worker
$ExitCode = 0
try {
    & $PythonPath $WorkerScript @Args
    $ExitCode = $LASTEXITCODE
} catch {
    Write-Error "Worker execution failed: $_"
    $ExitCode = 1
}

if ($ExitCode -eq 0) {
    Write-Host ""
    Write-Host "✅ Worker completed successfully"
} elseif ($ExitCode -eq 1) {
    Write-Host ""
    Write-Host "❌ Worker failed"
} else {
    Write-Host ""
    Write-Host "⚠️  Worker exited with code $ExitCode"
}

exit $ExitCode