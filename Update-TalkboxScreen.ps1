#requires -Version 5.1
<#
.SYNOPSIS
Add the 3.5-inch MPI3501 (Treedix, LCD35-show type) touchscreen to a running Talkbox over SSH.
.DESCRIPTION
Updates the box in place. No reflash. The device key and pairing are kept.
.EXAMPLE
.\Update-TalkboxScreen.ps1
.EXAMPLE
.\Update-TalkboxScreen.ps1 -Target reader@192.168.1.48 -Rotate 270
.EXAMPLE
.\Update-TalkboxScreen.ps1 -Action check
.EXAMPLE
.\Update-TalkboxScreen.ps1 -Action rollback
#>
[CmdletBinding()]
param(
    [ValidateSet('install','check','rollback')][string]$Action = 'install',
    [ValidatePattern('^[A-Za-z_][A-Za-z0-9_-]*@[A-Za-z0-9][A-Za-z0-9.-]*$')][string]$Target = 'reader@tts.local',
    [string]$Key = (Join-Path (Join-Path $HOME '.ssh') 'talkbox_cm4'),
    [ValidateSet(90, 270)][int]$Rotate = 90
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$options = @()
if (Test-Path -LiteralPath $Key) { $options = @('-i', $Key, '-o', 'IdentitiesOnly=yes') }
$files = @('panel/mpi3501/update.py', 'panel/mpi3501/talkbox-mpi3501.dts',
           'panel/mpi3501/70-talkbox-touch.rules', 'image/first_screen.py', 'panel/dashboard.py',
           'image/talkbox-screen.service') | ForEach-Object { Join-Path $PSScriptRoot $_ }
foreach ($file in $files) { if (!(Test-Path -LiteralPath $file)) { throw "Missing $file" } }

function Invoke-Box([string]$Command, [switch]$Terminal) {
    $tty = @()
    if ($Terminal) { $tty = @('-t') }
    & ssh @options @tty $Target $Command
    if ($LASTEXITCODE -ne 0) { throw "Stopped. The command on $Target returned $LASTEXITCODE. See the message above." }
}

Invoke-Box 'mkdir -p talkbox-screen-update'
& scp @options @files "${Target}:talkbox-screen-update/"
if ($LASTEXITCODE -ne 0) { throw 'Upload failed. Nothing was installed.' }
$arguments = $Action
if ($Action -eq 'install') { $arguments += " --rotate $Rotate" }
Invoke-Box "sudo python3 -B talkbox-screen-update/update.py $arguments" -Terminal
if ($Action -ne 'check') {
    Write-Host "Reboot when ready:  ssh -i `"$Key`" $Target sudo reboot"
    if ($Action -eq 'install') { Write-Host 'Two minutes later:  .\Update-TalkboxScreen.ps1 -Action check' }
}
