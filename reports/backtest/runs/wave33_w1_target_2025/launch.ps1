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
if($state.status -ne 'PREPARED' -or $state.optimization -ne 0 -or ($state.expected_modes -join ',') -ne 'rr1,w1' -or $state.orders_sent -ne 0){throw 'Fresh frozen no-order paired diagnostic required'}
$deployment=Join-Path $state.output 'deployment.json';if((Hash $deployment) -ne $state.deployment_sha256){throw 'Frozen deployment changed'}
$deploy=Get-Content -LiteralPath $deployment -Raw -Encoding UTF8|ConvertFrom-Json
if($deploy.qa_status -ne 'BUILD_STATIC_PASS_NATIVE_PENDING'){throw 'Build/static gate missing'}
foreach($p in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $state.output ('frozen/'+$p.Name))) -ne $p.Value){throw ('Frozen artifact changed '+$p.Name)}}
$job=$state.job
if(@($job.inputs.PSObject.Properties).Count -ne 3 -or $job.inputs.InpCohortFile -ne $state.cohort.file_common_name -or $job.inputs.InpRunTag -ne $state.tag -or $job.inputs.InpMaxHoldHours -ne '24.0'){throw 'Diagnostic input identity changed'}
foreach($p in $job.artifact_sha256.PSObject.Properties){if((Hash (Join-Path $job.runtime $p.Name)) -ne $p.Value){throw ('Runtime artifact changed '+$p.Name)}}
if((Hash $job.ini) -ne $job.ini_sha256){throw 'Private ini changed'}
if((Hash $state.cohort.file_common_path) -ne $state.cohort.sha256){throw 'Frozen cohort changed'}
foreach($p in $job.cache_sha256.PSObject.Properties){$path=Join-Path $job.runtime ('bases/'+$state.source_server+'/'+$p.Name.Replace('history/','history/XAUUSD+/').Replace('ticks/','ticks/XAUUSD+/'));if((Hash $path) -ne $p.Value){throw ('Runtime cache changed '+$p.Name)}}
if((SymbolDigest (Join-Path $job.runtime ('bases/'+$state.source_server+'/symbols'))) -ne $job.symbols_sha256){throw 'Runtime symbol tree changed'}
if(@(Get-NetTCPConnection -LocalPort $job.port -State Listen -ErrorAction SilentlyContinue).Count){throw 'Dedicated tester port already in use'}
if(@(Get-Process -Name terminal64 -ErrorAction SilentlyContinue|Where-Object{$_.Path -eq (Join-Path $job.runtime 'terminal64.exe')}).Count){throw 'Prepared terminal already running'}
$common=Split-Path -Parent $state.cohort.file_common_path
if(@(Get-ChildItem -LiteralPath $common -Filter ($state.tag+'*_config.csv') -File).Count -or @(Get-ChildItem -LiteralPath $common -Filter ($state.tag+'*_fixed_entry_wave1*.csv') -File).Count){throw 'Prefix already has output; no stale evidence reuse'}
if(!$Execute){Write-Output ('READY '+$state.batch+' no-order paired diagnostic; not launched');return}
$child=Start-Process -FilePath (Join-Path $job.runtime 'terminal64.exe') -ArgumentList '/portable',('/config:"'+$job.ini+'"') -WindowStyle Hidden -PassThru
$state.status='LAUNCHED_AWAIT_USER_RESUME';$state|Add-Member -NotePropertyName process_id -NotePropertyValue $child.Id -Force
$state|Add-Member -NotePropertyName launched_at_utc -NotePropertyValue ([datetime]::UtcNow.ToString('o')) -Force
$state|ConvertTo-Json -Depth 30|Set-Content -LiteralPath (Join-Path $state.output 'status.json') -Encoding UTF8
$state|ConvertTo-Json -Depth 30|Set-Content -LiteralPath $latest -Encoding UTF8
Write-Output ('LAUNCHED '+$state.batch+' PID='+$child.Id+' no-order paired diagnostic; stop assistant work until user resumes; no polling or analysis')
