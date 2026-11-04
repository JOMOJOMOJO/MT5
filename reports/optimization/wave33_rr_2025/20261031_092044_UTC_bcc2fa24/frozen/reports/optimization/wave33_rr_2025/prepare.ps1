[CmdletBinding()]
param(
 [string]$SourceDataRoot='D:\CodexMT5Wave33H1Wait\20261029_050414_UTC_c2978fbf\off',
 [string]$RuntimeSeed='D:\CodexMT5Wave33H1Wait\20261029_050414_UTC_c2978fbf\off',
 [string]$RuntimeParent='D:\CodexMT5Wave33RR'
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
if(Test-Path -LiteralPath $latest){$previous=Get-Content -LiteralPath $latest -Raw -Encoding UTF8|ConvertFrom-Json;if($previous.status -ne 'RESULTS_COLLECTED'){throw 'Previous batch is not collected; never replace an active pointer'}}
$deploymentPath=Join-Path $repo 'reports/qa/w33_rr_20261031/deployment.json'
$deploy=Get-Content -LiteralPath $deploymentPath -Raw -Encoding UTF8|ConvertFrom-Json
if($deploy.qa_status -ne 'BUILD_STATIC_PASS_NATIVE_PENDING'){throw 'Build/static gate missing'}
foreach($p in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $repo $p.Name)) -ne $p.Value){throw ('Verified artifact changed '+$p.Name)}}
$required=@('mql/Experts/Wave33RewardRatioVerifier.ex5','presets/wave33/Wave33RewardRatio_v201_B_OPT_RR.set','reports/qa/w33_rr_20261031/cohort.csv')
foreach($p in $required){if($p -notin @($deploy.files_sha256.PSObject.Properties.Name)){throw ('Deployment must freeze '+$p)}}
$preset=Join-Path $repo $required[1];$settings=[ordered]@{}
foreach($line in Get-Content -LiteralPath $preset -Encoding ASCII){if($line -match '^(Inp\w+)=(.*)$'){if($settings.Contains($matches[1])){throw 'Duplicate input'};$settings[$matches[1]]=$matches[2]}}
if($settings.Count -ne 80){throw 'Exactly 80 inputs required'}
if($settings.InpRewardR -ne '1.0||1.0||0.2||1.2||Y'){throw 'Frozen two-pass RR range required'}
$optimized=@($settings.Keys|Where-Object{$settings[$_] -match '\|\|Y$'})
if(($optimized -join ',') -ne 'InpRewardR'){throw 'Only RR may be optimized'}
foreach($key in $settings.Keys){if($key -ne 'InpRewardR' -and $settings[$key] -match '\|\|'){throw ('Unexpected optimization range '+$key)}}
$baselineInputs=[ordered]@{}
foreach($line in Get-Content -LiteralPath (Join-Path $repo 'presets/wave33/Wave33OppositeConflict_v200_B_ON.set') -Encoding ASCII){if($line -match '^(Inp\w+)=(.*)$'){$baselineInputs[$matches[1]]=$matches[2]}}
foreach($key in $baselineInputs.Keys){if($key -notin @('InpRewardR','InpRunTag') -and $settings[$key] -ne $baselineInputs[$key]){throw ('Non-RR strategy/render input changed '+$key)}}
if($settings.InpFixedEntryRRAudit -ne 'true'){throw 'Fixed347 quote-path audit must be enabled'}
$cohortSource=Join-Path $repo 'reports/qa/w33_rr_20261031/cohort.csv'
$cohort=@(Import-Csv -LiteralPath $cohortSource -Delimiter ';' -Encoding UTF8)
$expectedHeader='cohort_id;entry_msc;entry_price;sl_price;volume;initial_risk_money;direction;commission;swap;fee;native_exit_msc;native_exit_price;native_exit_reason;native_net_cash;native_net_r'
if((Get-Content -LiteralPath $cohortSource -Encoding UTF8 -TotalCount 1) -ne $expectedHeader -or $cohort.Count -ne 347 -or @($cohort.cohort_id|Sort-Object -Unique).Count -ne 347){throw 'Frozen347 cohort schema/count/IDs invalid'}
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
$tag='w33rr_'+[datetime]::UtcNow.ToString('yyyyMMdd_HHmmss')+'_'+[guid]::NewGuid().ToString('N').Substring(0,6)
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
$binary=Join-Path $runtime 'MQL5/Experts/Wave33RewardRatioVerifier.ex5';Copy-Item -LiteralPath (Join-Path $repo $required[0]) -Destination $binary
$commonFiles=Join-Path $env:APPDATA 'MetaQuotes/Terminal/Common/Files';$cohortName=$tag+'_cohort.csv';$cohortPath=Join-Path $commonFiles $cohortName
if(Test-Path -LiteralPath $cohortPath){throw 'Never overwrite an existing common cohort'}
Copy-Item -LiteralPath $cohortSource -Destination $cohortPath
if((Hash $cohortPath) -ne (Hash $cohortSource)){throw 'Common cohort copy differs'}
$settings.InpRunTag=$tag;$settings.InpFixedEntryRRFile=$cohortName
$setName=$tag+'.set';$setPath=Join-Path $runtime ('MQL5/Profiles/Tester/'+$setName)
@($settings.GetEnumerator()|ForEach-Object{$_.Key+'='+$_.Value})|Set-Content -LiteralPath $setPath -Encoding ASCII
Copy-Item -LiteralPath $setPath -Destination (Join-Path $out 'inputs.set')
$disabled="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n"
$common="[Common]`r`nLogin=$privateLogin`r`nServer=$server`r`nProxyEnable=0`r`nCertInstall=0`r`nKeepPrivate=0`r`nNewsEnable=0`r`n"
($common+$disabled)|Set-Content -LiteralPath (Join-Path $runtime 'config/common.ini') -Encoding ASCII
$public=$disabled+@"
[Tester]
Expert=Wave33RewardRatioVerifier.ex5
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
Port=39760
Visual=0
ReplaceReport=0
ShutdownTerminal=1
Report=$tag.xml
"@
$ini=Join-Path $runtime ($tag+'.ini');($common+$public)|Set-Content -LiteralPath $ini -Encoding ASCII
$public|Set-Content -LiteralPath (Join-Path $out 'tester_public.ini') -Encoding ASCII
$artifact=@{'terminal64.exe'=(Hash (Join-Path $runtime 'terminal64.exe'));'metatester64.exe'=(Hash (Join-Path $runtime 'metatester64.exe'));'MQL5/Experts/Wave33RewardRatioVerifier.ex5'=(Hash $binary)}
$artifact['MQL5/Profiles/Tester/'+$setName]=Hash $setPath
foreach($key in $sourcePaths.Keys){if((Hash $sourcePaths[$key]) -ne $sourceCache[$key]){throw ('Source changed during preparation '+$key)}}
if((SymbolDigest $symbolSource) -ne $sourceSymbols){throw 'Source symbols changed during preparation'}
foreach($p in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $repo $p.Name)) -ne $p.Value){throw ('Source changed during preparation '+$p.Name)};$dest=Join-Path $out ('frozen/'+$p.Name);New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force|Out-Null;Copy-Item -LiteralPath (Join-Path $repo $p.Name) -Destination $dest}
Copy-Item -LiteralPath $deploymentPath -Destination (Join-Path $out 'deployment.json');Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'PLAN.md') -Destination (Join-Path $out 'PLAN.md')
$passes=@();foreach($rr in @('1.0','1.2')){$id='rr'+$rr.Replace('.','_');$passes+=[pscustomobject]@{id=$id;reward_r=$rr;output=(Join-Path $out $id);tag='';native_status='NOT_STARTED'}}
$state=[ordered]@{status='PREPARED';batch=$batch;output=$out;tag_prefix=$tag;passes=$passes;job=[ordered]@{runtime=$runtime;ini=$ini;ini_sha256=(Hash $ini);port=39760;artifact_sha256=$artifact;cache_sha256=$sourceCache;symbols_sha256=$sourceSymbols;inputs=$settings};single_changed_parameter='InpRewardR';expected_passes=2;optimization=1;optimization_criterion=0;forward_mode=0;reward_grid=@('1.0','1.2');date_from='2025.01.01';date_to='2026.01.01';symbol='XAUUSD+';upper_tf='M5';lower_tf='M1';requested_tick_model=4;source_server=$server;source_data_root=$SourceDataRoot;reference_batch=$reference.batch;baseline_bars_sha256=$baselineBars;source_symbol_databases=$sourceDatabases;preflight_reference_audit=$symbolReferenceAudit;cohort=[ordered]@{source='reports/qa/w33_rr_20261031/cohort.csv';file_common_name=$cohortName;file_common_path=$cohortPath;sha256=(Hash $cohortSource);rows=347};deployment_sha256=(Hash $deploymentPath);native_performance='NOT_RUN';stop_after_launch=$true;auto_analysis=$false;decision='BOUNDED_TWO_PASS_FIXED_GRID_PREVIOUSLY_VIEWED2025_NOT_OOS_OR_PROMOTION';observer_scope='fixed-entry executable quote-path, not broker-fill or changed-swap proof'}
SaveJson $symbolReferenceAudit (Join-Path $out 'preflight_reference_audit.json')
SaveJson $state (Join-Path $out 'status.json');SaveJson $state $latest
Write-Output ('PREPARED '+$batch+'; MT5 Optimization=1; RR1.0/1.2 only; no terminal started')
