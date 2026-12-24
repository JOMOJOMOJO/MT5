[CmdletBinding()]
param([switch]$Execute)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$repo=(Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
python (Join-Path $repo 'tools/wave33_nested_entry/prepare.py') --verify
if($LASTEXITCODE -ne 0){throw 'Frozen inputs or data differ from preparation'}
$latest=Join-Path $PSScriptRoot 'latest.json'
$state=Get-Content -LiteralPath $latest -Raw -Encoding UTF8 | ConvertFrom-Json
$running=Get-Process -Name terminal64,metatester64 -ErrorAction SilentlyContinue
$listeners=Get-NetTCPConnection -State Listen
foreach($job in $state.jobs){
    if(@($running | Where-Object {$_.Path -and $_.Path.StartsWith($job.runtime+'\',[StringComparison]::OrdinalIgnoreCase)}).Count){
        throw "Prepared runtime is already active: $($job.id)"
    }
    if(@($listeners | Where-Object {$_.LocalPort -in ([int]$job.port)..([int]$job.port+5)}).Count){
        throw "Tester ports are already in use: $($job.id)"
    }
}
if(!$Execute){Write-Output 'READY two windows and four native passes'; return}

foreach($job in $state.jobs){
    try {
        $child=Start-Process -FilePath (Join-Path $job.runtime 'terminal64.exe') -ArgumentList '/portable',('/config:"'+$job.ini+'"') -WindowStyle Hidden -PassThru
        $job | Add-Member -NotePropertyName process_id -NotePropertyValue $child.Id
        $job.status='LAUNCHED_AWAIT_USER_RESUME'
        $state.status='LAUNCHED_AWAIT_USER_RESUME'
    } catch {
        $job.status='LAUNCH_FAILED'
        $state.status='PARTIALLY_LAUNCHED_AWAIT_USER_RESUME'
    }
    $body=$state | ConvertTo-Json -Depth 18
    $body | Set-Content -LiteralPath (Join-Path $state.output 'status.json') -Encoding UTF8
    $body | Set-Content -LiteralPath $latest -Encoding UTF8
    if($job.status -eq 'LAUNCH_FAILED'){Write-Output "LAUNCH_FAILED $($job.id)"; return}
}
Write-Output "LAUNCHED $($state.batch) windows=2025,2024H2 passes=4"
