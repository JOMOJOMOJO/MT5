[CmdletBinding()]
param([switch]$Execute)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$repoRoot=(Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
python (Join-Path $repoRoot 'tools/wave33_protected_runner/check_prepared.py')
if($LASTEXITCODE -ne 0){throw 'Frozen protected-runner prelaunch gate failed'}
$latest=Join-Path $PSScriptRoot 'latest.json'
$state=Get-Content -LiteralPath $latest -Raw -Encoding UTF8|ConvertFrom-Json
foreach($job in $state.jobs){
 if(@(Get-Process -Name terminal64,metatester64 -ErrorAction SilentlyContinue|Where-Object{$_.Path -and $_.Path.StartsWith($job.runtime+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)}).Count){throw 'Prepared runtime already active'}
 foreach($port in ([int]$job.port)..([int]$job.port+5)){
  if(@(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue).Count){throw 'Dedicated tester port range already in use'}
 }
}
if(!$Execute){Write-Output 'READY two windows/four native passes; not launched';return}
foreach($job in $state.jobs){
 try{
  $child=Start-Process -FilePath (Join-Path $job.runtime 'terminal64.exe') -ArgumentList '/portable',('/config:"'+$job.ini+'"') -WindowStyle Hidden -PassThru
  $job.status='LAUNCHED_AWAIT_USER_RESUME'
  $job|Add-Member -NotePropertyName process_id -NotePropertyValue $child.Id -Force
  $job|Add-Member -NotePropertyName launched_at_utc -NotePropertyValue ([datetime]::UtcNow.ToString('o')) -Force
  $state.status='LAUNCHED_AWAIT_USER_RESUME'
 }catch{
  $state.status='PARTIALLY_LAUNCHED_AWAIT_USER_RESUME';$job.status='LAUNCH_FAILED'
  $state|Add-Member -NotePropertyName launch_failure -NotePropertyValue $_.Exception.Message -Force
  $state|ConvertTo-Json -Depth 35|Set-Content -LiteralPath (Join-Path $state.output 'status.json') -Encoding UTF8
  $state|ConvertTo-Json -Depth 35|Set-Content -LiteralPath $latest -Encoding UTF8
  Write-Output 'PARTIAL_LAUNCH: stop assistant work until user resumes; no repair/polling';return
 }
 $state|ConvertTo-Json -Depth 35|Set-Content -LiteralPath (Join-Path $state.output 'status.json') -Encoding UTF8
 $state|ConvertTo-Json -Depth 35|Set-Content -LiteralPath $latest -Encoding UTF8
}
Write-Output ('LAUNCHED '+$state.batch+' windows=2025,2024H2 passes=4 PIDs='+($state.jobs.process_id -join ',')+'; stop assistant work until user resumes; no polling or analysis')
