# Browser reader

## Any current desktop browser

Open **http://tts.local:8000** or the IPv4 URL printed by the installer. This page runs directly on the Pi. Paste your access key, choose **Connect**, type or paste text and press **Read**. Press Ctrl+Enter to read or pause and Esc to stop. Long text is split into parts, with the next one prepared during playback. Keep the tab open.

## Add a right-click action in Chrome or Edge

1. Keep the extracted `clients/browser` folder on your computer. Open `chrome://extensions` or `edge://extensions`, enable **Developer mode**, select **Load unpacked** and choose that folder (the one containing `manifest.json`). Managed devices may prohibit this. The standard web page and native clients work independently.
2. Click the LanReader extension icon. Enter the Pi's address, then its key. Choose **Remember on this device** to keep the key after closing the reader. Click **Connect** and grant access to that server when prompted. If you change the address, enter the key again.
3. Select a passage on a page, right-click and choose **Read with LanReader**. If the browser blocks autoplay, press **Play** in the reader window. A new selection replaces the previous reading. Close the window to stop playback.
4. To remove the extension, choose **Remove** in the browser's extensions manager.

The extension uses the browser's selection menu. It has no page scripts or clipboard permission. It requests network access to your chosen host at setup, covering all ports on that host for the chosen scheme. A selection passes through extension session memory until the player picks it up. The key is stored as plain text in session storage, or in local browser storage if you opt in. Reconnect with **Remember** unchecked to remove the saved key. The server page and the extension have separate storage. Use a trusted LAN only. HTTP sends text, key and audio unencrypted.
