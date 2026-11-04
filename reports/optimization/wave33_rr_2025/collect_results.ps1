[CmdletBinding()]
param()
# Manual only, after the user resumes. Does not start or wait on a terminal.
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
function Hash([string]$path){return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
function SaveJson($value,[string]$path){ConvertTo-Json -InputObject $value -Depth 30|Set-Content -LiteralPath $path -Encoding UTF8}
function ReadValues([string]$path){$values=@{};foreach($row in Import-Csv -LiteralPath $path -Delimiter ';' -Encoding UTF8){if($values.ContainsKey($row.parameter)){throw ('Duplicate parameter '+$path+' '+$row.parameter)};$values[$row.parameter]=$row.value};return $values}
function H1PolicySafeTag([string]$tag){
 # Match frozen W33H1EffSafeTag exactly: first80 characters, ASCIIalnum/_/-.
 $prefix=$tag.Substring(0,[Math]::Min(80,$tag.Length))
 $safe=$prefix -creplace '[^A-Za-z0-9_-]','_'
 if($safe -eq ''){return 'w33_h1eff_policy'};return $safe
}
function Redact([string]$text,[string]$privateLogin){
 if($privateLogin){$text=$text.Replace($privateLogin,'[REDACTED_ACCOUNT]')}
 $text=[regex]::Replace($text,'(?im)(\b(?:login|account|password|investor|authorization)\s*[:=]\s*)[^\r\n]*','$1[REDACTED]')
 return $text
}
$latest=Join-Path $PSScriptRoot 'latest.json';$state=Get-Content -LiteralPath $latest -Raw -Encoding UTF8|ConvertFrom-Json
if($state.status -notin @('LAUNCHED_AWAIT_USER_RESUME','RESULTS_COLLECTED') -or $state.expected_passes -ne 2 -or $state.optimization -ne 1){throw 'Expected launched two-pass optimization'}
$job=$state.job
if(@(Get-Process -Name terminal64 -ErrorAction SilentlyContinue|Where-Object{$_.Path -eq (Join-Path $job.runtime 'terminal64.exe')}).Count){throw 'Terminal is still running; no collection or polling'}
if((Hash $state.cohort.file_common_path) -ne $state.cohort.sha256){throw 'Frozen common cohort changed'}
$common=Split-Path -Parent $state.cohort.file_common_path
$configs=@(Get-ChildItem -LiteralPath $common -Filter ($state.tag_prefix+'*_config.csv') -File)
if($configs.Count -ne 2){throw ('Exactly2 pass configs required; observed '+$configs.Count)}
$allLogs=@()
foreach($root in @((Join-Path $job.runtime 'logs'),(Join-Path $job.runtime 'Tester/logs'))){if(Test-Path -LiteralPath $root){$allLogs+=@(Get-ChildItem -LiteralPath $root -Filter '*.log' -File)}}
$agentRoot=Join-Path $job.runtime 'Tester'
$agents=@(Get-ChildItem -LiteralPath $agentRoot -Directory -Filter 'Agent-*' -ErrorAction SilentlyContinue)
foreach($agent in $agents){$root=Join-Path $agent.FullName 'logs';if(Test-Path -LiteralPath $root){$allLogs+=@(Get-ChildItem -LiteralPath $root -Filter '*.log' -File)}}
$allLogs=@($allLogs|Sort-Object FullName -Unique)
if(!$allLogs.Count -or !$agents.Count){throw 'Native optimization/agent logs absent'}
$logText=(@($allLogs|ForEach-Object{Get-Content -LiteralPath $_.FullName -Raw}) -join "`r`n")
if($logText -notmatch '(?i)(optimization|最適化).{0,90}(finished|completed|終了|完了)|(finished|completed|終了|完了).{0,90}(optimization|最適化)'){throw 'Native optimization-finished marker not verified'}
foreach($marker in @('REWARD_RATIO_TEST_SUMMARY','OPPOSITE_CONFLICT_TEST_SUMMARY','FIXED_ENTRY_RR_TEST_SUMMARY','H1_WAIT_TEST_SUMMARY','HTF_HUMAN_TEST_RESULT','HTF_CHANNEL_SELECTION_TEST_RESULT','HTF_SNAPSHOT_TIMING_TEST_RESULT','HTF_BREAKOUT_TEST_SUMMARY','HTF_CORE_TEST_RESULT')){
 if($logText -notmatch ($marker+' checks=[1-9]\d* failures=0')){throw ('OnInit self-test summary missing '+$marker)}
}
if($logText -match '(INIT_[A-Z_]*FAILED|(?:REWARD_RATIO|OPPOSITE_CONFLICT|FIXED_ENTRY_RR|H1_WAIT)_TEST_FAIL\s|(?:[A-Z_]+TEST_(?:RESULT|SUMMARY)) checks=\d+ failures=[1-9])'){throw 'Native self-test/init failure; preserve original runtime for review'}
$private=[IO.File]::ReadAllText($job.ini);$privateLogin=[regex]::Match($private,'(?m)^Login=(\d+)\s*$').Groups[1].Value
$cohort=@(Import-Csv -LiteralPath $state.cohort.file_common_path -Delimiter ';' -Encoding UTF8)
$cohortIDs=@($cohort.cohort_id|Sort-Object)
$ready=@();$seenRR=@{}
foreach($file in $configs){
 $config=ReadValues $file.FullName
 if($config.ea_version -ne '2.01' -or $config.symbol -ne 'XAUUSD+' -or $config.upper_tf -ne 'PERIOD_M5' -or $config.lower_tf -ne 'PERIOD_M1'){throw 'Unexpected pass identity'}
 if($config.optimization -ne '1' -or $config.fixed_entry_rr_audit -notin @('true','1') -or $config.fixed_entry_rr_file -ne $state.cohort.file_common_name){throw 'Actual optimization/observer input identity missing'}
 $rr=[double]::Parse($config.reward_r,[Globalization.CultureInfo]::InvariantCulture)
 if([math]::Abs($rr-1.0) -lt 1e-9){$rrKey='1.0'}elseif([math]::Abs($rr-1.2) -lt 1e-9){$rrKey='1.2'}else{throw ('Unexpected RR '+$config.reward_r)}
 if($seenRR.ContainsKey($rrKey)){throw ('Duplicate RR pass '+$rrKey)};$seenRR[$rrKey]=$true
 $pass=@($state.passes|Where-Object reward_r -eq $rrKey)[0]
 $tag=$file.Name.Substring(0,$file.Name.Length-'_config.csv'.Length)
 if($config.resolved_run_tag -ne $tag -or !$tag.StartsWith($state.tag_prefix+'_')){throw 'Resolved tag mismatch'}
 $sources=@(Get-ChildItem -LiteralPath $common -Filter ($tag+'*.csv') -File)
 $policyTag=H1PolicySafeTag $tag
 $policyFile=Join-Path $common ($policyTag+'_h1efficiency_policy_tests.csv')
 if(!(Test-Path -LiteralPath $policyFile)){throw ('Missing sanitized inherited policy test RR'+$rrKey)}
 if($policyTag -ne $tag){$sources+=Get-Item -LiteralPath $policyFile}
 $required=@('_config.csv','_events.csv','_raw_deals.csv','_daytrade.csv','_upper_bars.csv','_lower_bars.csv','_chop.csv','_context.csv','_htf_structure.csv','_htf_source_points.csv','_h1_breakout_wait.csv','_fixed_entry_rr.csv','_fixed_entry_rr_summary.csv')
 foreach($suffix in $required){if(($tag+$suffix) -notin @($sources.Name)){throw ('Missing pass source '+$suffix+' RR'+$rrKey)}}
 foreach($kind in @('lower_bars','upper_bars')){if((Hash (Join-Path $common ($tag+'_'+$kind+'.csv'))) -ne $state.baseline_bars_sha256.($kind).sha256){throw ('Full-year '+$kind+' differs from completed baseline RR'+$rrKey)}}
 if((Get-Content -LiteralPath $policyFile -Raw -Encoding UTF8) -notmatch 'SUMMARY;PASS;\d+;0'){throw 'Per-pass inherited policy test CSV failed'}
 $observer=ReadValues (Join-Path $common ($tag+'_fixed_entry_rr_summary.csv'))
 if($observer.schema -ne 'FIXED_ENTRY_RR_QUOTES_V1' -or [int]$observer.cohort_rows -ne 347 -or [int]$observer.orders_sent_by_observer -ne 0){throw 'Fixed-entry observer identity/count mismatch'}
 if(([int]$observer.closed+[int]$observer.unstarted_censored+[int]$observer.active_censored) -ne 347 -or [int]$observer.started -ne ([int]$observer.closed+[int]$observer.active_censored)){throw 'Observer cohort accounting does not reconcile'}
 if([math]::Abs([double]::Parse($observer.rr,[Globalization.CultureInfo]::InvariantCulture)-$rr) -gt 1e-9 -or $observer.source_csv -ne $state.cohort.file_common_name){throw 'Observer RR/source mismatch'}
 $paths=@(Import-Csv -LiteralPath (Join-Path $common ($tag+'_fixed_entry_rr.csv')) -Delimiter ';' -Encoding UTF8)
 if($paths.Count -ne 347 -or @($paths.cohort_id|Sort-Object -Unique).Count -ne 347 -or (@($paths.cohort_id|Sort-Object) -join '|') -ne ($cohortIDs -join '|')){throw 'Observer did not retain all frozen347 IDs'}
 if(@($paths|Where-Object{[math]::Abs([double]::Parse($_.rr,[Globalization.CultureInfo]::InvariantCulture)-$rr) -gt 1e-9}).Count){throw 'Observer row RR differs'}
 $ready+=[pscustomobject]@{pass=$pass;tag=$tag;reward_r=$rrKey;sources=$sources;config=$config;observer=$observer;h1_policy_safe_tag=$policyTag;h1_policy_test_file=$policyFile}
}
if((($seenRR.Keys|Sort-Object) -join ',') -ne '1.0,1.2'){throw 'Both RR values not complete'}
$nativeReports=@(Get-ChildItem -LiteralPath $job.runtime -File|Where-Object{$_.Name -like ($state.tag_prefix+'*') -and $_.Extension -in @('.xml','.htm','.html','.png','.gif')})
$caches=@();$cacheRoot=Join-Path $job.runtime 'Tester/cache';if(Test-Path -LiteralPath $cacheRoot){$caches=@(Get-ChildItem -LiteralPath $cacheRoot -File -Recurse)}
if(!$nativeReports.Count -and !$caches.Count){throw 'Optimization XML/report/cache evidence absent'}
$manifest=@();$checks=@();$warnings=@()
# Copy only after BOTH passes pass identity/year/cohort checks.
foreach($item in $ready){
 $pass=$item.pass;$dest=Join-Path $pass.output 'source';New-Item -ItemType Directory -Path $dest -Force|Out-Null
 foreach($file in $item.sources){$target=Join-Path $dest $file.Name;if(Test-Path -LiteralPath $target){if((Hash $target) -ne (Hash $file.FullName)){throw ('Collected source changed '+$file.Name)}}else{Copy-Item -LiteralPath $file.FullName -Destination $target};$manifest+=[pscustomobject]@{pass=$pass.id;kind='original';source=$file.FullName;file=$target;source_sha256=(Hash $file.FullName);sha256=(Hash $target);size=$file.Length}}
 $pass.tag=$item.tag;$pass.native_status='COMPLETED_RESULTS_COLLECTED'
 $checks+=[pscustomobject]@{pass=$pass.id;reward_r=$item.reward_r;native_optimization_finished=$true;full_year_m1_m5_exact_baseline=$true;native_self_tests='PASS_GLOBAL_ONINIT_LOG_AND_EACH_PASS_INIT_GATE';h1_policy_safe_tag=$item.h1_policy_safe_tag;h1_policy_test_sha256=(Hash $item.h1_policy_test_file);observer_summary=$item.observer;observer_scope='quote-path/cost-proxy, not native fill or changed swap equivalence';real_tick_purity='NOT_CERTIFIED_REQUIRES_DATA_AUDIT'}
 if([int]$item.observer.profit_calc_failures -gt 0 -or [int]$item.observer.invalid_quote_ticks -gt 0 -or [int]$item.observer.nonmonotonic_ticks -gt 0){$warnings+=[pscustomobject]@{pass=$pass.id;status='OBSERVER_REQUIRES_POST_RUN_AUDIT';summary=$item.observer}}
}
$nativeDest=Join-Path $state.output 'native';New-Item -ItemType Directory -Path $nativeDest -Force|Out-Null
foreach($file in $nativeReports){
 $target=Join-Path $nativeDest $file.Name;$kind='original'
 if($file.Extension -in @('.xml','.htm','.html')){$value=Redact ([IO.File]::ReadAllText($file.FullName)) $privateLogin;$value=[regex]::Replace($value,'(?i)(encoding\s*=\s*["''])utf-16','$1utf-8');$value=[regex]::Replace($value,'(?i)(charset\s*=\s*["'']?)utf-16','$1utf-8');if(Test-Path -LiteralPath $target){if([IO.File]::ReadAllText($target) -ne $value){throw 'Collected native report changed'}}else{[IO.File]::WriteAllText($target,$value,[Text.UTF8Encoding]::new($false))};$kind='account_redacted_utf8'}else{if(Test-Path -LiteralPath $target){if((Hash $target) -ne (Hash $file.FullName)){throw 'Collected native image changed'}}else{Copy-Item -LiteralPath $file.FullName -Destination $target}}
 $manifest+=[pscustomobject]@{pass='optimization';kind=$kind;source=$file.FullName;file=$target;source_sha256=(Hash $file.FullName);sha256=(Hash $target);size=(Get-Item -LiteralPath $target).Length}
}
$logsMeta=@();$index=0
foreach($file in $allLogs){
 $index++;$text=Redact ([IO.File]::ReadAllText($file.FullName)) $privateLogin;$target=Join-Path $nativeDest ('journal_{0:00}.log' -f $index)
 if(Test-Path -LiteralPath $target){if([IO.File]::ReadAllText($target) -ne $text){throw 'Collected journal changed'}}else{[IO.File]::WriteAllText($target,$text,[Text.UTF8Encoding]::new($false))}
 $logsMeta+=[pscustomobject]@{file=$file.FullName;source_sha256=(Hash $file.FullName)}
 $manifest+=[pscustomobject]@{pass='optimization';kind='account_redacted_utf8';source=$file.FullName;file=$target;source_sha256=(Hash $file.FullName);sha256=(Hash $target);size=(Get-Item -LiteralPath $target).Length}
 foreach($line in $text -split '\r?\n'){if($line -match '(?i)(no real ticks|real ticks absent|ticks?.{0,35}(missing|not found|generated)|generat.{0,25}ticks?|mismatch|unmatched|not enough|history.{0,25}(error|fail)|warning)'){$warnings+=[pscustomobject]@{pass='optimization';status='REQUIRES_POST_RUN_AUDIT';journal_line=$line}}}
}
# Binary optimizer caches are retained privately; publish identity/hash only.
$cacheMeta=@($caches|ForEach-Object{[pscustomobject]@{file=$_.FullName;sha256=(Hash $_.FullName);size=$_.Length;kind='PRIVATE_BINARY_HASH_ONLY'}})
SaveJson $cacheMeta (Join-Path $state.output 'native_cache_manifest.json');SaveJson $logsMeta (Join-Path $state.output 'native_log_manifest.json')
SaveJson $manifest (Join-Path $state.output 'result_manifest.json');SaveJson $checks (Join-Path $state.output 'native_completion.json');SaveJson @($warnings) (Join-Path $state.output 'data_quality_warnings.json')
$state.status='RESULTS_COLLECTED';$state.native_performance='COLLECTED_ANALYSIS_PENDING'
SaveJson $state (Join-Path $state.output 'status.json');SaveJson $state $latest
Write-Output ('RESULTS_COLLECTED '+$state.batch+' two actual optimization passes; artifacts='+$manifest.Count+'; no tester started or performance analysis')
