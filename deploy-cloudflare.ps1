$ErrorActionPreference = "Stop"

$requiredCommands = @("py", "uv", "npx")
foreach ($commandName in $requiredCommands) {
    if (-not (Get-Command $commandName -ErrorAction SilentlyContinue)) {
        throw "Required command '$commandName' was not found. Install Python, uv, and Node.js."
    }
}

$root = $PSScriptRoot
$cloudflareDirectory = Join-Path $root "cloudflare"

& py (Join-Path $root "deployment_check.py") --target cloudflare
if ($LASTEXITCODE -ne 0) {
    throw "Cloudflare deployment configuration check failed."
}

Push-Location $cloudflareDirectory
try {
    & npx wrangler whoami
    if ($LASTEXITCODE -ne 0) {
        throw "Cloudflare authentication check failed. Run 'npx wrangler login' and retry."
    }

    & uv sync
    if ($LASTEXITCODE -ne 0) {
        throw "Cloudflare dependencies could not be synchronized."
    }

    & npx wrangler d1 migrations apply school-timetable-generator --remote
    if ($LASTEXITCODE -ne 0) {
        throw "Applying Cloudflare D1 migrations failed."
    }

    & uv run pywrangler deploy
    if ($LASTEXITCODE -ne 0) {
        throw "Cloudflare Worker deployment failed."
    }
}
finally {
    Pop-Location
}

Write-Host "Frontend and API deployed together as a Cloudflare Worker."
