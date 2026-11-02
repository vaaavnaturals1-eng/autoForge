<#
.SYNOPSIS
    Installs AutoForge Windows Worker as a scheduled task.

.DESCRIPTION
    Creates a Windows Task Scheduler task that runs the AutoForge worker daily at 8:00 AM IST.
    The task runs using the existing Python virtual environment and captures logs.

.PARAMETER ScheduleTime
    Time to run the task daily (24-hour format). Default: "08:00" (8 AM IST).

.PARAMETER PythonPath
    Path to Python executable in the virtual environment. 
    Default: Auto-detects .venv/Scripts/python.exe in the repo root.

.PARAMETER RepoPath
    Path to the AutoForge repository. Default: Current directory.

.PARAMETER LogPath
    Path for Task Scheduler operational logs. Default: %LOCALAPPDATA%\AutoForge\Logs

.EXAMPLE
    .\scripts\install_windows_worker.ps1

.EXAMPLE
    .\scripts\install_windows_worker.ps1 -ScheduleTime "07:30" -PythonPath "C:\Python312\python.exe"

.NOTES
    - Requires Administrator privileges to register the scheduled task.
    - The task runs whether user is logged on or not (with stored credentials).
    - Configure Windows power settings to prevent sleep during scheduled time.
#>

param(
    [Parameter(Mandatory=$false)]
    [string]$ScheduleTime = "08:00",
    
    [Parameter(Mandatory=$false)]
    [string]$PythonPath = "",
    
    [Parameter(Mandatory=$false)]
    [string]$RepoPath = "",
    
    [Parameter(Mandatory=$false)]
    [string]$LogPath = ""
)

# Require admin
if (-NOT ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error "This script requires Administrator privileges. Please run PowerShell as Administrator."
    exit 1
}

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

if (-not $LogPath) {
    $LogPath = Join-Path $env:LOCALAPPDATA "AutoForge\Logs"
}

$WorkerScript = Join-Path $RepoPath "worker\windows_worker.py"
if (-not (Test-Path $WorkerScript)) {
    Write-Error "Worker script not found at $WorkerScript"
    exit 1
}

# Create log directory
New-Item -ItemType Directory -Force -Path $LogPath | Out-Null

# Task configuration
$TaskName = "AutoForgeWindowsWorker"
$TaskDescription = "AutoForge LinkedIn Scraping Worker - Runs daily to discover jobs and feed Neon DB"
$TaskAction = New-ScheduledTaskAction -Execute $PythonPath -Argument "`"$WorkerScript`"" -WorkingDirectory $RepoPath
$TaskTrigger = New-ScheduledTaskTrigger -Daily -At $ScheduleTime
$TaskSettings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -MultipleInstancesPolicy IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 10)

# Principal: Run whether user is logged on or not (requires stored credentials)
$TaskPrincipal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest

# Register task
try {
    # Remove existing task if present
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Removed existing task: $TaskName"
    }
    
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Description $TaskDescription `
        -Action $TaskAction `
        -Trigger $TaskTrigger `
        -Settings $TaskSettings `
        -Principal $TaskPrincipal `
        -Force
    
    Write-Host "✅ Successfully installed AutoForge Windows Worker as scheduled task: $TaskName"
    Write-Host "   Schedule: Daily at $ScheduleTime"
    Write-Host "   Python: $PythonPath"
    Write-Host "   Script: $WorkerScript"
    Write-Host "   Working Dir: $RepoPath"
    Write-Host "   Logs: $LogPath"
    Write-Host ""
    Write-Host "To test run manually:"
    Write-Host "  Start-ScheduledTask -TaskName $TaskName"
    Write-Host ""
    Write-Host "To view task history:"
    Write-Host "  Get-ScheduledTaskInfo -TaskName $TaskName"
    Write-Host ""
    Write-Host "⚠️  IMPORTANT: Configure Windows Power Settings:"
    Write-Host "   - Prevent sleep during scheduled time"
    Write-Host "   - Or enable 'Wake the computer to run this task' in task conditions"
    
} catch {
    Write-Error "Failed to register scheduled task: $_"
    exit 1
}