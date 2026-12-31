@echo off
setlocal
pushd "%~dp0" || exit /b 1
echo LanReader - install on a Raspberry Pi with SSH enabled
echo Enter the username you set in Raspberry Pi Imager and the Pi hostname or IPv4.
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $target=Read-Host 'Pi login, e.g. alex@tts.local'; if ($target -cnotmatch '^[A-Za-z_][A-Za-z0-9_-]*@[A-Za-z0-9][A-Za-z0-9.-]*$') {throw 'Use username@hostname or username@IPv4'}; $tmp=[IO.Path]::GetTempFileName(); try { tar.exe -czf $tmp server panel install.sh uninstall.sh; if($LASTEXITCODE){throw 'Packaging failed'}; scp.exe $tmp ($target+':LanReader-setup.tar.gz'); if($LASTEXITCODE){throw 'Upload failed'}; ssh.exe -t $target 'mkdir -p LanReader-setup && tar xzf LanReader-setup.tar.gz -C LanReader-setup && cd LanReader-setup && sudo bash install.sh'; exit $LASTEXITCODE } finally { Remove-Item -LiteralPath $tmp }"
if errorlevel 1 echo Setup failed. See the messages above and README.md.
popd
pause
