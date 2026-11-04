[CmdletBinding()]
param()
# Manual entry point only, after the human explicitly resumes the stopped task.
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
function Hash([string]$path){return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
function SaveJson($value,[string]$path){ConvertTo-Json -InputObject $value -Depth 20|Set-Content -LiteralPath $path -Encoding UTF8}
function Redact([string]$text,[string]$privateLogin){
 if($privateLogin){$text=$text.Replace($privateLogin,'[REDACTED_ACCOUNT]')}
 $text=[regex]::Replace($text,'(?im)(\b(?:login|account|password|investor|authorization)\s*[:=]\s*)[^\r\n]*','$1[REDACTED]')
 return $text
}
$latest=Join-Path $PSScriptRoot 'latest.json'
$state=Get-Content -LiteralPath $latest -Raw -Encoding UTF8|ConvertFrom-Json
if($state.status -notin @('LAUNCHED_AWAIT_USER_RESUME','RESULTS_COLLECTED')){throw 'Unexpected state; never start or rerun from collection'}
$common=Join-Path $env:APPDATA 'MetaQuotes/Terminal/Common/Files'
$manifest=@();$checks=@();$warnings=@();$ready=@()
foreach($arm in $state.arms){
 $stillRunning=@(Get-Process -Name terminal64 -ErrorAction SilentlyContinue|Where-Object{$_.Path -eq (Join-Path $arm.runtime 'terminal64.exe')})
 if($stillRunning.Count){throw ('Terminal still running; no collection or polling '+$arm.id)}
 $logRoot=Join-Path $arm.runtime ('Tester/Agent-127.0.0.1-'+$arm.port+'/logs')
 $logs=@(Get-ChildItem -LiteralPath $logRoot -Filter '*.log' -File|Sort-Object Name)
 if(!$logs.Count){throw ('Dedicated native agent logs absent '+$arm.id)}
 $text=(@($logs|ForEach-Object{Get-Content -LiteralPath $_.FullName -Raw}) -join "`r`n")
 if($text -notmatch 'Test passed in' -or $text -notmatch '2025\.01\.01\s+00:00.*2026\.01\.01\s+00:00' -or $text -notmatch '2025\.12\.31'){throw ('Full-year native completion not verified '+$arm.id)}
 if($text -notmatch 'H1_WAIT_TEST_SUMMARY checks=63 failures=0'){throw ('Inherited H1 wait self-tests not verified '+$arm.id)}
 if($text -notmatch 'OPPOSITE_CONFLICT_TEST_SUMMARY checks=[1-9]\d* failures=0'){throw ('Confirmed opposite conflict self-tests not verified '+$arm.id)}
 foreach($marker in @('HTF_HUMAN_TEST_RESULT','HTF_CHANNEL_SELECTION_TEST_RESULT','HTF_SNAPSHOT_TIMING_TEST_RESULT','HTF_BREAKOUT_TEST_SUMMARY','HTF_CORE_TEST_RESULT')){
  if($text -notmatch ($marker+' checks=\d+ failures=0')){throw ('Inherited OnInit test summary missing '+$marker+' '+$arm.id)}
 }
 if($text -match '(INIT_[A-Z_]*FAILED|OPPOSITE_CONFLICT_TEST_FAIL\s|H1_WAIT_TEST_FAIL\s|(?:HTF_[A-Z_]+_TEST_(?:RESULT|SUMMARY)|H1_WAIT_TEST_SUMMARY|OPPOSITE_CONFLICT_TEST_SUMMARY) checks=\d+ failures=[1-9])'){throw ('Native self-test/init failure '+$arm.id)}
 $private=[IO.File]::ReadAllText($arm.ini)
 $privateLogin=[regex]::Match($private,'(?m)^Login=(\d+)\s*$').Groups[1].Value
 $sourceCsv=@(Get-ChildItem -LiteralPath $common -Filter ($arm.tag+'*.csv') -File)
 $requiredSuffix=@('_config.csv','_events.csv','_upper_bars.csv','_lower_bars.csv','_chop.csv','_context.csv','_htf_structure.csv','_htf_source_points.csv','_h1_breakout_wait.csv','_h1efficiency_policy_tests.csv')
 foreach($suffix in $requiredSuffix){if(($arm.tag+$suffix) -notin @($sourceCsv.Name)){throw ('Required source CSV missing '+$suffix+' '+$arm.id)}}
 $selfTest=Get-Content -LiteralPath (Join-Path $common ($arm.tag+'_h1efficiency_policy_tests.csv')) -Raw -Encoding UTF8
 if($selfTest -notmatch 'SUMMARY;PASS;\d+;0'){throw ('Inherited H1 efficiency self-test CSV failed '+$arm.id)}
 $tail=@(Get-Content -LiteralPath (Join-Path $common ($arm.tag+'_lower_bars.csv')) -Tail 3)
 if(($tail -join "`n") -notmatch '2025\.12\.31'){throw ('Lower-bar stream did not reach final 2025 session '+$arm.id)}
 $reports=@(Get-ChildItem -LiteralPath $arm.runtime -File|Where-Object{$_.Name -like ($arm.tag+'*') -and $_.Extension -in @('.htm','.html','.png','.gif')})
 if(!@($reports|Where-Object Extension -in @('.htm','.html')).Count){throw ('Native HTML report absent '+$arm.id)}
 $ready+=[pscustomobject]@{arm=$arm;log_text=$text;logs=$logs;private_login=$privateLogin;sources=$sourceCsv;reports=$reports}
}
# Both arms must pass completion checks before copying either evidence set.
foreach($item in $ready){
 $arm=$item.arm;$dest=Join-Path $arm.output 'source'
 New-Item -ItemType Directory -Path $dest -Force|Out-Null
 foreach($file in @($item.sources)+@($item.reports)){
  $target=Join-Path $dest $file.Name;$kind='original'
  if($file.Extension -in @('.htm','.html')){
   $redacted=Redact ([IO.File]::ReadAllText($file.FullName)) $item.private_login
   $redacted=[regex]::Replace($redacted,'(?i)(charset\s*=\s*["'']?)utf-16','$1utf-8')
   if(Test-Path -LiteralPath $target){if([IO.File]::ReadAllText($target) -ne $redacted){throw ('Collected report changed '+$file.Name)}}else{[IO.File]::WriteAllText($target,$redacted,[Text.UTF8Encoding]::new($false))}
   $kind='account_redacted_utf8'
  }else{
   if(Test-Path -LiteralPath $target){if((Hash $target) -ne (Hash $file.FullName)){throw ('Collected evidence changed '+$file.Name)}}else{Copy-Item -LiteralPath $file.FullName -Destination $target}
  }
  $manifest+=[pscustomobject]@{arm=$arm.id;kind=$kind;source=$file.FullName;file=$target;source_sha256=(Hash $file.FullName);size=(Get-Item -LiteralPath $target).Length;sha256=(Hash $target)}
 }
 $text=Redact $item.log_text $item.private_login
 $journal=Join-Path $dest 'agent_journal.log'
 if(Test-Path -LiteralPath $journal){if([IO.File]::ReadAllText($journal) -ne $text){throw ('Collected journal changed '+$arm.id)}}else{[IO.File]::WriteAllText($journal,$text,[Text.UTF8Encoding]::new($false))}
 $manifest+=[pscustomobject]@{arm=$arm.id;kind='account_redacted_utf8';source=($item.logs.FullName -join '|');file=$journal;source_sha256='MULTIPLE_SEE_COMPLETION';size=(Get-Item -LiteralPath $journal).Length;sha256=(Hash $journal)}
 foreach($line in $text -split '\r?\n'){
  if($line -match '(?i)(no real ticks|real ticks absent|ticks?.{0,35}(missing|not found|generated)|generat.{0,25}ticks?|mismatch|unmatched|not enough|history.{0,25}(error|fail)|warning)'){
   $warnings+=[pscustomobject]@{arm=$arm.id;status='REQUIRES_POST_RUN_AUDIT';journal_line=$line}
  }
 }
 $checks+=[pscustomobject]@{arm=$arm.id;native_completed=$true;date_from='2025.01.01';date_to='2026.01.01';lower_bars_reach='2025.12.31';h1_wait_checks=63;h1_wait_failures=0;opposite_conflict_self_tests='PASS_SEE_JOURNAL';inherited_summary_failures=0;requested_model=4;real_tick_purity='NOT_CERTIFIED_REQUIRES_HISTORY_AND_EQUAL_BAR_AUDIT';source_logs=@($item.logs|ForEach-Object{[pscustomobject]@{file=$_.Name;sha256=(Hash $_.FullName)}})}
 $arm.native_status='COMPLETED_RESULTS_COLLECTED'
}
SaveJson $manifest (Join-Path $state.output 'result_manifest.json')
SaveJson $checks (Join-Path $state.output 'native_completion.json')
SaveJson @($warnings) (Join-Path $state.output 'data_quality_warnings.json')
$state.status='RESULTS_COLLECTED';$state.native_performance='COLLECTED_ANALYSIS_PENDING'
SaveJson $state (Join-Path $state.output 'status.json');SaveJson $state $latest
Write-Output ('RESULTS_COLLECTED '+$state.batch+' artifacts='+$manifest.Count+'; warnings preserved; no tester started or performance analysis performed')
