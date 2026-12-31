# LanReader for Windows

## Start listening

1. On Windows 10 or 11 with .NET Framework 4.8 or later, run `build.cmd` in this directory. Open the resulting `LanReader.exe`. The app runs as your normal user. The EXE is unsigned, so Windows may flag an unknown publisher. If your security policy blocks it, use the Pi's web page or ask your administrator to review the supplied source.
2. Check the server address. The default is `http://tts.local:8000`. If Windows cannot find the hostname, use the Pi's IPv4 address with the same port. Changing the address clears the key.
3. Paste the API key printed by the installer. On the Pi, `sudo lanreaderctl key` shows it again. Select **Save settings**.
4. Type a sentence, then choose **Read text** or press **Ctrl + Enter**. You should hear it on the PC's default audio device. Try **Pause**, **Resume** and **Stop**.
5. Close the window to keep LanReader running in the system tray. Select a sentence on a web page and press **Ctrl + Alt + R**. Double-click the tray icon to reopen the window. Right-click it and choose **Quit** to exit.

## Shortcuts

| Shortcut | Action |
| --- | --- |
| Ctrl + Alt + R | Read selected text in a supported app |
| Ctrl + Alt + C | Read the current text clipboard |
| Ctrl + Alt + Space | Pause or resume |
| Ctrl + Alt + S | Stop and cancel pending downloads |
| Ctrl + Enter | Read the text box when LanReader has focus |
| Escape | Stop when LanReader has focus |

New readings replace the current one. LanReader requests one short WAV at a time and prepares the next part during playback. The Pi may finish a request that was already sent when you stopped. Speed changes apply on the next reading. Save settings again to keep your preferred speed. Each reading accepts up to 100,000 UTF-16 code units.

**Selection support** depends on Windows UI Automation. If it cannot find a selection in Chrome, Edge, Firefox, Brave, Vivaldi or Opera, LanReader tries Ctrl + C while that browser is in front. This can replace your clipboard and enter clipboard history. Keep the browser focused until reading starts. If selection fails, copy text yourself and press Ctrl + Alt + C. Other apps use accessibility selection only. Hotkey conflicts appear at the bottom of the LanReader window.

## Privacy and removal

Only use the default HTTP connection on a trusted private LAN. The key and text travel unencrypted over HTTP. Use a trusted HTTPS reverse proxy for encryption. The app skips system proxies and refuses redirects. It sends text only when you ask. It keeps text and audio in memory and saves settings with Windows user-account encryption in `%LOCALAPPDATA%\LanReader\settings.dat`. Avoid sending passwords or other secrets.

For optional startup at sign-in, press Win + R, run `shell:startup` and add a shortcut to the EXE there. Append ` --tray` after the quoted program path in the shortcut target to start hidden after configuration.

To remove the app, choose **Quit** in the tray menu, then delete the EXE, its startup shortcut if present and the settings file.

## Rebuild

Close the app via **Quit**. Run `build.cmd` in this extracted directory on Windows. It uses the .NET Framework compiler and the included icon and C# source. If necessary, install the [Microsoft .NET Framework 4.8 Developer Pack](https://dotnet.microsoft.com/en-us/download/dotnet-framework/net48).

The C# request code was tested with the real Piper API under Mono. Windows hotkeys, Windows credential protection, sound hardware and the Windows build script still need verification on a Windows PC.
