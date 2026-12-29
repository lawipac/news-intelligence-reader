$ErrorActionPreference='Stop'
& "$PSScriptRoot/build.ps1"
python "$PSScriptRoot/release.py"
if ($LASTEXITCODE) { throw 'Packaging failed' }
