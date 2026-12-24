[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$repoRoot=(Resolve-Path (Join-Path $PSScriptRoot '../../../..')).Path
python (Join-Path $repoRoot 'tools/wave33_continuation/collect.py')
if($LASTEXITCODE -ne 0){throw 'Continuation collection gate failed; retain original data and inspect before acceptance'}
