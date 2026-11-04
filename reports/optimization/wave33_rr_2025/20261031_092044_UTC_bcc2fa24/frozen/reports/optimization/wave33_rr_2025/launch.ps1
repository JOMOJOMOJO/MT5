[CmdletBinding()]
param([switch]$Execute)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
function Hash([string]$path){return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
function SymbolDigest([string]$path){
 $payload=@(Get-ChildItem -LiteralPath $path -Recurse -File|Sort-Object FullName|ForEach-Object{[pscustomobject]@{name=$_.FullName.Substring($path.Length);content=(Hash $_.FullName)}})|ConvertTo-Json -Compress
 $digest=[Security.Cryptography.SHA256]::Create();try{return ([BitConverter]::ToString($digest.ComputeHash([Text.Encoding]::UTF8.GetBytes($payload)))).Replace('-','').ToLowerInvariant()}finally{$digest.Dispose()}
}
$latest=Join-Path $PSScriptRoot 'latest.json';$state=Get-Content -LiteralPath $latest -Raw -Encoding UTF8|ConvertFrom-Json
if($state.status -ne 'PREPARED' -or $state.optimization -ne 1 -or $state.optimization_criterion -ne 0 -or $state.forward_mode -ne 0 -or $state.expected_passes -ne 2 -or ($state.reward_grid -join ',') -ne '1.0,1.2' -or $state.single_changed_parameter -ne 'InpRewardR'){throw 'Fresh frozen two-pass optimization required'}
$deployment=Join-Path $state.output 'deployment.json';if((Hash $deployment) -ne $state.deployment_sha256){throw 'Frozen deployment changed'}
$deploy=Get-Content -LiteralPath $deployment -Raw -Encoding UTF8|ConvertFrom-Json
if($deploy.qa_status -ne 'BUILD_STATIC_PASS_NATIVE_PENDING'){throw 'Build/static gate missing'}
foreach($p in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $state.output ('frozen/'+$p.Name))) -ne $p.Value){throw ('Frozen artifact changed '+$p.Name)}}
$job=$state.job
if($job.inputs.InpRewardR -ne '1.0||1.0||0.2||1.2||Y' -or $job.inputs.InpFixedEntryRRAudit -ne 'true' -or $job.inputs.InpFixedEntryRRFile -ne $state.cohort.file_common_name){throw 'RR/cohort input identity changed'}
$optimized=@($job.inputs.PSObject.Properties|Where-Object{$_.Value -match '\|\|Y$'}|ForEach-Object Name)
if(($optimized -join ',') -ne 'InpRewardR'){throw 'Unexpected extra optimized parameter'}
foreach($p in $job.artifact_sha256.PSObject.Properties){if((Hash (Join-Path $job.runtime $p.Name)) -ne $p.Value){throw ('Runtime artifact changed '+$p.Name)}}
if((Hash $job.ini) -ne $job.ini_sha256){throw 'Private ini changed'}
if((Hash $state.cohort.file_common_path) -ne $state.cohort.sha256){throw 'Fixed cohort changed'}
foreach($p in $job.cache_sha256.PSObject.Properties){$path=Join-Path $job.runtime ('bases/'+$state.source_server+'/'+$p.Name.Replace('history/','history/XAUUSD+/').Replace('ticks/','ticks/XAUUSD+/'));if((Hash $path) -ne $p.Value){throw ('Runtime cache changed '+$p.Name)}}
if((SymbolDigest (Join-Path $job.runtime ('bases/'+$state.source_server+'/symbols'))) -ne $job.symbols_sha256){throw 'Runtime symbols changed'}
if(@(Get-NetTCPConnection -LocalPort $job.port -State Listen -ErrorAction SilentlyContinue).Count){throw 'Dedicated tester port already in use'}
if(@(Get-Process -Name terminal64 -ErrorAction SilentlyContinue|Where-Object{$_.Path -eq (Join-Path $job.runtime 'terminal64.exe')}).Count){throw 'Prepared terminal already running'}
$existing=@(Get-ChildItem -LiteralPath (Split-Path -Parent $state.cohort.file_common_path) -Filter ($state.tag_prefix+'*_config.csv') -File)
if($existing.Count){throw 'Run prefix already has pass output; refuse stale result reuse'}
if(!$Execute){Write-Output ('READY '+$state.batch+' Optimization=1 RR1.0/1.2; not launched');return}
$child=Start-Process -FilePath (Join-Path $job.runtime 'terminal64.exe') -ArgumentList '/portable',('/config:"'+$job.ini+'"') -WindowStyle Hidden -PassThru
$state.status='LAUNCHED_AWAIT_USER_RESUME';$state|Add-Member -NotePropertyName process_id -NotePropertyValue $child.Id -Force
$state|Add-Member -NotePropertyName launched_at_utc -NotePropertyValue ([datetime]::UtcNow.ToString('o')) -Force
$state|ConvertTo-Json -Depth 30|Set-Content -LiteralPath (Join-Path $state.output 'status.json') -Encoding UTF8
$state|ConvertTo-Json -Depth 30|Set-Content -LiteralPath $latest -Encoding UTF8
Write-Output ('LAUNCHED '+$state.batch+' PID='+$child.Id+' actual MT5 two-pass optimization; stop assistant work until user resumes; no polling or analysis')
