<#
  Sets up mlabesss Computer Use: a private Python environment in this folder, and a link to it
  in the skills folders of Claude Code and Codex. Needs no admin rights.

    .\install.ps1               set up, and link for every agent found on this PC
    .\install.ps1 -NoLink       only set up; use the tool from the command line
    .\install.ps1 -Uninstall    remove the links and the environment again
#>
param([switch]$NoLink, [switch]$Uninstall, [string]$HomeDir = $env:USERPROFILE)
$ErrorActionPreference = 'Stop'
$name = 'mlabesss-computer-use'
$venv = Join-Path $PSScriptRoot '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
$agents = @{ 'Claude Code' = '.claude'; 'Codex' = '.codex' }

if ($Uninstall) {
    foreach ($a in $agents.GetEnumerator()) {
        $link = Join-Path $HomeDir "$($a.Value)\skills\$name"
        $item = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
        # only ever remove our own link, never a real folder
        if ($item -and $item.LinkType -eq 'Junction' -and @($item.Target)[0].TrimEnd('\') -eq $PSScriptRoot.TrimEnd('\')) {
            $item.Delete(); Write-Host "Removed from $($a.Key)"
        }
    }
    if (Test-Path -LiteralPath $venv) { Remove-Item -LiteralPath $venv -Recurse -Force -Confirm:$false; Write-Host 'Removed the Python environment' }
    Write-Host 'Done. You can delete this folder now.'
    return
}

if (-not (Test-Path -LiteralPath $python)) {
    $found = $null
    foreach ($c in @(@('py', '-3'), @('python'))) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $rest = @($c | Select-Object -Skip 1)
        & $c[0] @rest -c "import struct, sys; sys.exit(not (sys.version_info >= (3, 11) and struct.calcsize('P') == 8))"
        if ($LASTEXITCODE -eq 0) { $found = $c; break }
    }
    if (-not $found) { throw 'Python 3.11 or newer (64 bit) is needed: https://www.python.org/downloads/windows/' }
    Write-Host 'Creating the Python environment...'
    $rest = @($found | Select-Object -Skip 1)
    & $found[0] @rest -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'Python could not create the environment' }
}
Write-Host 'Installing frida and Pillow (checked against their official hashes)...'
& $python -m pip install --disable-pip-version-check --quiet --only-binary :all: --require-hashes -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'pip could not install the packages' }
& $python (Join-Path $PSScriptRoot "$name.py") check
if ($LASTEXITCODE -ne 0) { throw 'The check failed' }

if (-not $NoLink) {
    $linked = 0
    foreach ($a in $agents.GetEnumerator()) {
        $base = Join-Path $HomeDir $a.Value
        if (-not (Test-Path -LiteralPath $base)) { continue }
        $link = Join-Path $base "skills\$name"
        if (Test-Path -LiteralPath $link) { Write-Host "$($a.Key): $link already exists, left as it is"; $linked++; continue }
        New-Item -ItemType Directory -Force -Path (Join-Path $base 'skills') | Out-Null
        New-Item -ItemType Junction -Path $link -Target $PSScriptRoot | Out-Null
        Write-Host "$($a.Key): linked"; $linked++
    }
    if (-not $linked) { Write-Host 'Neither Claude Code nor Codex found. The tool still works from the command line.' }
}
Write-Host 'Ready. Start a new chat and ask your agent to do something in an app.'
