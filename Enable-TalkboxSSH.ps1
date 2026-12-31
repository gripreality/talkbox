#requires -Version 5.1
<#
.SYNOPSIS
Enable key-only SSH on a freshly flashed Talkbox v1.1.0 standard or SPI35 disk.
.DESCRIPTION
Run on your PC while bootfs is mounted, BEFORE the Pi boots normally.
Keep the private key under your own Windows account. The reader account has
passwordless sudo. This changes only the boot partition's cloud-init seed.
.EXAMPLE
.\Enable-TalkboxSSH.ps1 -WhatIf
.EXAMPLE
.\Enable-TalkboxSSH.ps1
.EXAMPLE
.\Enable-TalkboxSSH.ps1 -BootPath E:\
#>
[CmdletBinding(SupportsShouldProcess)]
param([string]$BootPath)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$encoding = [Text.UTF8Encoding]::new($false, $true)

function Test-TalkboxBoot([string]$Root) {
    foreach ($name in 'config.txt','cmdline.txt','meta-data','user-data') {
        $path = [IO.Path]::Combine($Root, $name)
        if (![IO.File]::Exists($path)) { return $false }
        $item = [IO.FileInfo]::new($path)
        if ($item.Length -gt 65536 -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            return $false
        }
    }
    $meta = [IO.File]::ReadAllText([IO.Path]::Combine($Root,'meta-data')).Trim()
    $cmd = [IO.File]::ReadAllText([IO.Path]::Combine($Root,'cmdline.txt'))
    return ($meta -ceq 'instance-id: talkbox-v11' -and ($cmd -split '\s+') -ccontains 'ds=nocloud;i=talkbox-v11')
}

function Find-TalkboxBoot {
    foreach ($disk in [IO.DriveInfo]::GetDrives()) {
        if ($disk.DriveType -notin 'Removable','Fixed') { continue }
        try {
            if ($disk.IsReady -and $disk.VolumeLabel -eq 'bootfs' -and (Test-TalkboxBoot $disk.Name)) {
                $disk.Name
            }
        } catch [System.IO.IOException] { continue }
          catch [System.UnauthorizedAccessException] { continue }
    }
}

function Get-TalkboxSeed([string]$Public) {
    $lines = @(
        '#cloud-config'
        'hostname: tts'
        'manage_etc_hosts: true'
        'package_update: false'
        'package_upgrade: false'
        'ssh_pwauth: false'
        'user:'
        '  name: reader'
        '  shell: /bin/bash'
        '  lock_passwd: true'
        '  sudo: "ALL=(ALL) NOPASSWD:ALL"'
        '  ssh_authorized_keys:'
        ('    - "' + $Public + '"')
        'runcmd:'
        '  - [systemctl, enable, --now, ssh]'
    )
    return ($lines -join "`n") + "`n"
}

function Read-TalkboxKey([string]$Line) {
    # Strip comments. Never interpolate arbitrary text into cloud-config.
    if ($Line -cnotmatch '^ssh-ed25519 (AAAAC3NzaC1lZDI1NTE5AAAAI[A-Za-z0-9+/]{43})(?:\s.*)?$') {
        throw 'Expected an OpenSSH Ed25519 public key. No boot files were changed.'
    }
    return 'ssh-ed25519 ' + $Matches[1] + ' talkbox-windows'
}

