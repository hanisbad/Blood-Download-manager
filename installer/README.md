# Windows setup

Run these commands from the project root with PowerShell 7 after staging `dist` with the project build.

```powershell
./installer/build.ps1
./installer/test.ps1
```

The first command builds `release/BloodDM-<version>-setup-x64.exe`. The second builds a separate, silent test installer. Both accept `-MakeNSIS C:\tools\nsis-3.13\makensis.exe` for offline builds. By default the build downloads [NSIS 3.13](https://sourceforge.net/projects/nsis/files/NSIS%203/3.13/) with Windows curl, verifies the SHA-256 digest and extracts a private copy. The ZIP cache in `.controlled` is disposable. Building does not install NSIS on the machine.

Setup installs for the current Windows user in `%LOCALAPPDATA%\Programs\Blood Download Manager`. The download queue and settings remain in the separate profile folder. Setup sets the initial language for a fresh profile. The language saved in an existing profile takes priority. Change it under **View → Language**. Rerun setup to change the browser connections. Both browser checkboxes start unchecked on a fresh install.

Fresh interactive setup selects Classic and Neutral. Click either live-window screenshot or its radio button to select a layout. The Theme list switches both previews, the setup graphics and the installed shortcut. An upgrade offers to keep the layout and theme separately. Each explicit selection writes a new stamp to `layout.txt` or `theme.txt` so the desktop applies it once. Later changes in View and Appearance persist when you restart. The static executable icon stays neutral.

If the browser already points to Blood’s standard portable host, interactive setup asks whether to switch that browser to the installed copy. **No** and silent mode leave the portable connection in place. **Yes** switches the connection. Removing the installed connection restores the portable manifest when it still exists. Registrations pointing to other locations are preserved. The guide in `docs/browser-install.html` explains how to add the extension manually. To remove Blood, use Windows **Installed apps** and remove the extension in the browser.

## Automation

Use `/LANG=pt-BR` to skip the language dialog with any ID from `locales/languages.json`. Use `/LAYOUT=classic`, `/LAYOUT=modern` or `/LAYOUT=keep` and `/THEME=neutral`, `/THEME=blood` or `/THEME=keep`. A fresh silent install without a specified theme leaves the neutral welcome screen for first launch. Use `/BROWSER=chrome`, `/BROWSER=firefox`, `/BROWSER=both` or `/BROWSER=none` to preset the checkboxes. Add `/S` for a silent install without launching the application. When upgrading silently, omitted options retain their previous values. Unsupported language, layout, theme or browser values return exit code 3. A locked executable or unsafe destination stops installation.

For interactive testing, run `./installer/build.ps1 -TestMode` and open `.controlled/BloodDM-test-setup.exe`. The test build installs under `.controlled/Blood Setup 日本語`, redirects registration to `HKCU\Software\BloodDMSetupTests`, creates a private test shortcut in the installation folder and leaves the launch box unchecked. Run the test installation's `Uninstall.exe` before running the automated tests. Opening Blood manually still starts the real app, so leave the launch box unchecked during isolated setup tests.

With the test build staged and Playwright's Chromium available to Node, run `py -B tests/setup_screens.py .controlled --check-guide`, `py -B tests/setup_switch.py` and `py -B tests/installed.py` in sequence. The first checks the interactive wizard and installed offline guide. The second tests accepting a portable switch, declining it, silent installation and restoration after uninstall. The third runs the installed app, changes the layout, language and theme, receives a browser request, and checks profile persistence through upgrades and uninstall. All three use the isolated test namespace.
