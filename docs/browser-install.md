# Connect a browser to Blood

[Open the illustrated guide](browser-install.html)

1. Run the **Windows x64 setup**, choose a language, layout and theme, then check **Google Chrome**, **Mozilla Firefox**, both, or neither. Setup registers the selected browsers for your Windows account. Finish by loading the extension in each browser you chose.
   If the selected browser already uses a portable copy, choose **Yes** to switch to the installed copy or **No** to keep the current connection.
2. For the portable ZIP, extract it into a permanent folder, open Blood and choose **Help → Connect Chrome** or **Help → Connect Firefox**. Choose **Show folder**. Skip setup and use that folder in the instructions below.

## Chrome

1. Type `chrome://extensions` in Chrome's address bar.
2. Turn on **Developer mode** and select **Load unpacked**.
3. Select the entire `chrome` folder beside BloodDM.exe. With setup, use `%LOCALAPPDATA%\Programs\Blood Download Manager\chrome`.

![Chrome extension manager with Developer mode on and Load unpacked at top left](chrome-install.png)

## Firefox

1. Type `about:debugging#/runtime/this-firefox` in Firefox's address bar.
2. Select **Load Temporary Add-on…** and choose the **file** `firefox\manifest.json`. With setup, use `%LOCALAPPDATA%\Programs\Blood Download Manager\firefox\manifest.json`.
3. Repeat after restarting Firefox. This beta is unsigned. See [Mozilla's temporary extension guide](https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/).

![Temporary Extensions with Load Temporary Add-on in Firefox](firefox-install.png)

## Check the connection

Open Blood from the browser's extensions menu. Look for **Desktop app connected**. Turn on **Send downloads to Blood** for automatic handoff. **Capture video downloads** starts off. Turn it on to send direct video files or use **Download video with Blood** on a direct video. Streaming playlists, encrypted media and players without a direct file link are outside this feature. The extension doesn't read cookies or page contents.

Choose a file to download. If Blood asks for an appearance, choose **Keep it neutral** or **Show blood visuals**. In **Download File Info**, edit **Save As** or select **Browse…**. Open **Details** for the URL, category and description. Click **Start Download** to begin, or choose **Download Later** and resume from the queue. Check **Use this folder until I exit Blood** for automatic downloads to that folder until the app closes. Otherwise, Blood asks each time.

Use **Download exceptions** to keep chosen sites or file types in the browser. To disconnect, disable or remove the extension, then rerun setup without that browser. For a portable copy run `BloodDM.exe --disconnect-chrome` or `BloodDM.exe --disconnect-firefox` before moving or removing it.