if ($BootPath) {
    if ($BootPath -match '^[a-z]:$') { $BootPath += '\' }
    $root = (Get-Item -LiteralPath $BootPath).FullName
} else {
    $found = @(Find-TalkboxBoot)
    if (!$found.Count) { throw 'No Talkbox bootfs found. Keep BOOT on, reconnect and run rpiboot again. Assign bootfs a drive letter if needed.' }
    if ($found.Count -gt 1) { throw "Multiple Talkbox drives ($($found -join ', ')). Specify -BootPath E:\ with the correct letter." }
    $root = $found[0]
}
if (!(Test-TalkboxBoot $root)) { throw 'Expected a Talkbox v1.1.0 boot partition. Check the drive letter.' }
foreach ($flag in 'TALKBOX.TXT','TALKBOX-OFF.TXT') {
    if (Test-Path -LiteralPath (Join-Path $root $flag)) {
        throw "Found $flag. Use a fresh disk before first boot without the automatic power-off flag."
    }
}
$target = Join-Path $root 'user-data'
$backup = Join-Path $root 'user-data.before-ssh'
$original = [IO.File]::ReadAllText($target, $encoding)
$fresh = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -eq '37b50efe6cbfae1c2f8ba7cd7ef94c94f8261ca5d940bc989b1b12d56dae366e'
$keyDir = Join-Path $HOME '.ssh'
$key = Join-Path $keyDir 'talkbox_cm4'
$pub = "$key.pub"
if (!$fresh) {
    if (![IO.File]::Exists($key) -or ![IO.File]::Exists($pub) -or
        $original -cne (Get-TalkboxSeed (Read-TalkboxKey ([IO.File]::ReadAllText($pub).Trim())))) {
        throw 'Custom or unfamiliar user-data found. Preserving your settings. Use the manual README instructions.'
    }
} elseif (Test-Path -LiteralPath $backup) {
    throw "Existing backup at $backup. Check it before continuing."
}
if ([IO.File]::Exists($key) -ne [IO.File]::Exists($pub)) {
    throw "Incomplete SSH key pair at $key. Restore the missing file. Existing keys were left alone."
}
$keygen = (Get-Command ssh-keygen -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1)
if (!$keygen) { throw 'Install OpenSSH Client in Windows Optional features, then reopen PowerShell.' }
if (!$PSCmdlet.ShouldProcess($target, "Create or verify $key and enable SSH for reader with sudo")) { return }

if (![IO.File]::Exists($key)) {
    [void][IO.Directory]::CreateDirectory($keyDir)
    Write-Host "Creating $key on this PC. Choose a passphrase when prompted."
    & $keygen.Source -t ed25519 -f $key -C talkbox-windows -q
    if ($LASTEXITCODE -ne 0) { throw 'SSH key generation failed. No boot files were changed.' }
    $public = Read-TalkboxKey ([IO.File]::ReadAllText($pub).Trim())
} else {
    Write-Host "Verifying the existing key at $key. Enter its passphrase if prompted."
    $derived = & $keygen.Source -y -f $key
    if ($LASTEXITCODE -ne 0) { throw 'Could not unlock the existing private key.' }
    $public = Read-TalkboxKey $derived
    if ($public -cne (Read-TalkboxKey ([IO.File]::ReadAllText($pub).Trim()))) {
        throw 'The existing public and private keys do not match. Nothing was changed.'
    }
}
$updated = Get-TalkboxSeed $public
if ($updated -ceq $original) {
    Write-Host 'Already configured for this key. No files changed.'
} else {
    if (!$fresh -or !(Test-TalkboxBoot $root) -or [IO.File]::ReadAllText($target,$encoding) -cne $original) {
        throw 'The target changed. Recheck the drive before retrying.'
    }
    $temp = Join-Path $root ([IO.Path]::GetRandomFileName())
    try {
        [IO.File]::WriteAllText($temp, $updated, $encoding)
        if ([IO.File]::ReadAllText($temp,$encoding) -cne $updated) { throw 'Staged file failed verification.' }
        # FAT supports same-directory renames. Move never overwrites an existing backup.
        [IO.File]::Move($target, $backup)
        try {
            [IO.File]::Move($temp, $target)
            if ([IO.File]::ReadAllText($target,$encoding) -cne $updated) { throw 'Read-back failed.' }
        } catch {
            if (![IO.File]::Exists($target)) { [IO.File]::Move($backup,$target) }
            throw "Write failed. Check $target and $backup before booting."
        }
    } finally {
        if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) }
    }
    Write-Host "Verified $target. Original saved at $backup."
}
Write-Host 'Safely eject bootfs. Disconnect power and USB, set BOOT to OFF, connect Ethernet and power up.'
Write-Host 'After first boot, run in PowerShell (replace tts.local with the DHCP address if needed):'
Write-Host 'ssh -o IdentitiesOnly=yes -i "$HOME\.ssh\talkbox_cm4" reader@tts.local'
Write-Host 'At the Pi prompt, retrieve the pending setup code with: sudo cat /etc/lanreader/setup'
