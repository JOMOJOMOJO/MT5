[CmdletBinding()]
param([switch]$Execute)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
function Hash([string]$path){return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
function SymbolDigest([string]$path){
 $items=@(Get-ChildItem -LiteralPath $path -Recurse -File|Sort-Object FullName|ForEach-Object{[pscustomobject]@{name=($_.FullName.Substring($path.Length));content=(Hash $_.FullName)}})
 $digest=[Security.Cryptography.SHA256]::Create()
 try{return ([BitConverter]::ToString($digest.ComputeHash([Text.Encoding]::UTF8.GetBytes(($items|ConvertTo-Json -Compress))))).Replace('-','').ToLowerInvariant()}finally{$digest.Dispose()}
}
$latest=Join-Path $PSScriptRoot 'latest.json'
$state=Get-Content -LiteralPath $latest -Raw -Encoding UTF8|ConvertFrom-Json
if($state.status -ne 'PREPARED' -or $state.arms.Count -ne 2){throw 'Fresh two-arm PREPARED state required'}
if($state.single_changed_parameter -ne 'InpSkipBothConfirmedOpposite' -or $state.date_to -ne '2026.01.01' -or $state.requested_tick_model -ne 4){throw 'Unexpected comparison identity'}
$deployment=Join-Path $state.output 'deployment.json'
if((Hash $deployment) -ne $state.deployment_sha256){throw 'Frozen deployment manifest changed'}
$deploy=Get-Content -LiteralPath $deployment -Raw -Encoding UTF8|ConvertFrom-Json
if($deploy.qa_status -ne 'BUILD_STATIC_PASS_NATIVE_PENDING'){throw 'Build/static gate missing'}
foreach($p in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $state.output ('frozen/'+$p.Name))) -ne $p.Value){throw ('Frozen evidence changed '+$p.Name)}}
$off=@($state.arms|Where-Object id -eq 'off');$on=@($state.arms|Where-Object id -eq 'on')
if($off.Count -ne 1 -or $on.Count -ne 1){throw 'Exactly one OFF and ON arm required'}
$delta=@($on[0].inputs.PSObject.Properties|Where-Object{$_.Name -ne 'InpRunTag' -and $_.Value -ne $off[0].inputs.($_.Name)}|ForEach-Object Name)
if(($delta -join ',') -ne 'InpSkipBothConfirmedOpposite'){throw 'Prepared settings are not a single-policy comparison'}
# Validate BOTH jobs, including all annual caches and symbol specifications, before starting either.
foreach($arm in $state.arms){
 foreach($p in $arm.artifact_sha256.PSObject.Properties){if((Hash (Join-Path $arm.runtime $p.Name)) -ne $p.Value){throw ('Prepared artifact changed '+$p.Name)}}
 if((Hash $arm.ini) -ne $arm.ini_sha256){throw 'Private ini changed'}
 foreach($p in $arm.cache_sha256.PSObject.Properties){if((Hash (Join-Path $arm.runtime ('bases/'+$state.source_server+'/'+$p.Name.Replace('history/','history/XAUUSD+/').Replace('ticks/','ticks/XAUUSD+/')))) -ne $p.Value){throw ('Prepared cache changed '+$p.Name)}}
 if((SymbolDigest (Join-Path $arm.runtime ('bases/'+$state.source_server+'/symbols'))) -ne $arm.symbols_sha256){throw 'Prepared symbol specifications changed'}
 $listener=@(Get-NetTCPConnection -LocalPort $arm.port -State Listen -ErrorAction SilentlyContinue)
 if($listener.Count){throw ('Dedicated tester port already in use '+$arm.port)}
 $started=@(Get-Process -Name terminal64 -ErrorAction SilentlyContinue|Where-Object{$_.Path -eq (Join-Path $arm.runtime 'terminal64.exe')})
 if($started.Count){throw ('Prepared terminal already running '+$arm.id)}
}
foreach($p in $off[0].cache_sha256.PSObject.Properties){if($on[0].cache_sha256.($p.Name) -ne $p.Value){throw ('Arm cache digests differ '+$p.Name)}}
if($off[0].symbols_sha256 -ne $on[0].symbols_sha256){throw 'Arm symbol digests differ'}
foreach($name in @('terminal64.exe','metatester64.exe')){if($off[0].artifact_sha256.($name) -ne $on[0].artifact_sha256.($name)){throw ('Arm runtime binaries differ '+$name)}}
if($off[0].artifact_sha256.'MQL5/Experts/Wave33OppositeConflictVerifier.ex5' -ne $on[0].artifact_sha256.'MQL5/Experts/Wave33OppositeConflictVerifier.ex5'){throw 'Arm EA digests differ'}
if(!$Execute){Write-Output ('READY '+$state.batch+' OFF/ON annual; not launched');return}
$launchError=$null
try{
 foreach($arm in $state.arms){
  $child=Start-Process -FilePath (Join-Path $arm.runtime 'terminal64.exe') -ArgumentList '/portable',('/config:"'+$arm.ini+'"') -WindowStyle Hidden -PassThru
  $arm.native_status='LAUNCHED_AWAIT_USER_RESUME'
  $arm|Add-Member -NotePropertyName process_id -NotePropertyValue $child.Id -Force
  $arm|Add-Member -NotePropertyName launched_at_utc -NotePropertyValue ([datetime]::UtcNow.ToString('o')) -Force
 }
 $state.status='LAUNCHED_AWAIT_USER_RESUME'
}catch{
 $state.status='PARTIAL_LAUNCH_REQUIRES_MANUAL_REVIEW';$launchError=$_.Exception
}
$state|ConvertTo-Json -Depth 20|Set-Content -LiteralPath (Join-Path $state.output 'status.json') -Encoding UTF8
$state|ConvertTo-Json -Depth 20|Set-Content -LiteralPath $latest -Encoding UTF8
if($null -ne $launchError){throw $launchError}
Write-Output ('LAUNCHED '+$state.batch+' OFF PID='+$off[0].process_id+' ON PID='+$on[0].process_id+'; stop assistant work until user resumes; no polling or analysis')
