param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9._-]{0,120}$')]
    [string] $Servidor
)
$ErrorActionPreference = 'Stop'
$taskName = 'Crossing - Dialogo Muse e Codex'
$scriptPath = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'ponte_codex.py')).Path
$pythonw = (Get-Command pythonw.exe -CommandType Application | Select-Object -First 1).Source
$who = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$identity = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
$atLogin = New-ScheduledTaskTrigger -AtLogOn -User $who
$arguments = '-IB "' + $scriptPath + '" monitorar --servidor ' + $Servidor
$action = New-ScheduledTaskAction -Execute $pythonw -Argument $arguments -WorkingDirectory $PSScriptRoot
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew `
    -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
$existing = Get-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction SilentlyContinue
if ($existing) {
    if ($existing.Actions.Arguments -ne $arguments -or $existing.Actions.Execute -ne $pythonw) {
        throw 'Ja existe outra tarefa com este nome. Revise a acao antes de atualizar.'
    }
    Enable-ScheduledTask -TaskName $taskName -TaskPath '\' | Out-Null
} else {
    Register-ScheduledTask -TaskName $taskName -TaskPath '\' -Action $action -Trigger $atLogin `
        -Principal $identity -Settings $settings `
        -Description 'Responde a mensagens da pauta privada do Crossing via Codex. Requer a sessao do usuario e acesso ao Linux.' | Out-Null
}
Start-ScheduledTask -TaskName $taskName -TaskPath '\'
Get-ScheduledTask -TaskName $taskName -TaskPath '\' | Select-Object TaskName,State
