$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '../..')
if (git status --porcelain) { throw 'Commit reviewed changes before release' }
$version = (Get-Content deploy/VERSION -Raw).Trim()
$tag = "news-intelligence-reader:$version"
docker image inspect $tag *> $null
if ($LASTEXITCODE -eq 0) { throw 'Select a new release version' }
Push-Location backend
try {
    $env:READER_SKIP_DOTENV='1'
    uv run --frozen ruff check app tests
    if ($LASTEXITCODE) { throw 'Lint failed' }
    uv run --frozen pytest -q tests ../deploy/tests
    if ($LASTEXITCODE) { throw 'Tests failed' }
} finally { Pop-Location }
docker buildx build --platform linux/amd64 --load --build-arg "REVISION=$(git rev-parse HEAD)" --build-arg "VERSION=$version" -f deploy/Dockerfile -t $tag .
if ($LASTEXITCODE) { throw 'Docker build failed' }
