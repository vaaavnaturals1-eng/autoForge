<#
.SYNOPSIS
    Uninstalls the AutoForge Windows Worker and n8n scheduled tasks.

.DESCRIPTION
    Removes the Windows Task Scheduler tasks created by install_windows_worker.ps1.

.PARAMETER TaskNames
    Names of the scheduled tasks to remove. Default: "AutoForgeWindowsWorker", "AutoForge-n8n".

.EXAMPLE
    .\scripts\uninstall_windows_worker.ps1

.EXAMPLE
    .\scripts\uninstall_windows_worker.ps1 -TaskNames "AutoForgeWindowsWorker", "AutoForge-n8n"
#>

param(
    [Parameter(Mandatory=$false)]
    [string[]]$TaskNames = @("AutoForgeWindowsWorker", "AutoForge-n8n")
)

# Require admin
if (-NOT ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error "This script requires Administrator privileges. Please run PowerShell as Administrator."
    exit 1
}

$removed = 0
foreach ($taskName in $TaskNames) {
    try {
        $task = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
        Write-Host "✅ Successfully uninstalled scheduled task: $taskName"
        $removed++
    } catch {
        Write-Warning "Task '$taskName' not found or already removed."
    }
}

if ($removed -gt 0) {
    Write-Host "✅ Uninstalled $removed AutoForge task(s)"
} else {
    Write-Host "No AutoForge tasks found to remove"
}