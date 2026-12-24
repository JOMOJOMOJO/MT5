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
$common=Join-Path $env:APPDATA 'MetaQuotes/Terminal/Common/Files'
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
foreach($marker in @('WAVE1_CAP_TEST_SUMMARY','REWARD_RATIO_TEST_SUMMARY','OPPOSITE_CONFLICT_TEST_SUMMARY','FIXED_ENTRY_RR_TEST_SUMMARY','H1_WAIT_TEST_SUMMARY','HTF_HUMAN_TEST_RESULT','HTF_CHANNEL_SELECTION_TEST_RESULT','HTF_SNAPSHOT_TIMING_TEST_RESULT','HTF_BREAKOUT_TEST_SUMMARY','HTF_CORE_TEST_RESULT')){
 if($logText -notmatch ($marker+' checks=[1-9]\d* failures=0')){throw ('OnInit self-test summary missing '+$marker)}
}
if($logText -match '(INIT_[A-Z_]*FAILED|(?:WAVE1_CAP|REWARD_RATIO|OPPOSITE_CONFLICT|FIXED_ENTRY_RR|H1_WAIT)_TEST_FAIL\s|(?:[A-Z_]+TEST_(?:RESULT|SUMMARY)) checks=\d+ failures=[1-9])'){throw 'Native self-test/init failure; preserve original runtime for review'}
$private=[IO.File]::ReadAllText($job.ini);$privateLogin=[regex]::Match($private,'(?m)^Login=(\d+)\s*$').Groups[1].Value
if($state.single_changed_parameter -ne 'InpCapTPAtWave1' -or $state.reward_r -ne '1.0' -or ($state.cap_grid -join ',') -ne 'False,True'){throw 'Frozen cap grid changed'}
if((Hash $state.previous_native_rr1.raw_deals_file) -ne $state.previous_native_rr1.raw_deals_sha256 -or (Hash $state.previous_native_rr1.config_file) -ne $state.previous_native_rr1.config_sha256){throw 'Frozen previous RR1 reference changed'}
$oldConfig=ReadValues $state.previous_native_rr1.config_file
function EconomicDeals([string]$path){
 $rows=@(Import-Csv -LiteralPath $path -Delimiter ';' -Encoding UTF8)
 if(!$rows.Count){throw 'No native raw deals'}
 $required=@('setup_id','position_id','time_msc','entry','type','volume','price','profit','commission','swap','fee','reason')
 foreach($key in $required){if($key -notin @($rows[0].PSObject.Properties.Name)){throw ('Missing native-deal field '+$key)}}
 $records=@($rows|Sort-Object time_msc,setup_id,entry,type,volume,price|ForEach-Object{[ordered]@{setup_id=$_.setup_id;time_msc=$_.time_msc;entry=$_.entry;type=$_.type;volume=$_.volume;price=$_.price;profit=$_.profit;commission=$_.commission;swap=$_.swap;fee=$_.fee;reason=$_.reason}})
 return (ConvertTo-Json -InputObject $records -Depth 8 -Compress)
}
function Number([string]$value){return [double]::Parse($value,[Globalization.CultureInfo]::InvariantCulture)}
function NativeAccounting([string]$path){
 $rows=@(Import-Csv -LiteralPath $path -Delimiter ';' -Encoding UTF8);$positions=@()
 foreach($group in $rows|Group-Object position_id){
  $ins=@($group.Group|Where-Object entry -eq 'DEAL_ENTRY_IN');$outs=@($group.Group|Where-Object entry -in @('DEAL_ENTRY_OUT','DEAL_ENTRY_OUT_BY'))
  if(!$ins.Count -or !$outs.Count -or ($ins.Count+$outs.Count) -ne $group.Count){throw ('Incomplete/unsupported native position '+$group.Name)}
  $inVolume=0.0;$outVolume=0.0;$net=0.0;$profit=0.0;$commission=0.0;$swap=0.0;$fee=0.0
  foreach($row in $ins){$inVolume+=Number $row.volume};foreach($row in $outs){$outVolume+=Number $row.volume}
  if([math]::Abs($inVolume-$outVolume) -gt 1e-8){throw ('Native position volume not closed '+$group.Name)}
  foreach($row in $group.Group){$profit+=Number $row.profit;$commission+=Number $row.commission;$swap+=Number $row.swap;$fee+=Number $row.fee}
  $net=$profit+$commission+$swap+$fee
  $ids=@($group.Group.setup_id|Sort-Object -Unique);if($ids.Count -ne 1 -or !$ids[0]){throw 'Native position attribution not unique'}
  $positions+=[pscustomobject]@{position_id=$group.Name;setup_id=$ids[0];entry_deals=$ins.Count;exit_deals=$outs.Count;entry_volume=$inVolume;exit_volume=$outVolume;profit=$profit;commission=$commission;swap=$swap;fee=$fee;net_cash=$net;entry_msc=($ins.time_msc|Sort-Object|Select-Object -First 1);exit_msc=($outs.time_msc|Sort-Object|Select-Object -Last 1)}
 }
 return [pscustomobject]@{positions=$positions;count=$positions.Count;volume_complete=$true;net_cash=($positions|Measure-Object net_cash -Sum).Sum;scope='actual native deals with all entry/exit profit,commission,swap,fee; R and trade attribution require later analysis'}
}
$oldEconomic=EconomicDeals $state.previous_native_rr1.raw_deals_file
$ready=@();$seenCap=@{}
foreach($file in $configs){
 $config=ReadValues $file.FullName
 if($config.ea_version -ne '2.03' -or $config.symbol -ne 'XAUUSD+' -or $config.upper_tf -ne 'PERIOD_M5' -or $config.lower_tf -ne 'PERIOD_M1'){throw 'Unexpected pass identity'}
 if($config.optimization -ne '1' -or $config.fixed_entry_rr_audit -notin @('false','0') -or $config.fixed_entry_rr_file -ne ''){throw 'Actual optimization/disabled observer identity missing'}
 if([math]::Abs((Number $config.reward_r)-1.0) -gt 1e-12){throw 'Native base reward differs from frozen1R'}
 if($config.cap_tp_at_wave1 -in @('false','0')){$cap=$false;$capKey='off'}elseif($config.cap_tp_at_wave1 -in @('true','1')){$cap=$true;$capKey='on'}else{throw 'Cap policy config missing/invalid'}
 if($seenCap.ContainsKey($capKey)){throw ('Duplicate cap pass '+$capKey)};$seenCap[$capKey]=$true
 $pass=@($state.passes|Where-Object cap_enabled -eq $cap)[0]
 foreach($key in @('extend_tp_to_wave1','scale_out','step_sl','exit_on_opposite_wave1','close_before_weekend','h1_breakout_wait','skip_h1_low_efficiency','skip_choppy_wave1','skip_prior_level_retest')){
  if($config[$key] -notin @('false','0')){throw ('Forbidden extra policy '+$key+' cap'+$capKey)}
 }
 if([math]::Abs((Number $config.max_hold_hours)-24.0) -gt 1e-12 -or $config.tester_orders -notin @('true','1')){throw 'Native orders/24h required'}
 foreach($key in @('point','tick_size','contract_size','volume_min','volume_step','symbol_calc_mode','account_currency','symbol_currency_profit')){if($config[$key] -ne $oldConfig[$key]){throw ('Native contract differs from prior RR1 '+$key)}}
 $tag=$file.Name.Substring(0,$file.Name.Length-'_config.csv'.Length)
 if($config.resolved_run_tag -ne $tag -or !$tag.StartsWith($state.tag_prefix+'_')){throw 'Resolved tag mismatch'}
 $sources=@(Get-ChildItem -LiteralPath $common -Filter ($tag+'*.csv') -File)
 $policyTag=H1PolicySafeTag $tag
 $policyFile=Join-Path $common ($policyTag+'_h1efficiency_policy_tests.csv')
 if(!(Test-Path -LiteralPath $policyFile)){throw ('Missing sanitized inherited policy test cap'+$capKey)}
 if($policyTag -ne $tag){$sources+=Get-Item -LiteralPath $policyFile}
 $required=@('_config.csv','_events.csv','_raw_deals.csv','_daytrade.csv','_upper_bars.csv','_lower_bars.csv','_chop.csv','_context.csv','_htf_structure.csv','_htf_source_points.csv','_h1_breakout_wait.csv','_wave1_cap.csv')
 foreach($suffix in $required){if(($tag+$suffix) -notin @($sources.Name)){throw ('Missing pass source '+$suffix+' cap'+$capKey)}}
 foreach($kind in @('lower_bars','upper_bars')){if((Hash (Join-Path $common ($tag+'_'+$kind+'.csv'))) -ne $state.baseline_bars_sha256.($kind).sha256){throw ('Full-year '+$kind+' differs from completed baseline cap'+$capKey)}}
 if((Get-Content -LiteralPath $policyFile -Raw -Encoding UTF8) -notmatch 'SUMMARY;PASS;\d+;0'){throw 'Per-pass inherited policy test CSV failed'}
 $rawPath=Join-Path $common ($tag+'_raw_deals.csv')
 $accounting=NativeAccounting $rawPath
 $baselineParity=$null
 if(!$cap){
  $baselineParity=((EconomicDeals $rawPath) -eq $oldEconomic)
  if(!$baselineParity -or $accounting.count -ne [int]$state.previous_native_rr1.expected_entries){throw 'CapOFF failed prior native RR1 economic parity; stop comparison interpretation'}
 }
 $capRows=@(Import-Csv -LiteralPath (Join-Path $common ($tag+'_wave1_cap.csv')) -Delimiter ';' -Encoding UTF8)
 if(!$capRows.Count){throw ('Cap audit empty cap'+$capKey)}
 $capHeader='observed_at;setup_id;phase;enabled;direction;peak_at;peak_known_at;peak_price;frozen;frozen_target;effective_buffer_points;order_spread_points;entry;original_sl;base_tp;selected_tp;applied;fill_crossed;result;broker_tp;initial_risk_money;filled_volume;position_id;closed_volume'
 if((Get-Content -LiteralPath (Join-Path $common ($tag+'_wave1_cap.csv')) -Encoding UTF8 -TotalCount 1) -ne $capHeader){throw 'Cap audit24column schema differs'}
 $enabledValues=if($cap){@('true','1')}else{@('false','0')}
 foreach($row in $capRows){
  if($row.enabled -notin $enabledValues){throw 'Cap audit policy does not match pass'}
  if($row.applied -in @('true','1') -and (Number $row.selected_tp) -gt 0 -and (Number $row.base_tp) -gt 0){
   $direction=Number $row.direction
   if($direction -notin @(-1,1) -or $direction*((Number $row.selected_tp)-(Number $row.base_tp)) -gt 1e-8){throw 'Cap audit illegally extends base TP'}
  }
 }

 $ready+=[pscustomobject]@{pass=$pass;tag=$tag;cap_enabled=$cap;cap_key=$capKey;sources=$sources;config=$config;native_accounting=$accounting;previous_rr1_economic_parity=$baselineParity;cap_audit_rows=$capRows.Count;h1_policy_safe_tag=$policyTag;h1_policy_test_file=$policyFile}
}
if((($seenCap.Keys|Sort-Object) -join ',') -ne 'off,on'){throw 'Both cap policies not complete'}
$nativeReports=@(Get-ChildItem -LiteralPath $job.runtime -File|Where-Object{$_.Name -like ($state.tag_prefix+'*') -and $_.Extension -in @('.xml','.htm','.html','.png','.gif')})
$caches=@();$cacheRoot=Join-Path $job.runtime 'Tester/cache';if(Test-Path -LiteralPath $cacheRoot){$caches=@(Get-ChildItem -LiteralPath $cacheRoot -File -Recurse)}
if(!$nativeReports.Count -and !$caches.Count){throw 'Optimization XML/report/cache evidence absent'}
$manifest=@();$checks=@();$warnings=@()
# Copy only after BOTH passes pass identity/year/contract/native-accounting checks.
foreach($item in $ready){
 $pass=$item.pass;$dest=Join-Path $pass.output 'source';New-Item -ItemType Directory -Path $dest -Force|Out-Null
 foreach($file in $item.sources){$target=Join-Path $dest $file.Name;if(Test-Path -LiteralPath $target){if((Hash $target) -ne (Hash $file.FullName)){throw ('Collected source changed '+$file.Name)}}else{Copy-Item -LiteralPath $file.FullName -Destination $target};$manifest+=[pscustomobject]@{pass=$pass.id;kind='original';source=$file.FullName;file=$target;source_sha256=(Hash $file.FullName);sha256=(Hash $target);size=$file.Length}}
 $pass.tag=$item.tag;$pass.native_status='COMPLETED_RESULTS_COLLECTED'
 $checks+=[pscustomobject]@{pass=$pass.id;cap_enabled=$item.cap_enabled;native_optimization_finished=$true;full_year_m1_m5_exact_baseline=$true;native_self_tests='PASS_GLOBAL_ONINIT_LOG_AND_EACH_PASS_INIT_GATE';h1_policy_safe_tag=$item.h1_policy_safe_tag;h1_policy_test_sha256=(Hash $item.h1_policy_test_file);native_positions=$item.native_accounting.count;full_exit_volume=$item.native_accounting.volume_complete;previous_rr1_economic_parity=$item.previous_rr1_economic_parity;cap_audit_rows=$item.cap_audit_rows;real_tick_purity='NOT_CERTIFIED_REQUIRES_DATA_AUDIT'}
 SaveJson $item.native_accounting (Join-Path $pass.output 'native_economic_accounting.json')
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
Write-Output ('RESULTS_COLLECTED '+$state.batch+' two actual native capOFF/capON optimization passes; artifacts='+$manifest.Count+'; no tester started or performance analysis')
