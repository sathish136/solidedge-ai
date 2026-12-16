# WTT Claude Code setup - run in this folder:  powershell -ExecutionPolicy Bypass -File .\setup.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

# 1. Claude Code on PATH
$bin = Join-Path $HOME ".local\bin"
if (-not (($env:Path -split ";") -contains $bin)) { $env:Path += ";$bin" }
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if (-not (($userPath -split ";") -contains $bin)) {
    [Environment]::SetEnvironmentVariable("Path", "$userPath;$bin", "User")
    Write-Host "Added $bin to the user PATH"
}

# 2. Old layout from the first export (skills now live in plugins\wtt)
foreach ($old in ".claude\skills", "plugins\wtt-ro", "plugins\solidedge") {
    if (Test-Path $old) { Remove-Item $old -Recurse -Force; Write-Host "Removed old $old (copy kept in archive\)" }
}

# 3. Python check of the package
python plugins\wtt\wtt.py skills

# 4. Register the marketplace and install the plugin
if (Get-Command claude -ErrorAction SilentlyContinue) {
    claude plugin marketplace add $root
    claude plugin install wtt@wtt-local
    Write-Host "Installed plugin wtt. Start with:  claude   then check /skills and /mcp"
} else {
    Write-Host "claude not found - install Claude Code, then in Claude Code run:"
    Write-Host "  /plugin marketplace add $root"
    Write-Host "  /plugin install wtt@wtt-local"
}
