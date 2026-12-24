[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$state=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'latest.json') -Raw -Encoding UTF8|ConvertFrom-Json
foreach($job in $state.jobs){
 if(@(Get-Process -Name terminal64 -ErrorAction SilentlyContinue|Where-Object{$_.Path -eq (Join-Path $job.runtime 'terminal64.exe')}).Count){throw 'Terminal is still active; no collection or polling'}
}
python (Join-Path $PSScriptRoot '../../../tools/wave33_relative_risk/collect.py')
if($LASTEXITCODE -ne 0){throw 'Native validation gate failed; preserve original runtime and do not accept comparison'}
