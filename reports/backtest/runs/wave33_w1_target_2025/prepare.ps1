[CmdletBinding()]
param(
 [string]$SourceDataRoot='D:\CodexMT5Wave33H1Wait\20261029_050414_UTC_c2978fbf\off',
 [string]$RuntimeSeed='D:\CodexMT5Wave33H1Wait\20261029_050414_UTC_c2978fbf\off',
 [string]$RuntimeParent='D:\CodexMT5Wave33W1Target'
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$repo=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../../..'))
function Hash([string]$path){return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
function SaveJson($value,[string]$path){ConvertTo-Json -InputObject $value -Depth 30|Set-Content -LiteralPath $path -Encoding UTF8}
function SymbolFiles([string]$path){return @(Get-ChildItem -LiteralPath $path -Recurse -File|Sort-Object FullName|ForEach-Object{[pscustomobject]@{name=$_.FullName.Substring($path.Length);sha256=(Hash $_.FullName)}})}
function SymbolDigest([string]$path){
 $payload=@(Get-ChildItem -LiteralPath $path -Recurse -File|Sort-Object FullName|ForEach-Object{[pscustomobject]@{name=$_.FullName.Substring($path.Length);content=(Hash $_.FullName)}})|ConvertTo-Json -Compress
 $digest=[Security.Cryptography.SHA256]::Create()
 try{return ([BitConverter]::ToString($digest.ComputeHash([Text.Encoding]::UTF8.GetBytes($payload)))).Replace('-','').ToLowerInvariant()}finally{$digest.Dispose()}
}
$latest=Join-Path $PSScriptRoot 'latest.json'
if(Test-Path -LiteralPath $latest){$previous=Get-Content -LiteralPath $latest -Raw -Encoding UTF8|ConvertFrom-Json;if($previous.status -ne 'RESULTS_COLLECTED'){throw 'Previous batch is not collected; never replace active pointer'}}
$deploymentPath=Join-Path $repo 'reports/qa/w33_w1_target_20261102/deployment.json'
$deploy=Get-Content -LiteralPath $deploymentPath -Raw -Encoding UTF8|ConvertFrom-Json
if($deploy.qa_status -ne 'BUILD_STATIC_PASS_NATIVE_PENDING'){throw 'Build/static gate missing'}
foreach($p in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $repo $p.Name)) -ne $p.Value){throw ('Verified artifact changed '+$p.Name)}}
$required=@('mql/Experts/Wave33Wave1TargetDiagnostic.ex5','presets/wave33/Wave33Wave1Target_v202_DIAG.set','reports/qa/w33_w1_target_20261102/cohort.csv')
foreach($p in $required){if($p -notin @($deploy.files_sha256.PSObject.Properties.Name)){throw ('Deployment must freeze '+$p)}}
$settings=[ordered]@{}
foreach($line in Get-Content -LiteralPath (Join-Path $repo $required[1]) -Encoding ASCII){if($line -match '^(Inp\w+)=(.*)$'){if($settings.Contains($matches[1])){throw 'Duplicate input'};$settings[$matches[1]]=$matches[2]}}
if((($settings.Keys|Sort-Object) -join ',') -ne 'InpCohortFile,InpMaxHoldHours,InpRunTag'){throw 'Exactly diagnostic RunTag/CohortFile/MaxHoldHours inputs required'}
if($settings.InpMaxHoldHours -ne '24.0'){throw 'Fixed elapsed24h required'}
foreach($key in $settings.Keys){if($settings[$key] -match '\|\|'){throw 'No optimization ranges in a fixed single diagnostic'}}
$cohortSource=Join-Path $repo $required[2]
$cohort=@(Import-Csv -LiteralPath $cohortSource -Delimiter ';' -Encoding UTF8)
$header='cohort_id;entry_msc;entry_price;sl_price;volume;initial_risk_money;direction;commission;swap;fee;native_exit_msc;native_exit_price;native_exit_reason;native_net_cash;native_net_r;wave1_peak_price;wave1_peak_known_msc;signal_known_msc;spread_points;extra_buffer_points;source_point;source_tick_size;source_digits'
if((Get-Content -LiteralPath $cohortSource -Encoding UTF8 -TotalCount 1) -ne $header -or $cohort.Count -ne 347 -or @($cohort.cohort_id|Sort-Object -Unique).Count -ne 347){throw 'Frozen347 cohort23-field schema/count/IDs invalid'}
$lastEntry=0L
foreach($row in $cohort){
 $entry=[long]$row.entry_msc;$known=[long]$row.wave1_peak_known_msc;$signal=[long]$row.signal_known_msc
 if($entry -lt $lastEntry -or $known -le 0 -or $known -gt $signal -or $signal -gt $entry){throw 'Cohort temporal provenance invalid'};$lastEntry=$entry
}
$identity=[IO.File]::ReadAllText((Join-Path $SourceDataRoot 'config/common.ini'))
$server=[regex]::Match($identity,'(?m)^Server=(.+)\r?$').Groups[1].Value.Trim()
$privateLogin=[regex]::Match($identity,'(?m)^Login=(\d+)\s*$').Groups[1].Value
if($server -ne 'Bybit-Live' -or !$privateLogin){throw 'Preserved Bybit identity missing'}
$base=Join-Path $SourceDataRoot ('bases/'+$server);$sourceCache=@{};$sourcePaths=@{}
foreach($year in @(2024,2025)){$key='history/'+$year+'.hcc';$sourcePaths[$key]=Join-Path $base ('history/XAUUSD+/'+$year+'.hcc')}
foreach($month in 1..12){$name='2025{0:00}.tkc' -f $month;$sourcePaths['ticks/'+$name]=Join-Path $base ('ticks/XAUUSD+/'+$name)}
$warm=Join-Path $base 'ticks/XAUUSD+/202412.tkc';if(Test-Path -LiteralPath $warm){$sourcePaths['ticks/202412.tkc']=$warm}
foreach($key in $sourcePaths.Keys){$sourceCache[$key]=Hash $sourcePaths[$key]}
$rrRoot=Join-Path $repo 'reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24'
$rr=Get-Content -LiteralPath (Join-Path $rrRoot 'status.json') -Raw -Encoding UTF8|ConvertFrom-Json
if($rr.status -ne 'RESULTS_COLLECTED' -or $rr.source_server -ne $server){throw 'Completed RR reference absent'}
if(@($rr.job.cache_sha256.PSObject.Properties.Name).Count -ne $sourceCache.Count){throw 'Reference cache-set mismatch'}
foreach($key in $sourceCache.Keys){if($sourceCache[$key] -ne $rr.job.cache_sha256.($key)){throw ('Reference annual data changed '+$key)}}
$seedHashes=@{}
foreach($name in @('terminal64.exe','metatester64.exe')){$seedHashes[$name]=Hash (Join-Path $RuntimeSeed $name);if($seedHashes[$name] -ne $rr.job.artifact_sha256.($name)){throw ('Reference binary changed '+$name)}}
$rrCompletion=@(Get-Content -LiteralPath (Join-Path $rrRoot 'native_completion.json') -Raw -Encoding UTF8|ConvertFrom-Json)
$tickCounts=@($rrCompletion|ForEach-Object{[long]$_.observer_summary.observed_ticks}|Sort-Object -Unique)
$lastTicks=@($rrCompletion|ForEach-Object{[long]$_.observer_summary.last_valid_tick_msc}|Sort-Object -Unique)
if($rrCompletion.Count -ne 2 -or $tickCounts.Count -ne 1 -or $tickCounts[0] -ne 71083382 -or $lastTicks.Count -ne 1){throw 'Paired RR native quote reference inconsistent'}
$symbolSource=Join-Path $base 'symbols';$sourceSymbols=SymbolDigest $symbolSource
$sourceDatabases=@(SymbolFiles $symbolSource|Where-Object{[IO.Path]::GetFileName($_.name) -like 'symbols-*.dat'})
$v200Root=Join-Path $repo 'reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4'
$v200=Get-Content -LiteralPath (Join-Path $v200Root 'status.json') -Raw -Encoding UTF8|ConvertFrom-Json
$auditPath=Join-Path $v200Root 'symbol_snapshot_audit.json';$audit=Get-Content -LiteralPath $auditPath -Raw -Encoding UTF8|ConvertFrom-Json
$frozen=@($v200.symbol_snapshot_audit.database_files);$original=@($audit.database_files)
if(!$frozen.Count -or $sourceDatabases.Count -ne $frozen.Count -or $original.Count -ne $frozen.Count){throw 'Frozen PRE-v200 database count mismatch'}
if((@($frozen|Sort-Object name)|ConvertTo-Json -Depth 10 -Compress) -ne (@($original|Sort-Object name)|ConvertTo-Json -Depth 10 -Compress)){throw 'Frozen status/original audit metadata disagree'}
if(@($frozen.name|Sort-Object -Unique).Count -ne $frozen.Count){throw 'Duplicate frozen DB names'}
foreach($db in $frozen){$match=@($sourceDatabases|Where-Object name -eq $db.name);if([IO.Path]::GetFileName($db.name) -notlike 'symbols-*.dat' -or $match.Count -ne 1 -or $match[0].sha256 -ne $db.sha256){throw ('Source differs from frozen PRE-v200 DB '+$db.name)}}
$symbolAudit=[ordered]@{basis='FROZEN_PRE_V200_DATABASE_FILES_STATUS_AND_ORIGINAL_AUDIT_JSON';reference_audit_file=$auditPath;reference_audit_sha256=(Hash $auditPath);source_database_files=$sourceDatabases;frozen_database_files=$frozen;current_source_full_tree_sha256=$sourceSymbols;postrun_policy='Completed runtime databases may mutate; not used as historical identity or assumed contract-neutral';native_contract_equivalence='PENDING_DIAGNOSTIC_INIT_CONFIG'}
$copyBytes=0L;foreach($p in $sourcePaths.Values){$copyBytes+=(Get-Item -LiteralPath $p).Length};foreach($p in Get-ChildItem -LiteralPath $symbolSource -File -Recurse){$copyBytes+=$p.Length}
$runtimeParentResolved=[IO.Path]::GetFullPath($RuntimeParent)
if($runtimeParentResolved -notmatch '^[A-Za-z]:\\'){throw 'RuntimeParent must be explicit local absolute path'}
if((Get-PSDrive -Name $runtimeParentResolved.Substring(0,1)).Free -lt [Math]::Max(2GB,$copyBytes+1GB)){throw 'Insufficient runtime storage'}
if((Get-PSDrive -Name $repo.Substring(0,1)).Free -lt 500MB){throw 'Insufficient diagnostic evidence storage'}
$batch=[datetime]::UtcNow.ToString('yyyyMMdd_HHmmss')+'_UTC_'+[guid]::NewGuid().ToString('N').Substring(0,8)
$tag='w33w1_'+[datetime]::UtcNow.ToString('yyyyMMdd_HHmmss')+'_'+[guid]::NewGuid().ToString('N').Substring(0,6)
$out=Join-Path $PSScriptRoot $batch;$runtime=Join-Path $runtimeParentResolved $batch
if((Test-Path -LiteralPath $out) -or (Test-Path -LiteralPath $runtime)){throw 'Unique batch already exists'}
foreach($p in @($out,$runtime,(Join-Path $runtime 'config'),(Join-Path $runtime 'MQL5/Experts'),(Join-Path $runtime 'MQL5/Profiles/Tester'))){New-Item -ItemType Directory -Path $p -Force|Out-Null}
foreach($name in $seedHashes.Keys){Copy-Item -LiteralPath (Join-Path $RuntimeSeed $name) -Destination (Join-Path $runtime $name)}
foreach($name in @('accounts.dat','servers.dat')){Copy-Item -LiteralPath (Join-Path $SourceDataRoot ('config/'+$name)) -Destination (Join-Path $runtime ('config/'+$name))}
New-Item -ItemType Directory -Path (Join-Path $runtime ('bases/'+$server)) -Force|Out-Null
Copy-Item -LiteralPath $symbolSource -Destination (Join-Path $runtime ('bases/'+$server+'/symbols')) -Recurse
if((SymbolDigest (Join-Path $runtime ('bases/'+$server+'/symbols'))) -ne $sourceSymbols){throw 'Copied symbols changed'}
foreach($key in $sourcePaths.Keys){$dest=Join-Path $runtime ('bases/'+$server+'/'+$key.Replace('history/','history/XAUUSD+/').Replace('ticks/','ticks/XAUUSD+/'));New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force|Out-Null;Copy-Item -LiteralPath $sourcePaths[$key] -Destination $dest;if((Hash $dest) -ne $sourceCache[$key]){throw ('Copied cache differs '+$key)}}
$binary=Join-Path $runtime 'MQL5/Experts/Wave33Wave1TargetDiagnostic.ex5';Copy-Item -LiteralPath (Join-Path $repo $required[0]) -Destination $binary
$commonFiles=Join-Path $env:APPDATA 'MetaQuotes/Terminal/Common/Files';$cohortName=$tag+'_cohort.csv';$cohortPath=Join-Path $commonFiles $cohortName
if(Test-Path -LiteralPath $cohortPath){throw 'Never overwrite existing common cohort'}
Copy-Item -LiteralPath $cohortSource -Destination $cohortPath
if((Hash $cohortPath) -ne (Hash $cohortSource)){throw 'Common cohort differs'}
$settings.InpRunTag=$tag;$settings.InpCohortFile=$cohortName
$setName=$tag+'.set';$setPath=Join-Path $runtime ('MQL5/Profiles/Tester/'+$setName)
@($settings.GetEnumerator()|ForEach-Object{$_.Key+'='+$_.Value})|Set-Content -LiteralPath $setPath -Encoding ASCII
Copy-Item -LiteralPath $setPath -Destination (Join-Path $out 'inputs.set')
$disabled="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n"
$common="[Common]`r`nLogin=$privateLogin`r`nServer=$server`r`nProxyEnable=0`r`nCertInstall=0`r`nKeepPrivate=0`r`nNewsEnable=0`r`n"
($common+$disabled)|Set-Content -LiteralPath (Join-Path $runtime 'config/common.ini') -Encoding ASCII
$public=$disabled+@"
[Tester]
Expert=Wave33Wave1TargetDiagnostic.ex5
ExpertParameters=$setName
Symbol=XAUUSD+
Period=M1
Model=4
ExecutionMode=0
Optimization=0
ForwardMode=0
FromDate=2025.01.01
ToDate=2026.01.01
Deposit=5000
Currency=USD
Leverage=100
UseLocal=1
UseRemote=0
UseCloud=0
Port=39780
Visual=0
ReplaceReport=0
ShutdownTerminal=1
Report=$tag.htm
"@
$ini=Join-Path $runtime ($tag+'.ini');($common+$public)|Set-Content -LiteralPath $ini -Encoding ASCII
$public|Set-Content -LiteralPath (Join-Path $out 'tester_public.ini') -Encoding ASCII
$artifact=@{'terminal64.exe'=(Hash (Join-Path $runtime 'terminal64.exe'));'metatester64.exe'=(Hash (Join-Path $runtime 'metatester64.exe'));'MQL5/Experts/Wave33Wave1TargetDiagnostic.ex5'=(Hash $binary)}
$artifact['MQL5/Profiles/Tester/'+$setName]=Hash $setPath
foreach($key in $sourcePaths.Keys){if((Hash $sourcePaths[$key]) -ne $sourceCache[$key]){throw ('Source changed during preparation '+$key)}}
if((SymbolDigest $symbolSource) -ne $sourceSymbols){throw 'Source symbols changed during preparation'}
foreach($p in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $repo $p.Name)) -ne $p.Value){throw ('Source artifact changed '+$p.Name)};$dest=Join-Path $out ('frozen/'+$p.Name);New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force|Out-Null;Copy-Item -LiteralPath (Join-Path $repo $p.Name) -Destination $dest}
Copy-Item -LiteralPath $deploymentPath -Destination (Join-Path $out 'deployment.json');Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'PLAN.md') -Destination (Join-Path $out 'PLAN.md')
$state=[ordered]@{status='PREPARED';batch=$batch;output=$out;tag=$tag;job=[ordered]@{runtime=$runtime;ini=$ini;ini_sha256=(Hash $ini);port=39780;artifact_sha256=$artifact;cache_sha256=$sourceCache;symbols_sha256=$sourceSymbols;inputs=$settings};optimization=0;expected_modes=@('rr1','w1');orders_sent=0;date_from='2025.01.01';date_to='2026.01.01';symbol='XAUUSD+';chart_tf='M1';requested_tick_model=4;source_server=$server;source_data_root=$SourceDataRoot;reference_rr_batch=$rr.batch;expected_observed_ticks=$tickCounts[0];expected_last_valid_tick_msc=$lastTicks[0];preflight_reference_audit=$symbolAudit;cohort=[ordered]@{source=$required[2];file_common_name=$cohortName;file_common_path=$cohortPath;sha256=(Hash $cohortSource);rows=347};deployment_sha256=(Hash $deploymentPath);native_performance='DIAGNOSTIC_NOT_RUN';stop_after_launch=$true;auto_analysis=$false;decision='FIXED347_QUOTE_PATH_DIAGNOSTIC_NOT_NATIVE_ORDER_PNL_NOT_OOS_OR_PROMOTION';observer_scope='observed Bid/Ask quote paths with historical cost proxy; broker/session/swap equivalence unproved'}
SaveJson $symbolAudit (Join-Path $out 'preflight_reference_audit.json')
SaveJson $state (Join-Path $out 'status.json');SaveJson $state $latest
Write-Output ('PREPARED '+$batch+'; single no-order diagnostic, RR1 and W1 modes, frozen347; no terminal started')
