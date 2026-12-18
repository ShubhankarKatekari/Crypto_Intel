$ErrorActionPreference = 'Stop'
$destination = Join-Path $env:TEMP ("AtlasRepo_" + [guid]::NewGuid())
function Invoke-AtlasGit {
    & git @args
    if ($LASTEXITCODE -ne 0) { throw "Git failed. Upload stopped." }
}
Invoke-AtlasGit clone --branch main --single-branch https://github.com/ShubhankarKatekari/Crypto_Intel.git $destination
Push-Location $destination
try {
    $base = Invoke-AtlasGit rev-parse HEAD
    if ($base -notlike '24abbba*') { throw "Unexpected revision $base. No files pushed. This update expects the original Atlas commit 24abbba." }
    foreach ($item in (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'release-files.txt'))) {
        $src = Join-Path $PSScriptRoot $item
        $dst = Join-Path $destination $item
        [void][System.IO.Directory]::CreateDirectory([System.IO.Path]::GetDirectoryName($dst))
        Copy-Item -LiteralPath $src -Destination $dst -Force
        Invoke-AtlasGit add -- $item
    }
    Invoke-AtlasGit -c 'user.name=Shubhankar Katekari' -c 'user.email=ShubhankarKatekari@users.noreply.github.com' commit -m 'Atlas 4.0 Studio - interactive charting, evidence, coverage and paper exits'
    Invoke-AtlasGit push origin HEAD:main
    Write-Host 'GitHub updated. Check the latest deploy in Render.' -ForegroundColor Green
    Start-Process 'https://dashboard.render.com'
} finally {
    Pop-Location
}
