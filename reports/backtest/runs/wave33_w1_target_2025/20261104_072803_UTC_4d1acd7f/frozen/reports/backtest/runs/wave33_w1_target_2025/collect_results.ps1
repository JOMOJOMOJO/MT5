[CmdletBinding()]
param()
# Run manually only after the user resumes. Never starts or waits on MT5.
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
function Hash([string]$path){return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
function SaveJson($value,[string]$path){ConvertTo-Json -InputObject $value -Depth 30|Set-Content -LiteralPath $path -Encoding UTF8}
function ReadValues([string]$path){
 # MQL FileWrite leaves semicolons in free-text values unquoted. Keep the
 # complete suffix after the first separator without editing original CSVs.
 $lines=@(Get-Content -LiteralPath $path -Encoding UTF8)
 if(!$lines.Count -or $lines[0].TrimStart([char]0xFEFF) -ne 'parameter;value'){throw ('Unexpected parameter CSV header '+$path)}
 $values=@{}
 foreach($line in @($lines|Select-Object -Skip 1)){
  if($line -eq ''){continue};$index=$line.IndexOf(';')
  if($index -lt 1){throw ('Malformed parameter CSV '+$path)}
  $name=$line.Substring(0,$index);$value=$line.Substring($index+1)
  if($values.ContainsKey($name)){throw ('Duplicate parameter '+$name)};$values[$name]=$value
 }
 return $values
}
function Redact([string]$text,[string]$privateLogin){
 if($privateLogin){$text=$text.Replace($privateLogin,'[REDACTED_ACCOUNT]')}
 return [regex]::Replace($text,'(?im)(\b(?:login|account|password|investor|authorization)\s*[:=]\s*)[^\r\n]*','$1[REDACTED]')
}
$latest=Join-Path $PSScriptRoot 'latest.json';$state=Get-Content -LiteralPath $latest -Raw -Encoding UTF8|ConvertFrom-Json
if($state.status -notin @('LAUNCHED_AWAIT_USER_RESUME','RESULTS_COLLECTED') -or $state.optimization -ne 0 -or ($state.expected_modes -join ',') -ne 'rr1,w1' -or $state.orders_sent -ne 0){throw 'Expected launched no-order paired diagnostic'}
$job=$state.job
if(@(Get-Process -Name terminal64 -ErrorAction SilentlyContinue|Where-Object{$_.Path -eq (Join-Path $job.runtime 'terminal64.exe')}).Count){throw 'Dedicated terminal still running; no collection or polling'}
if((Hash $state.cohort.file_common_path) -ne $state.cohort.sha256){throw 'Frozen common cohort changed'}
$common=Split-Path -Parent $state.cohort.file_common_path
$configPath=Join-Path $common ($state.tag+'_config.csv')
if(!(Test-Path -LiteralPath $configPath)){throw 'Diagnostic config absent'}
$config=ReadValues $configPath
if($config.ea_version -ne '2.02' -or $config.symbol -ne 'XAUUSD+' -or $config.chart_tf -ne 'PERIOD_M1' -or $config.resolved_run_tag -ne $state.tag){throw 'Diagnostic identity mismatch'}
if($config.cohort_file -ne $state.cohort.file_common_name -or [double]::Parse($config.max_hold_hours,[Globalization.CultureInfo]::InvariantCulture) -ne 24 -or $config.orders_sent -ne '0' -or $config.optimization -ne '0' -or $config.tester -ne '1' -or $config.diagnostic_scope -ne 'QUOTE_PATH_ONLY_NO_NATIVE_BROKER_ORDER'){throw 'Diagnostic execution scope/input mismatch'}
$cohort=@(Import-Csv -LiteralPath $state.cohort.file_common_path -Delimiter ';' -Encoding UTF8)
$cohortIDs=@($cohort.cohort_id|Sort-Object)
if($cohort.Count -ne 347 -or @($cohortIDs|Sort-Object -Unique).Count -ne 347){throw 'Fixed cohort count/IDs changed'}
$logs=@()
foreach($root in @((Join-Path $job.runtime 'logs'),(Join-Path $job.runtime 'Tester/logs'))){if(Test-Path -LiteralPath $root){$logs+=@(Get-ChildItem -LiteralPath $root -Filter '*.log' -File)}}
$agents=@(Get-ChildItem -LiteralPath (Join-Path $job.runtime 'Tester') -Directory -Filter 'Agent-*' -ErrorAction SilentlyContinue)
foreach($agent in $agents){$root=Join-Path $agent.FullName 'logs';if(Test-Path -LiteralPath $root){$logs+=@(Get-ChildItem -LiteralPath $root -Filter '*.log' -File)}}
$logs=@($logs|Sort-Object FullName -Unique)
if(!$logs.Count -or !$agents.Count){throw 'Native diagnostic/agent logs absent'}
$text=(@($logs|ForEach-Object{Get-Content -LiteralPath $_.FullName -Raw}) -join "`r`n")
$agentLogText=(@($logs|Where-Object{$_.FullName -match '[\\/]Tester[\\/]Agent-[^\\/]+[\\/]logs[\\/]'}|ForEach-Object{Get-Content -LiteralPath $_.FullName -Raw}) -join "`r`n")
if($agentLogText -eq ''){throw 'Executing diagnostic agent log absent'}
if($text -notmatch 'Test passed in' -or $text -notmatch '2025\.01\.01\s+00:00.*2026\.01\.01\s+00:00'){throw 'Full-year native diagnostic completion not verified'}
if($text -notmatch 'REWARD_RATIO_TEST_SUMMARY checks=54 failures=0' -or $text -notmatch 'WAVE1_TARGET_TEST_SUMMARY checks=59 failures=0'){throw 'Native113 OnInit helper checks not verified'}
if($text -notmatch 'W1_DIAGNOSTIC_READY' -or $text -notmatch 'W1_DIAGNOSTIC_CLOSED.*orders_sent=0'){throw 'Ready/closed diagnostic markers absent'}
if($text -match '(INIT_[A-Z_]*FAILED|(?:REWARD_RATIO|WAVE1_TARGET)_TEST_FAIL\s|(?:REWARD_RATIO|WAVE1_TARGET)_TEST_SUMMARY checks=\d+ failures=[1-9])'){throw 'Native init/helper failure'}
# No trading call exists in the frozen diagnostic source; reject affirmative
# broker trade-entry messages rather than treating a virtual quote exit as one.
if($agentLogText -match '(?im)\bmarket\s+(buy|sell)\s+\d|\bdeal\s+#\d+\s+(buy|sell)\b'){throw 'Unexpected native broker trade entry in no-order diagnostic'}
$private=[IO.File]::ReadAllText($job.ini);$privateLogin=[regex]::Match($private,'(?m)^Login=(\d+)\s*$').Groups[1].Value
$ready=@();$sources=@(Get-Item -LiteralPath $configPath)
foreach($mode in @('rr1','w1')){
 $prefix=$state.tag+'_'+$mode
 $path=Join-Path $common ($prefix+'_fixed_entry_wave1.csv')
 $summaryPath=Join-Path $common ($prefix+'_fixed_entry_wave1_summary.csv')
 if(!(Test-Path -LiteralPath $path) -or !(Test-Path -LiteralPath $summaryPath)){throw ('Paired output missing '+$mode)}
 $summary=ReadValues $summaryPath;$modeNumber=if($mode -eq 'rr1'){0}else{1};$modeName=if($modeNumber -eq 0){'RR1_BASELINE'}else{'W1_TARGET'}
 if($summary.schema -ne 'FIXED_ENTRY_WAVE1_QUOTES_V1' -or [int]$summary.mode -ne $modeNumber -or $summary.mode_name -ne $modeName -or $summary.source_csv -ne $state.cohort.file_common_name -or [int]$summary.cohort_rows -ne 347 -or [int]$summary.orders_sent_by_observer -ne 0){throw ('Observer identity/count mismatch '+$mode)}
 if(([int]$summary.closed+[int]$summary.unstarted_censored+[int]$summary.active_censored+[int]$summary.target_unplaceable) -ne 347 -or [int]$summary.started -ne ([int]$summary.closed+[int]$summary.active_censored+[int]$summary.target_unplaceable)){throw ('Observer denominator does not reconcile '+$mode)}
 if([long]$summary.observed_ticks -ne [long]$state.expected_observed_ticks -or [long]$summary.last_valid_tick_msc -ne [long]$state.expected_last_valid_tick_msc -or [long]$summary.first_valid_tick_msc -le 0 -or [long]$summary.first_valid_tick_msc -gt [long]$cohort[0].entry_msc){throw ('Full native quote stream differs from frozen reference '+$mode)}
 $rows=@(Import-Csv -LiteralPath $path -Delimiter ';' -Encoding UTF8)
 if($rows.Count -ne 347 -or @($rows.cohort_id|Sort-Object -Unique).Count -ne 347 -or (@($rows.cohort_id|Sort-Object) -join '|') -ne ($cohortIDs -join '|')){throw ('Observer failed to preserve all347 IDs '+$mode)}
 if(@($rows[0].PSObject.Properties).Count -ne 62){throw ('Observer output62-column schema mismatch '+$mode)}
 if(@($rows|Where-Object{[int]$_.mode -ne $modeNumber -or $_.mode_name -ne $modeName -or $_.symbol -ne 'XAUUSD+'}).Count){throw ('Observer row mode/symbol mismatch '+$mode)}
 $allowed=@('TP','SL','TIME_LIMIT_24H','CENSORED_AT_STOP','CENSORED_UNSTARTED','NOT_PLACEABLE_TARGET')
 if(@($rows|Where-Object{$_.outcome -notin $allowed}).Count){throw ('Unknown observer outcome '+$mode)}
 if(@($rows|Where-Object outcome -eq 'NOT_PLACEABLE_TARGET').Count -ne [int]$summary.target_unplaceable -or @($rows|Where-Object outcome -eq 'CENSORED_AT_STOP').Count -ne [int]$summary.active_censored -or @($rows|Where-Object outcome -eq 'CENSORED_UNSTARTED').Count -ne [int]$summary.unstarted_censored){throw ('Observer row censoring summary mismatch '+$mode)}
 $sources+=Get-Item -LiteralPath $path;$sources+=Get-Item -LiteralPath $summaryPath
 $ready+=[pscustomobject]@{mode=$mode;prefix=$prefix;summary=$summary;path=$path;summary_path=$summaryPath}
}
if([long]$ready[0].summary.first_valid_tick_msc -ne [long]$ready[1].summary.first_valid_tick_msc){throw 'Modes did not share identical initial quote time'}
$reports=@(Get-ChildItem -LiteralPath $job.runtime -File|Where-Object{$_.Name -like ($state.tag+'*') -and $_.Extension -in @('.htm','.html','.xml','.png','.gif')})
# MT5 can omit an economic report when no orders were sent. Completion and
# quote-stream proofs above are required; a zero-trade report is not an error.
$manifest=@();$warnings=@();$dest=Join-Path $state.output 'source';$nativeDest=Join-Path $state.output 'native'
New-Item -ItemType Directory -Path $dest,$nativeDest -Force|Out-Null
foreach($file in $sources){
 $target=Join-Path $dest $file.Name
 if(Test-Path -LiteralPath $target){if((Hash $target) -ne (Hash $file.FullName)){throw ('Collected source changed '+$file.Name)}}else{Copy-Item -LiteralPath $file.FullName -Destination $target}
 $manifest+=[pscustomobject]@{kind='original';source=$file.FullName;file=$target;source_sha256=(Hash $file.FullName);sha256=(Hash $target);size=$file.Length}
}
foreach($file in $reports){
 $target=Join-Path $nativeDest $file.Name;$kind='original'
 if($file.Extension -in @('.xml','.htm','.html')){
  $value=Redact ([IO.File]::ReadAllText($file.FullName)) $privateLogin
  $value=[regex]::Replace($value,'(?i)(encoding\s*=\s*["''])utf-16','$1utf-8');$value=[regex]::Replace($value,'(?i)(charset\s*=\s*["'']?)utf-16','$1utf-8')
  if(Test-Path -LiteralPath $target){if([IO.File]::ReadAllText($target) -ne $value){throw 'Collected native report changed'}}else{[IO.File]::WriteAllText($target,$value,[Text.UTF8Encoding]::new($false))};$kind='account_redacted_utf8'
 }else{if(Test-Path -LiteralPath $target){if((Hash $target) -ne (Hash $file.FullName)){throw 'Collected native image changed'}}else{Copy-Item -LiteralPath $file.FullName -Destination $target}}
 $manifest+=[pscustomobject]@{kind=$kind;source=$file.FullName;file=$target;source_sha256=(Hash $file.FullName);sha256=(Hash $target);size=(Get-Item -LiteralPath $target).Length}
}
$logsMeta=@();$index=0
foreach($file in $logs){
 $index++;$value=Redact ([IO.File]::ReadAllText($file.FullName)) $privateLogin;$target=Join-Path $nativeDest ('journal_{0:00}.log' -f $index)
 if(Test-Path -LiteralPath $target){if([IO.File]::ReadAllText($target) -ne $value){throw 'Collected diagnostic journal changed'}}else{[IO.File]::WriteAllText($target,$value,[Text.UTF8Encoding]::new($false))}
 $logsMeta+=[pscustomobject]@{source=$file.FullName;sha256=(Hash $file.FullName)}
 $manifest+=[pscustomobject]@{kind='account_redacted_utf8';source=$file.FullName;file=$target;source_sha256=(Hash $file.FullName);sha256=(Hash $target);size=(Get-Item -LiteralPath $target).Length}
 foreach($line in $value -split '\r?\n'){if($line -match '(?i)(no real ticks|real ticks absent|ticks?.{0,35}(missing|not found|generated)|generat.{0,25}ticks?|mismatch|unmatched|not enough|history.{0,25}(error|fail)|warning)'){$warnings+=[pscustomobject]@{status='REQUIRES_POST_RUN_AUDIT';journal_line=$line}}}
}
foreach($item in $ready){
 if([int]$item.summary.profit_calc_failures -gt 0 -or [int]$item.summary.invalid_quote_ticks -gt 0 -or [int]$item.summary.nonmonotonic_ticks -gt 0 -or [int]$item.summary.target_unplaceable -gt 0 -or [int]$item.summary.active_censored -gt 0 -or [int]$item.summary.unstarted_censored -gt 0){$warnings+=[pscustomobject]@{mode=$item.mode;status='OBSERVER_REQUIRES_POST_RUN_AUDIT';summary=$item.summary}}
}
$completion=[ordered]@{native_completed=$true;date_from=$state.date_from;date_to=$state.date_to;optimization=0;orders_sent_declared=0;affirmative_broker_entry_log_markers=0;reward_ratio_checks=54;wave1_target_checks=59;helper_failures=0;expected_tick_count=$state.expected_observed_ticks;modes=$ready;native_report_files=$reports.Count;scope='FIXED347_OBSERVED_QUOTE_PATH_ONLY_NOT_NATIVE_ORDER_PNL';costs='historical cost proxy; changed exit swap/fee not reestimated';baseline_limit='Known RR1 quote-versus-native residuals around reopening require analysis; lag0 is not execution proof';real_tick_purity='NOT_CERTIFIED_REQUIRES_DATA_AUDIT'}
SaveJson $logsMeta (Join-Path $state.output 'native_log_manifest.json');SaveJson $manifest (Join-Path $state.output 'result_manifest.json');SaveJson $completion (Join-Path $state.output 'native_completion.json');SaveJson @($warnings) (Join-Path $state.output 'data_quality_warnings.json')
$state.status='RESULTS_COLLECTED';$state.native_performance='DIAGNOSTIC_COLLECTED_ANALYSIS_PENDING'
SaveJson $state (Join-Path $state.output 'status.json');SaveJson $state $latest
Write-Output ('RESULTS_COLLECTED '+$state.batch+' RR1/W1 paired diagnostic,347 denominator each; no orders/rerun or performance analysis')
