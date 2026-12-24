[CmdletBinding()]
param(
 [string]$SourceDataRoot='D:\CodexMT5Wave33H1Wait\20261029_050414_UTC_c2978fbf\off',
 [string]$RuntimeSeed='D:\CodexMT5Wave33H1Wait\20261029_050414_UTC_c2978fbf\off',
 [string]$RuntimeParent='D:\CodexMT5Wave33W1Cap',
 [switch]$RetryInterrupted
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$repo=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../..'))
function Hash([string]$path){return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
function SaveJson($value,[string]$path){ConvertTo-Json -InputObject $value -Depth 30|Set-Content -LiteralPath $path -Encoding UTF8}
function SymbolFiles([string]$path){return @(Get-ChildItem -LiteralPath $path -Recurse -File|Sort-Object FullName|ForEach-Object{[pscustomobject]@{name=$_.FullName.Substring($path.Length);sha256=(Hash $_.FullName)}})}
function SymbolDigest([string]$path){
 $payload=@(Get-ChildItem -LiteralPath $path -Recurse -File|Sort-Object FullName|ForEach-Object{[pscustomobject]@{name=$_.FullName.Substring($path.Length);content=(Hash $_.FullName)}})|ConvertTo-Json -Compress
 $digest=[Security.Cryptography.SHA256]::Create()
 try{return ([BitConverter]::ToString($digest.ComputeHash([Text.Encoding]::UTF8.GetBytes($payload)))).Replace('-','').ToLowerInvariant()}finally{$digest.Dispose()}
}
$latest=Join-Path $PSScriptRoot 'latest.json'
$retryRecord=$null
if(Test-Path -LiteralPath $latest){
 $previous=Get-Content -LiteralPath $latest -Raw -Encoding UTF8|ConvertFrom-Json
 if($previous.status -ne 'RESULTS_COLLECTED'){
  if(!$RetryInterrupted -or $previous.status -ne 'INTERRUPTED_USER_STOP'){throw 'Previous batch is not collected; retry requires an explicitly requested, documented interrupted run'}
  $priorStatusPath=Join-Path $previous.output 'status.json'
  $priorTerminationPath=Join-Path $previous.output 'termination_check.json'
  if((Hash $priorStatusPath) -ne (Hash $latest)){throw 'Interrupted batch status and latest pointer disagree'}
  $priorTermination=Get-Content -LiteralPath $priorTerminationPath -Raw -Encoding UTF8|ConvertFrom-Json
  if($priorTermination.status -ne 'CENSORED_AT_USER_STOP' -or $priorTermination.batch -ne $previous.batch -or $priorTermination.completed_passes -ne 0 -or $priorTermination.expected_passes -ne 2){throw 'Interrupted-run evidence is incomplete; do not replace its pointer'}
  $priorRuntime=[IO.Path]::GetFullPath($previous.job.runtime).TrimEnd('\')
  $priorActive=@(Get-Process -Name terminal64,metatester64 -ErrorAction SilentlyContinue|Where-Object{$_.Path -and $_.Path.StartsWith($priorRuntime+'\',[StringComparison]::OrdinalIgnoreCase)})
  if($priorActive.Count){throw 'Interrupted runtime is still active; refuse concurrent retry'}
  $retryRecord=[ordered]@{batch=$previous.batch;status=$previous.status;status_file=$priorStatusPath;status_sha256=(Hash $priorStatusPath);termination_file=$priorTerminationPath;termination_sha256=(Hash $priorTerminationPath);explicit_retry_switch=$true;prior_runtime_inactive=$true;preserve_prior_results=$true}
 }
}
$deploymentPath=Join-Path $repo 'reports/qa/w33_w1_cap_20261104/deployment.json'
$deploy=Get-Content -LiteralPath $deploymentPath -Raw -Encoding UTF8|ConvertFrom-Json
if($deploy.qa_status -ne 'BUILD_STATIC_PASS_NATIVE_PENDING'){throw 'Build/static gate missing'}
foreach($p in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $repo $p.Name)) -ne $p.Value){throw ('Verified artifact changed '+$p.Name)}}
$required=@('mql/Experts/Wave33Wave1CapVerifier.ex5','presets/wave33/Wave33Wave1Cap_v203_B_OPT.set',
 'mql/Scripts/Wave33Wave1CapTests.ex5','reports/qa/w33_w1_cap_20261104/build/ea_compile.log','reports/qa/w33_w1_cap_20261104/build/tests_compile.log',
 'reports/optimization/wave33_w1_cap_2025/PLAN.md','reports/optimization/wave33_w1_cap_2025/prepare.ps1','reports/optimization/wave33_w1_cap_2025/launch.ps1','reports/optimization/wave33_w1_cap_2025/collect_results.ps1',
 'presets/wave33/Wave33RewardRatio_v201_B_RR100.set')
foreach($path in $required){if($path -notin @($deploy.files_sha256.PSObject.Properties.Name)){throw ('Deployment must freeze '+$path)}}
# Every repo-relative quoted include in both EA and self-test must be frozen.
$todo=[Collections.Generic.Queue[string]]::new();$seen=@{}
foreach($path in @('mql/Experts/Wave33Wave1CapVerifier.mq5','mql/Scripts/Wave33Wave1CapTests.mq5')){$todo.Enqueue((Join-Path $repo $path))}
while($todo.Count){
 $path=[IO.Path]::GetFullPath($todo.Dequeue());if($seen.ContainsKey($path)){continue};$seen[$path]=$true
 if(!$path.StartsWith($repo+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)){throw 'Local include leaves repository'}
 $rel=$path.Substring($repo.Length+1).Replace('\','/')
 if($rel -notin @($deploy.files_sha256.PSObject.Properties.Name)){throw ('Deployment missing include/source '+$rel)}
 $source=Get-Content -LiteralPath $path -Raw -Encoding UTF8
 foreach($match in [regex]::Matches($source,'(?m)^\s*#include\s+"([^"]+)"')){$todo.Enqueue((Join-Path (Split-Path -Parent $path) $match.Groups[1].Value))}
}
foreach($path in $required[3..4]){if((Get-Content -LiteralPath (Join-Path $repo $path) -Raw) -notmatch 'Result:\s+0 errors,\s+0 warnings'){throw ('Clean compile log not verified '+$path)}}
$preset=Join-Path $repo $required[1];$settings=[ordered]@{}
foreach($line in Get-Content -LiteralPath $preset -Encoding ASCII){if($line -match '^(Inp\w+)=(.*)$'){if($settings.Contains($matches[1])){throw 'Duplicate input'};$settings[$matches[1]]=$matches[2]}}
if($settings.Count -ne 81){throw 'Exactly81 inputs required'}
if($settings.InpCapTPAtWave1 -ne 'false||false||0||true||Y' -or $settings.InpRewardR -ne '1.0'){throw 'Frozen boolean cap grid and RR1 required'}
$optimized=@($settings.Keys|Where-Object{$settings[$_] -match '\|\|Y$'})
if(($optimized -join ',') -ne 'InpCapTPAtWave1'){throw 'Only cap policy may be optimized'}
foreach($key in $settings.Keys){if($key -ne 'InpCapTPAtWave1' -and $settings[$key] -match '\|\|'){throw ('Unexpected optimization range '+$key)}}
$baselineInputs=[ordered]@{}
foreach($line in Get-Content -LiteralPath (Join-Path $repo 'presets/wave33/Wave33RewardRatio_v201_B_RR100.set') -Encoding ASCII){if($line -match '^(Inp\w+)=(.*)$'){$baselineInputs[$matches[1]]=$matches[2]}}
foreach($key in $baselineInputs.Keys){if($key -ne 'InpRunTag' -and $settings[$key] -ne $baselineInputs[$key]){throw ('Non-cap strategy/render input changed '+$key)}}
if($settings.InpFixedEntryRRAudit -ne 'false' -or $settings.InpFixedEntryRRFile -ne ''){throw 'Fixed quote-cohort observer must stay disabled/empty'}
$identity=[IO.File]::ReadAllText((Join-Path $SourceDataRoot 'config/common.ini'))
$server=[regex]::Match($identity,'(?m)^Server=(.+)\r?$').Groups[1].Value.Trim()
$privateLogin=[regex]::Match($identity,'(?m)^Login=(\d+)\s*$').Groups[1].Value
if($server -ne 'Bybit-Live' -or !$privateLogin){throw 'Preserved Bybit identity missing'}
$base=Join-Path $SourceDataRoot ('bases/'+$server);$sourceCache=@{};$sourcePaths=@{}
foreach($year in @(2024,2025)){$key='history/'+$year+'.hcc';$sourcePaths[$key]=Join-Path $base ('history/XAUUSD+/'+$year+'.hcc')}
foreach($month in 1..12){$name='2025{0:00}.tkc' -f $month;$sourcePaths['ticks/'+$name]=Join-Path $base ('ticks/XAUUSD+/'+$name)}
$warm=Join-Path $base 'ticks/XAUUSD+/202412.tkc';if(Test-Path -LiteralPath $warm){$sourcePaths['ticks/202412.tkc']=$warm}
foreach($key in $sourcePaths.Keys){$sourceCache[$key]=Hash $sourcePaths[$key]}
$referenceRoot=Join-Path $repo 'reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4'
$reference=Get-Content -LiteralPath (Join-Path $referenceRoot 'status.json') -Raw -Encoding UTF8|ConvertFrom-Json
$referenceOn=@($reference.arms|Where-Object id -eq 'on')[0]
if($reference.status -ne 'RESULTS_COLLECTED' -or $reference.source_server -ne $server){throw 'Completed v200 reference missing'}
if(@($referenceOn.cache_sha256.PSObject.Properties.Name).Count -ne $sourceCache.Count){throw 'Reference cache-set mismatch'}
foreach($key in $sourceCache.Keys){if($sourceCache[$key] -ne $referenceOn.cache_sha256.($key)){throw ('Reference annual data changed '+$key)}}
$seedHashes=@{};foreach($name in @('terminal64.exe','metatester64.exe')){$seedHashes[$name]=Hash (Join-Path $RuntimeSeed $name);if($seedHashes[$name] -ne $referenceOn.artifact_sha256.($name)){throw ('Reference binary changed '+$name)}}
$symbolSource=Join-Path $base 'symbols';$sourceSymbols=SymbolDigest $symbolSource
$sourceDatabases=@(SymbolFiles $symbolSource|Where-Object{[IO.Path]::GetFileName($_.name) -like 'symbols-*.dat'})
if(!$sourceDatabases.Count){throw 'No symbol databases'}
# A completed terminal may rewrite its database. The immutable PRE-v200
# snapshot, recorded twice, is the historical reference, not current runtime.
$referenceAuditPath=Join-Path $referenceRoot 'symbol_snapshot_audit.json'
$referenceAudit=Get-Content -LiteralPath $referenceAuditPath -Raw -Encoding UTF8|ConvertFrom-Json
$frozenDatabases=@($reference.symbol_snapshot_audit.database_files)
$auditDatabases=@($referenceAudit.database_files)
if(!$frozenDatabases.Count -or $frozenDatabases.Count -ne $auditDatabases.Count -or $sourceDatabases.Count -ne $frozenDatabases.Count){throw 'Frozen pre-v200 database count differs'}
if((@($frozenDatabases|Sort-Object name)|ConvertTo-Json -Depth 10 -Compress) -ne (@($auditDatabases|Sort-Object name)|ConvertTo-Json -Depth 10 -Compress)){throw 'Frozen status/original audit full database metadata disagree'}
if(@($frozenDatabases.name|Sort-Object -Unique).Count -ne $frozenDatabases.Count){throw 'Duplicate frozen database names'}
foreach($db in $frozenDatabases){
 if([IO.Path]::GetFileName($db.name) -notlike 'symbols-*.dat'){throw 'Unexpected frozen database identity'}
 $auditMatch=@($auditDatabases|Where-Object name -eq $db.name)
 $sourceMatch=@($sourceDatabases|Where-Object name -eq $db.name)
 if($auditMatch.Count -ne 1 -or $auditMatch[0].sha256 -ne $db.sha256){throw ('Frozen status/audit metadata disagree '+$db.name)}
 if($sourceMatch.Count -ne 1 -or $sourceMatch[0].sha256 -ne $db.sha256){throw ('Source differs from frozen PRE-v200 database '+$db.name)}
}
$currentPostRunDatabases=@{};$currentPostRunDigests=@{};$postRunDifferences=@()
foreach($oldArm in $reference.arms){
 $oldSymbolRoot=Join-Path $oldArm.runtime ('bases/'+$server+'/symbols')
 $currentPostRunDatabases[$oldArm.id]=@(SymbolFiles $oldSymbolRoot|Where-Object{[IO.Path]::GetFileName($_.name) -like 'symbols-*.dat'})
 $currentPostRunDigests[$oldArm.id]=SymbolDigest $oldSymbolRoot
 $allNames=@(@($frozenDatabases.name)+@($currentPostRunDatabases[$oldArm.id].name)|Sort-Object -Unique)
 foreach($name in $allNames){
  $before=@($frozenDatabases|Where-Object name -eq $name);$after=@($currentPostRunDatabases[$oldArm.id]|Where-Object name -eq $name)
  if($before.Count -ne 1 -or $after.Count -ne 1 -or $before[0].sha256 -ne $after[0].sha256){
   $postRunDifferences+=[pscustomobject]@{arm=$oldArm.id;name=$name;status='OPERATIONAL_POSTRUN_MUTATION_UNEXPLAINED';pre_v200=@($before);current_postrun=@($after)}
  }
 }
}
$symbolReferenceAudit=[ordered]@{
 reference_basis='FROZEN_PRE_V200_DATABASE_FILES_STATUS_AND_ORIGINAL_AUDIT_JSON'
 reference_status_file=(Join-Path $referenceRoot 'status.json')
 reference_audit_file=$referenceAuditPath
 reference_audit_sha256=(Hash $referenceAuditPath)
 frozen_status_and_original_audit_database_entries_equal=$true
 source_database_files_match_frozen_pre_v200=$true
 frozen_pre_v200_database_files=$frozenDatabases
 current_source_database_files=$sourceDatabases
 current_source_full_tree_sha256=$sourceSymbols
 current_completed_runtime_database_files=$currentPostRunDatabases
 current_completed_runtime_full_tree_digests=$currentPostRunDigests
 postrun_database_differences=$postRunDifferences
 postrun_mutation_explanation='UNEXPLAINED; not assumed to be selection-only or contract-neutral'
 runtime_contract_equivalence='PENDING_NATIVE_INIT_CONFIG_AND_RR1_ECONOMIC_PARITY'
 full_tree_policy='Freeze current preserved source identically; historical DB source identity is proved against PRE-v200 entries, not post-run runtime files'
}
$baselineBars=@{}
foreach($kind in @('lower_bars','upper_bars')){$p=@(Get-ChildItem -LiteralPath (Join-Path $referenceOn.output 'source') -Filter ('*_'+$kind+'.csv') -File);if($p.Count -ne 1){throw 'Reference bar stream absent'};$baselineBars[$kind]=[ordered]@{file=$p[0].FullName;sha256=(Hash $p[0].FullName)}}
$copyBytes=0L;foreach($p in $sourcePaths.Values){$copyBytes+=(Get-Item -LiteralPath $p).Length};foreach($p in Get-ChildItem -LiteralPath $symbolSource -File -Recurse){$copyBytes+=$p.Length}
$runtimeParentResolved=[IO.Path]::GetFullPath($RuntimeParent)
if($runtimeParentResolved -notmatch '^[A-Za-z]:\\'){throw 'Runtime parent must be explicit local absolute path'}
if((Get-PSDrive -Name $runtimeParentResolved.Substring(0,1)).Free -lt [Math]::Max(2GB,$copyBytes+1GB)){throw 'Insufficient runtime storage'}
if((Get-PSDrive -Name $repo.Substring(0,1)).Free -lt 3GB){throw 'At least3GB output workspace free required for two full logs'}
$batch=[datetime]::UtcNow.ToString('yyyyMMdd_HHmmss')+'_UTC_'+[guid]::NewGuid().ToString('N').Substring(0,8)
$tag='w33cap_'+[datetime]::UtcNow.ToString('yyyyMMdd_HHmmss')+'_'+[guid]::NewGuid().ToString('N').Substring(0,6)
if($tag.Length -gt 30){throw 'Tag exceeds TesterRun requested-prefix limit'}
$out=Join-Path $PSScriptRoot $batch;$runtime=Join-Path $runtimeParentResolved $batch
if((Test-Path -LiteralPath $out) -or (Test-Path -LiteralPath $runtime)){throw 'Unique batch already exists'}
foreach($p in @($out,$runtime,(Join-Path $runtime 'config'),(Join-Path $runtime 'MQL5/Experts'),(Join-Path $runtime 'MQL5/Profiles/Tester'))){New-Item -ItemType Directory -Path $p -Force|Out-Null}
foreach($name in $seedHashes.Keys){Copy-Item -LiteralPath (Join-Path $RuntimeSeed $name) -Destination (Join-Path $runtime $name)}
foreach($name in @('accounts.dat','servers.dat')){Copy-Item -LiteralPath (Join-Path $SourceDataRoot ('config/'+$name)) -Destination (Join-Path $runtime ('config/'+$name))}
New-Item -ItemType Directory -Path (Join-Path $runtime ('bases/'+$server)) -Force|Out-Null
Copy-Item -LiteralPath $symbolSource -Destination (Join-Path $runtime ('bases/'+$server+'/symbols')) -Recurse
if((SymbolDigest (Join-Path $runtime ('bases/'+$server+'/symbols'))) -ne $sourceSymbols){throw 'Copied symbol tree differs'}
foreach($key in $sourcePaths.Keys){$dest=Join-Path $runtime ('bases/'+$server+'/'+$key.Replace('history/','history/XAUUSD+/').Replace('ticks/','ticks/XAUUSD+/'));New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force|Out-Null;Copy-Item -LiteralPath $sourcePaths[$key] -Destination $dest;if((Hash $dest) -ne $sourceCache[$key]){throw ('Copied cache differs '+$key)}}
$binary=Join-Path $runtime 'MQL5/Experts/Wave33Wave1CapVerifier.ex5';Copy-Item -LiteralPath (Join-Path $repo $required[0]) -Destination $binary
$commonFiles=Join-Path $env:APPDATA 'MetaQuotes/Terminal/Common/Files'
$settings.InpRunTag=$tag
$setName=$tag+'.set';$setPath=Join-Path $runtime ('MQL5/Profiles/Tester/'+$setName)
@($settings.GetEnumerator()|ForEach-Object{$_.Key+'='+$_.Value})|Set-Content -LiteralPath $setPath -Encoding ASCII
Copy-Item -LiteralPath $setPath -Destination (Join-Path $out 'inputs.set')
$disabled="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n"
$common="[Common]`r`nLogin=$privateLogin`r`nServer=$server`r`nProxyEnable=0`r`nCertInstall=0`r`nKeepPrivate=0`r`nNewsEnable=0`r`n"
($common+$disabled)|Set-Content -LiteralPath (Join-Path $runtime 'config/common.ini') -Encoding ASCII
$public=$disabled+@"
[Tester]
Expert=Wave33Wave1CapVerifier.ex5
ExpertParameters=$setName
Symbol=XAUUSD+
Period=M1
Model=4
ExecutionMode=0
Optimization=1
OptimizationCriterion=0
ForwardMode=0
FromDate=2025.01.01
ToDate=2026.01.01
Deposit=5000
Currency=USD
Leverage=100
UseLocal=1
UseRemote=0
UseCloud=0
Port=39790
Visual=0
ReplaceReport=0
ShutdownTerminal=1
Report=$tag.xml
"@
$ini=Join-Path $runtime ($tag+'.ini');($common+$public)|Set-Content -LiteralPath $ini -Encoding ASCII
$public|Set-Content -LiteralPath (Join-Path $out 'tester_public.ini') -Encoding ASCII
$artifact=@{'terminal64.exe'=(Hash (Join-Path $runtime 'terminal64.exe'));'metatester64.exe'=(Hash (Join-Path $runtime 'metatester64.exe'));'MQL5/Experts/Wave33Wave1CapVerifier.ex5'=(Hash $binary)}
$artifact['MQL5/Profiles/Tester/'+$setName]=Hash $setPath
foreach($key in $sourcePaths.Keys){if((Hash $sourcePaths[$key]) -ne $sourceCache[$key]){throw ('Source changed during preparation '+$key)}}
if((SymbolDigest $symbolSource) -ne $sourceSymbols){throw 'Source symbols changed during preparation'}
foreach($p in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $repo $p.Name)) -ne $p.Value){throw ('Source changed during preparation '+$p.Name)};$dest=Join-Path $out ('frozen/'+$p.Name);New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force|Out-Null;Copy-Item -LiteralPath (Join-Path $repo $p.Name) -Destination $dest}
Copy-Item -LiteralPath $deploymentPath -Destination (Join-Path $out 'deployment.json');Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'PLAN.md') -Destination (Join-Path $out 'PLAN.md')
# Preserve previous native RR1 reference identities without reclassifying its outcomes.
$priorRoot=Join-Path $repo 'reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24/rr1_0/source'
$priorDeals=@(Get-ChildItem -LiteralPath $priorRoot -Filter '*_raw_deals.csv' -File)
$priorConfig=@(Get-ChildItem -LiteralPath $priorRoot -Filter '*_config.csv' -File)
if($priorDeals.Count -ne 1 -or $priorConfig.Count -ne 1){throw 'Previous native RR1 reference incomplete'}
$passes=@();foreach($enabled in @($false,$true)){$id=if($enabled){'cap_on'}else{'cap_off'};$passes+=[pscustomobject]@{id=$id;cap_enabled=$enabled;output=(Join-Path $out $id);tag='';native_status='NOT_STARTED'}}
$state=[ordered]@{status='PREPARED';batch=$batch;output=$out;tag_prefix=$tag;passes=$passes;
 job=[ordered]@{runtime=$runtime;ini=$ini;ini_sha256=(Hash $ini);port=39790;artifact_sha256=$artifact;cache_sha256=$sourceCache;symbols_sha256=$sourceSymbols;inputs=$settings};
 single_changed_parameter='InpCapTPAtWave1';expected_passes=2;optimization=1;optimization_criterion=0;forward_mode=0;cap_grid=@($false,$true);reward_r='1.0';
 date_from='2025.01.01';date_to='2026.01.01';symbol='XAUUSD+';upper_tf='M5';lower_tf='M1';requested_tick_model=4;source_server=$server;source_data_root=$SourceDataRoot;reference_batch=$reference.batch;
 baseline_bars_sha256=$baselineBars;source_symbol_databases=$sourceDatabases;preflight_reference_audit=$symbolReferenceAudit;
 previous_native_rr1=[ordered]@{raw_deals_file=$priorDeals[0].FullName;raw_deals_sha256=(Hash $priorDeals[0].FullName);config_file=$priorConfig[0].FullName;config_sha256=(Hash $priorConfig[0].FullName);expected_entries=347};
 deployment_sha256=(Hash $deploymentPath);native_performance='NOT_RUN';stop_after_launch=$true;auto_analysis=$false;
 decision='BOUNDED_NATIVE_TWO_PASS_CAP_ONLY_PREVIOUSLY_VIEWED2025_NOT_OOS_OR_PROMOTION';
 comparison_scope='Native whole-EA orders, fees, swap and downstream entries; no frozen347 cohort simulation'}
# Verify the archived bytes before any prepared state can be published.
foreach($item in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $out ('frozen/'+$item.Name))) -ne $item.Value){throw ('Frozen copy differs '+$item.Name)}}
if($retryRecord){
 foreach($kind in @('status','termination')){
  $original=$retryRecord[($kind+'_file')];$expected=$retryRecord[($kind+'_sha256')]
  if((Hash $original) -ne $expected){throw ('Prior interruption evidence changed '+$kind)}
  $copy=Join-Path $out ('retry_previous_'+$kind+'.json')
  Copy-Item -LiteralPath $original -Destination $copy
  if((Hash $copy) -ne $expected){throw ('Prior interruption archive differs '+$kind)}
 }
 SaveJson $retryRecord (Join-Path $out 'retry_provenance.json')
 $state['retry_of_batch']=$retryRecord.batch;$state['retry_provenance']='retry_provenance.json'
}
SaveJson $symbolReferenceAudit (Join-Path $out 'preflight_reference_audit.json')
SaveJson $state (Join-Path $out 'status.json');SaveJson $state $latest
Write-Output ('PREPARED '+$batch+'; MT5 Optimization=1; capOFF/capON only; no terminal started')
