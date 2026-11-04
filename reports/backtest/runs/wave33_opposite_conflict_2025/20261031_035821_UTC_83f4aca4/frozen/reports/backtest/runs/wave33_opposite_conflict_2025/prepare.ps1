[CmdletBinding()]
param(
 [string]$SourceDataRoot=(Join-Path $env:APPDATA 'MetaQuotes/Terminal/2FA8A7E69CED7DC259B1AD86A247F675'),
 [string]$RuntimeSeed='D:\CodexMT5Wave33H1Wait\20261029_050414_UTC_c2978fbf\off',
 [string]$RuntimeParent='D:\CodexMT5Wave33OppositeConflict'
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$repo=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../../..'))
if(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'latest.json')){
 $previous=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'latest.json') -Raw -Encoding UTF8|ConvertFrom-Json
 if($previous.status -ne 'RESULTS_COLLECTED'){throw 'Existing batch has not been collected; do not overwrite the active comparison pointer'}
}
function Hash([string]$path){return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
function SaveJson($value,[string]$path){ConvertTo-Json -InputObject $value -Depth 20|Set-Content -LiteralPath $path -Encoding UTF8}
function SymbolDigest([string]$path){
 $items=@(Get-ChildItem -LiteralPath $path -Recurse -File|Sort-Object FullName|ForEach-Object{[pscustomobject]@{name=($_.FullName.Substring($path.Length));content=(Hash $_.FullName)}})
 $payload=$items|ConvertTo-Json -Compress
 $digest=[Security.Cryptography.SHA256]::Create()
 try{return ([BitConverter]::ToString($digest.ComputeHash([Text.Encoding]::UTF8.GetBytes($payload)))).Replace('-','').ToLowerInvariant()}finally{$digest.Dispose()}
}
function SymbolFiles([string]$path){
 return @(Get-ChildItem -LiteralPath $path -Recurse -File|Sort-Object FullName|ForEach-Object{
  [pscustomobject]@{name=$_.FullName.Substring($path.Length);sha256=(Hash $_.FullName);bytes=$_.Length;modified_at_utc=$_.LastWriteTimeUtc.ToString('o')}
 })
}
$deploymentPath=Join-Path $repo 'reports/qa/w33_opposite_conflict_20261031/deployment.json'
$deploy=Get-Content -LiteralPath $deploymentPath -Raw -Encoding UTF8|ConvertFrom-Json
if($deploy.qa_status -ne 'BUILD_STATIC_PASS_NATIVE_PENDING'){throw 'Build/static gate missing'}
foreach($p in $deploy.files_sha256.PSObject.Properties){if((Hash (Join-Path $repo $p.Name)) -ne $p.Value){throw ('Verified artifact changed '+$p.Name)}}
$requiredArtifacts=@('mql/Experts/Wave33OppositeConflictVerifier.ex5','presets/wave33/Wave33OppositeConflict_v200_B_OFF.set','presets/wave33/Wave33OppositeConflict_v200_B_ON.set')
foreach($required in $requiredArtifacts){if($required -notin @($deploy.files_sha256.PSObject.Properties.Name)){throw ('Deployment does not freeze '+$required)}}
$identity=[IO.File]::ReadAllText((Join-Path $SourceDataRoot 'config/common.ini'))
$server=[regex]::Match($identity,'(?m)^Server=(.+)\r?$').Groups[1].Value.Trim()
$privateLogin=[regex]::Match($identity,'(?m)^Login=(\d+)\s*$').Groups[1].Value
if(!$server -or !$privateLogin){throw 'Preserved tester identity missing'}
if($server -ne 'Bybit-Live'){throw 'Expected Bybit-Live source; never mix server datasets'}
$sourceBase=Join-Path $SourceDataRoot ('bases/'+$server)
$history=@{};$ticks=@{}
foreach($year in @(2024,2025)){
 $name=[string]$year+'.hcc';$p=Join-Path $sourceBase ('history/XAUUSD+/'+$name)
 if(!(Test-Path -LiteralPath $p)){throw ('Missing history '+$name)};$history[$name]=$p
}
foreach($month in 1..12){
 $name=('2025{0:00}.tkc' -f $month);$p=Join-Path $sourceBase ('ticks/XAUUSD+/'+$name)
 if(!(Test-Path -LiteralPath $p)){throw ('Required annual tick cache absent '+$name)};$ticks[$name]=$p
}
$warmTicks=Join-Path $sourceBase 'ticks/XAUUSD+/202412.tkc'
if(Test-Path -LiteralPath $warmTicks){$ticks['202412.tkc']=$warmTicks}
$seedFiles=@('terminal64.exe','metatester64.exe')
foreach($name in $seedFiles){if(!(Test-Path -LiteralPath (Join-Path $RuntimeSeed $name))){throw ('Missing runtime seed '+$name)}}
$seedHashes=@{}
foreach($name in $seedFiles){$seedHashes[$name]=Hash (Join-Path $RuntimeSeed $name)}
foreach($name in @('accounts.dat','servers.dat')){if(!(Test-Path -LiteralPath (Join-Path $SourceDataRoot ('config/'+$name)))){throw ('Required private identity cache missing '+$name)}}
$symbolSource=Join-Path $sourceBase 'symbols'
if(!(Test-Path -LiteralPath $symbolSource)){throw 'Source symbol specifications absent'}
$sourceCache=@{}
foreach($entry in $history.GetEnumerator()){$sourceCache['history/'+$entry.Key]=Hash $entry.Value}
foreach($entry in $ticks.GetEnumerator()){$sourceCache['ticks/'+$entry.Key]=Hash $entry.Value}
$sourceSymbols=SymbolDigest $symbolSource
# Freeze this policy comparison to the already completed annual dataset. If
# the user's open terminal changed caches, use the preserved old runtime as
# SourceDataRoot; never silently change the year while testing a new rule.
$baselinePath=Join-Path $repo 'reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf/status.json'
$baseline=Get-Content -LiteralPath $baselinePath -Raw -Encoding UTF8|ConvertFrom-Json
$baselineOff=@($baseline.arms|Where-Object id -eq 'off')
if($baselineOff.Count -ne 1 -or $baseline.source_server -ne $server){throw 'Frozen annual baseline identity absent'}
$baselineKeys=@($baselineOff[0].cache_sha256.PSObject.Properties.Name)
if($baselineKeys.Count -ne $sourceCache.Count){throw 'Annual cache set differs from frozen previous baseline'}
foreach($key in $baselineKeys){if($sourceCache[$key] -ne $baselineOff[0].cache_sha256.($key)){throw ('Annual source differs from frozen previous baseline '+$key)}}
$baselineOn=@($baseline.arms|Where-Object id -eq 'on')
if($baselineOn.Count -ne 1){throw 'Frozen annual ON baseline identity absent'}
$sourceSymbolFiles=SymbolFiles $symbolSource
$completedSymbolFiles=@{};$completedSymbolDigests=@{}
foreach($oldArm in @($baselineOff[0],$baselineOn[0])){
 $oldSymbolRoot=Join-Path $oldArm.runtime ('bases/'+$server+'/symbols')
 $completedSymbolFiles[$oldArm.id]=@(SymbolFiles $oldSymbolRoot)
 $completedSymbolDigests[$oldArm.id]=SymbolDigest $oldSymbolRoot
}
$sourceDatabases=@($sourceSymbolFiles|Where-Object{[IO.Path]::GetFileName($_.name) -like 'symbols-*.dat'})
if(!$sourceDatabases.Count){throw 'No symbol database files found in the preserved source'}
foreach($oldArmId in @('off','on')){
 $oldDatabases=@($completedSymbolFiles[$oldArmId]|Where-Object{[IO.Path]::GetFileName($_.name) -like 'symbols-*.dat'})
 if($oldDatabases.Count -ne $sourceDatabases.Count){throw ('Symbol database file count differs '+$oldArmId)}
 foreach($db in $sourceDatabases){
  $matching=@($oldDatabases|Where-Object name -eq $db.name)
  if($matching.Count -ne 1 -or $matching[0].sha256 -ne $db.sha256){throw ('Symbol database differs from completed arm '+$oldArmId+' '+$db.name)}
 }
}
# terminal startup changes selected-*.dat (Market Watch selection state). The
# old pre-launch aggregate digest therefore cannot certify present folders.
# Record that limit rather than asserting historical per-file equality.
$completedTreeDifferences=@()
$oldNames=@(@($completedSymbolFiles.off.name)+@($completedSymbolFiles.on.name)|Sort-Object -Unique)
foreach($name in $oldNames){
 $a=@($completedSymbolFiles.off|Where-Object name -eq $name)
 $b=@($completedSymbolFiles.on|Where-Object name -eq $name)
 if($a.Count -ne 1 -or $b.Count -ne 1 -or $a[0].sha256 -ne $b[0].sha256){
  if([IO.Path]::GetFileName($name) -notlike 'selected-*.dat'){throw ('Unexpected completed symbol-tree difference outside selection cache '+$name)}
  $completedTreeDifferences+=[pscustomobject]@{name=$name;kind='VOLATILE_SELECTION_CACHE';off=@($a);on=@($b)}
 }
}
if($sourceSymbols -ne $baselineOff[0].symbols_sha256 -and
   [IO.Path]::GetFullPath($SourceDataRoot).TrimEnd('\') -ne [IO.Path]::GetFullPath($baselineOff[0].runtime).TrimEnd('\')){
 throw 'Historical whole-tree digest drift requires explicit preserved completed OFF SourceDataRoot; do not substitute the live terminal tree'
}
$symbolSnapshotAudit=[ordered]@{
 old_prepared_symbols_digest=$baselineOff[0].symbols_sha256
 current_source_symbols_digest=$sourceSymbols
 source_matches_old_prepared_full_tree=($sourceSymbols -eq $baselineOff[0].symbols_sha256)
 source_snapshot_basis='PRESERVED_COMPLETED_OFF_CURRENT_TREE;NEW_OFF_ON_FREEZE_IDENTICAL_FULL_TREE'
 current_completed_arm_full_tree_digests=$completedSymbolDigests
 database_files_checked=$sourceDatabases.Count
 database_files=$sourceDatabases
 database_parity='SOURCE_SYMBOLS_DAT_MATCH_BOTH_COMPLETED_ARMS'
 completed_arm_tree_differences=$completedTreeDifferences
 historical_pretest_database_equality='NOT_ESTABLISHED_NO_PRETEST_PER_FILE_HASHES'
 runtime_contract_equivalence='PENDING_NATIVE_INIT_CONFIG_AND_OFF_BASELINE_COMPARE'
 selection_cache_note='Current completed-arm trees differ only in selected-*.dat; run-time writes are consistent with their timestamps. Old aggregate equality is not claimed.'
}
foreach($name in $seedFiles){if($seedHashes[$name] -ne $baselineOff[0].artifact_sha256.($name)){throw ('Runtime binary differs from frozen previous baseline '+$name)}}
$copyBytes=0L
foreach($path in @($history.Values)+@($ticks.Values)){$copyBytes+=(Get-Item -LiteralPath $path).Length}
foreach($path in Get-ChildItem -LiteralPath $symbolSource -File -Recurse){$copyBytes+=$path.Length}
foreach($name in $seedFiles){$copyBytes+=(Get-Item -LiteralPath (Join-Path $RuntimeSeed $name)).Length}
$requiredFree=[Math]::Max(2GB,2*$copyBytes+1GB)
$runtimeParentResolved=[IO.Path]::GetFullPath($RuntimeParent)
if($runtimeParentResolved -notmatch '^[A-Za-z]:\\'){throw 'RuntimeParent must name an explicit local absolute directory'}
$runtimeDrive=$runtimeParentResolved.Substring(0,1)
if((Get-PSDrive -Name $runtimeDrive).Free -lt $requiredFree){throw ('Insufficient free space for two independent annual caches; required bytes='+$requiredFree)}
New-Item -ItemType Directory -Path $runtimeParentResolved -Force|Out-Null
$batch=[datetime]::UtcNow.ToString('yyyyMMdd_HHmmss')+'_UTC_'+[guid]::NewGuid().ToString('N').Substring(0,8)
$out=Join-Path $PSScriptRoot $batch
$parent=Join-Path $runtimeParentResolved $batch
if((Test-Path -LiteralPath $out) -or (Test-Path -LiteralPath $parent)){throw 'Unique batch path already exists'}
New-Item -ItemType Directory -Path $out,$parent -Force|Out-Null
$arms=@();$firstSettings=$null;$firstBinary=''
foreach($arm in @('off','on')){
 $runtime=Join-Path $parent $arm;$publicOut=Join-Path $out $arm
 foreach($path in @($runtime,$publicOut,(Join-Path $runtime 'config'),(Join-Path $runtime 'MQL5/Experts'),(Join-Path $runtime 'MQL5/Profiles/Tester'),(Join-Path $runtime ('bases/'+$server)))){New-Item -ItemType Directory -Path $path -Force|Out-Null}
 foreach($name in $seedFiles){
  Copy-Item -LiteralPath (Join-Path $RuntimeSeed $name) -Destination (Join-Path $runtime $name)
  if((Hash (Join-Path $runtime $name)) -ne $seedHashes[$name]){throw ('Runtime seed changed '+$name)}
 }
 foreach($name in @('accounts.dat','servers.dat')){Copy-Item -LiteralPath (Join-Path $SourceDataRoot ('config/'+$name)) -Destination (Join-Path $runtime ('config/'+$name))}
 Copy-Item -LiteralPath $symbolSource -Destination (Join-Path $runtime ('bases/'+$server+'/symbols')) -Recurse
 $symbolHash=SymbolDigest (Join-Path $runtime ('bases/'+$server+'/symbols'))
 if($symbolHash -ne $sourceSymbols){throw 'Copied symbol specifications changed'}
 $destHistory=Join-Path $runtime ('bases/'+$server+'/history/XAUUSD+')
 $destTicks=Join-Path $runtime ('bases/'+$server+'/ticks/XAUUSD+')
 New-Item -ItemType Directory -Path $destHistory,$destTicks -Force|Out-Null
 $cache=@{}
 foreach($entry in $history.GetEnumerator()){Copy-Item -LiteralPath $entry.Value -Destination (Join-Path $destHistory $entry.Key);$cache['history/'+$entry.Key]=Hash (Join-Path $destHistory $entry.Key)}
 foreach($entry in $ticks.GetEnumerator()){Copy-Item -LiteralPath $entry.Value -Destination (Join-Path $destTicks $entry.Key);$cache['ticks/'+$entry.Key]=Hash (Join-Path $destTicks $entry.Key)}
 foreach($key in $sourceCache.Keys){if($cache[$key] -ne $sourceCache[$key]){throw ('Source/cache changed '+$key)}}
 $binary=Join-Path $runtime 'MQL5/Experts/Wave33OppositeConflictVerifier.ex5'
 Copy-Item -LiteralPath (Join-Path $repo 'mql/Experts/Wave33OppositeConflictVerifier.ex5') -Destination $binary
 $preset=Join-Path $repo ('presets/wave33/Wave33OppositeConflict_v200_B_'+$arm.ToUpperInvariant()+'.set')
 $settings=[ordered]@{}
 foreach($line in Get-Content -LiteralPath $preset -Encoding ASCII){if($line -match '^(Inp\w+)=(.*)$'){if($settings.Contains($matches[1])){throw 'Duplicate input key'};$settings[$matches[1]]=$matches[2]}}
 if($settings.Count -ne 78 -or $settings.InpPattern -ne '1' -or $settings.InpRewardR -ne '1.0' -or $settings.InpMaxHoldHours -ne '24.0' -or $settings.InpH1WaitMinutes -ne '60' -or $settings.InpEnableTesterOrders -ne 'true' -or $settings.InpObstacleMode -ne '0'){throw 'Fixed annual RR1 input snapshot required'}
 foreach($flag in @('InpScaleOut','InpStepSL','InpExtendTPToWave1','InpExitOnOppositeWave1','InpCloseBeforeWeekend','InpScreenshots','InpDraw','InpHTFDraw','InpSkipH1LowEfficiency','InpSkipPriorLevelRetest','InpSkipChoppyWave1','InpH1BreakoutWait')){if($settings[$flag] -ne 'false'){throw ('Unexpected enabled policy/render flag '+$flag)}}
 if($settings.InpHTFCaptureMoment -ne '1' -or $settings.InpCancelConnectedOpposite -ne 'true' -or $settings.InpSkipBothConnectedWave1 -ne 'true'){throw 'Fixed W2 capture and existing connected-endpoint cancellation required'}
 if($settings.InpSkipBothConfirmedOpposite -ne $(if($arm -eq 'off'){'false'}else{'true'})){throw 'OFF/ON policy value incorrect'}
 if($arm -eq 'off'){$firstSettings=$settings;$firstBinary=Hash $binary}
 else{
  $delta=@($settings.Keys|Where-Object{$_ -ne 'InpRunTag' -and $settings[$_] -ne $firstSettings[$_]})
  if(($delta -join ',') -ne 'InpSkipBothConfirmedOpposite'){throw 'More than one decision parameter changed'}
  if((Hash $binary) -ne $firstBinary){throw 'EA binary differs between arms'}
 }
 $tag='w33conflict_'+$batch+'_'+$arm;$settings.InpRunTag=$tag
 $setName=$tag+'.set';$setPath=Join-Path $runtime ('MQL5/Profiles/Tester/'+$setName)
 @($settings.GetEnumerator()|ForEach-Object{$_.Key+'='+$_.Value})|Set-Content -LiteralPath $setPath -Encoding ASCII
 Copy-Item -LiteralPath $setPath -Destination (Join-Path $publicOut 'inputs.set')
 $disabled="[Experts]`r`nEnabled=0`r`nAllowLiveTrading=0`r`nAllowDllImport=0`r`n"
 $common="[Common]`r`nLogin=$privateLogin`r`nServer=$server`r`nProxyEnable=0`r`nCertInstall=0`r`nKeepPrivate=0`r`nNewsEnable=0`r`n"
 ($common+$disabled)|Set-Content -LiteralPath (Join-Path $runtime 'config/common.ini') -Encoding ASCII
 $port=if($arm -eq 'off'){39740}else{39741}
 $public=$disabled+@"
[Tester]
Expert=Wave33OppositeConflictVerifier.ex5
ExpertParameters=$setName
Symbol=XAUUSD+
Period=M1
Model=4
ExecutionMode=0
Optimization=0
FromDate=2025.01.01
ToDate=2026.01.01
Deposit=5000
Currency=USD
Leverage=100
UseLocal=1
UseRemote=0
UseCloud=0
Port=$port
Visual=0
ReplaceReport=0
ShutdownTerminal=1
Report=$tag
"@
 $ini=Join-Path $runtime ($tag+'.ini');($common+$public)|Set-Content -LiteralPath $ini -Encoding ASCII
 $public|Set-Content -LiteralPath (Join-Path $publicOut 'tester_public.ini') -Encoding ASCII
 $artifact=@{'terminal64.exe'=(Hash (Join-Path $runtime 'terminal64.exe'));'metatester64.exe'=(Hash (Join-Path $runtime 'metatester64.exe'));'MQL5/Experts/Wave33OppositeConflictVerifier.ex5'=(Hash $binary)}
 $artifact['MQL5/Profiles/Tester/'+$setName]=Hash $setPath
 $arms+=[pscustomobject]@{id=$arm;runtime=$runtime;output=$publicOut;tag=$tag;ini=$ini;ini_sha256=(Hash $ini);port=$port;artifact_sha256=$artifact;cache_sha256=$cache;symbols_sha256=$symbolHash;inputs=$settings;native_status='NOT_STARTED'}
}
# SourceDataRoot may still be open in the user's terminal; fail if its source
# datasets changed during copying rather than freezing two different snapshots.
foreach($entry in $history.GetEnumerator()){if((Hash $entry.Value) -ne $sourceCache['history/'+$entry.Key]){throw ('Source history changed during preparation '+$entry.Key)}}
foreach($entry in $ticks.GetEnumerator()){if((Hash $entry.Value) -ne $sourceCache['ticks/'+$entry.Key]){throw ('Source tick cache changed during preparation '+$entry.Key)}}
if((SymbolDigest $symbolSource) -ne $sourceSymbols){throw 'Source symbol specifications changed during preparation'}
# Recheck before freezing, so a concurrent compile/edit never silently changes the experiment.
foreach($p in $deploy.files_sha256.PSObject.Properties){
 if((Hash (Join-Path $repo $p.Name)) -ne $p.Value){throw ('Artifact changed during preparation '+$p.Name)}
 $dest=Join-Path $out ('frozen/'+$p.Name);New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force|Out-Null;Copy-Item -LiteralPath (Join-Path $repo $p.Name) -Destination $dest
}
Copy-Item -LiteralPath $deploymentPath -Destination (Join-Path $out 'deployment.json')
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'PLAN.md') -Destination (Join-Path $out 'PLAN.md')
$state=[ordered]@{status='PREPARED';batch=$batch;output=$out;arms=$arms;single_changed_parameter='InpSkipBothConfirmedOpposite';date_from='2025.01.01';date_to='2026.01.01';symbol='XAUUSD+';upper_tf='M5';lower_tf='M1';requested_tick_model=4;tick_coverage='All 202501-202512 TKC exist; completeness, fallback, execution costs and equal bars require post-run audit';clock='BROKER_SOURCE_TIME_UTC_MAPPING_UNVERIFIED';source_server=$server;source_data_root=$SourceDataRoot;reference_baseline_batch=$baseline.batch;symbol_snapshot_audit=$symbolSnapshotAudit;deployment_sha256=(Hash $deploymentPath);native_performance='NOT_RUN';stop_after_launch=$true;auto_analysis=$false;decision='FIXED_PREVIOUSLY_EXAMINED_YEAR_COMPARISON_NOT_OOS_OR_PROMOTION'}
SaveJson $symbolSnapshotAudit (Join-Path $out 'symbol_snapshot_audit.json')
SaveJson $state (Join-Path $out 'status.json');SaveJson $state (Join-Path $PSScriptRoot 'latest.json')
Write-Output ('PREPARED '+$batch+'; annual equal-cache OFF/ON; only InpSkipBothConfirmedOpposite differs; no terminal started')
