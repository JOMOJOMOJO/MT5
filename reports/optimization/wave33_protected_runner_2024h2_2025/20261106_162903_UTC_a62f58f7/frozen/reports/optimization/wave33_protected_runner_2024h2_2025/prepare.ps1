[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$repoRoot=(Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
python (Join-Path $repoRoot 'tools/wave33_protected_runner/prepare.py')
if($LASTEXITCODE -ne 0){throw 'Protected-runner preparation failed; no terminal launched'}
