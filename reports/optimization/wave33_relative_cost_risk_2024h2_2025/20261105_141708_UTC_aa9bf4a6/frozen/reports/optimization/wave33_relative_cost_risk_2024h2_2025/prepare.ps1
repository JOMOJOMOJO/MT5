[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
python (Join-Path $PSScriptRoot '../../../tools/wave33_relative_risk/prepare.py')
if($LASTEXITCODE -ne 0){throw 'Relative-risk preparation failed; no terminal launched'}
