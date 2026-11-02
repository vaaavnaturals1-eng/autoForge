<#
.SYNOPSIS
    Uninstalls the AutoForge Windows Worker scheduled task.

.DESCRIPTION
    Removes the Windows Task Scheduler task created by install_windows_worker.ps1.

.PARAMETER TaskName
    Name of the scheduled task to remove. Default: "AutoForgeWindowsWorker".

.EXAMPLE
    .\scripts\uninstall_windows_worker.ps1

.EXAMPLE
    .\scripts\uninstall_windows_worker.ps1 -TaskName "MyCustomTaskName"
#>

param(
    [Parameter(Mandatory=$false)]
    [string]$TaskName = "AutoForgeWindowsWorker"
)

# Require admin
if (-NOT ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error "This script requires Administrator privileges. Please run PowerShell as Administrator."
    exit 1
}

try {
    $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "✅ Successfully uninstalled scheduled task: $TaskName"
} catch {
    Write-Warning "Task '$TaskName' not found or already removed."
    exit 0
}