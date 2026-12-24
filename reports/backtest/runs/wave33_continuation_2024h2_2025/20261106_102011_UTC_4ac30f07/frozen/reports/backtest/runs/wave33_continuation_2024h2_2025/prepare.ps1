[CmdletBinding()]
param(
 [string]$CohortManifest='reports/qa/w33_continuation_20261106/cohort_manifest.json',
 [string]$QaManifest='reports/qa/w33_continuation_20261106/deployment.json'
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$repoRoot=(Resolve-Path (Join-Path $PSScriptRoot '../../../..')).Path
Push-Location $repoRoot
try{
 python (Join-Path $repoRoot 'tools/wave33_continuation/prepare.py') --cohort-manifest $CohortManifest --qa-manifest $QaManifest
 if($LASTEXITCODE -ne 0){throw 'Continuation preparation gate failed; no terminal launched'}
}finally{Pop-Location}
