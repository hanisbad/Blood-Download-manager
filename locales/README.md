# Language catalogs

The desktop, installer and browser popup share the 12 language codes in `languages.json`. The native desktop is left-to-right, with an English fallback for unrecognized keys. Browser popups use right-to-left layout for Arabic. Translations are working drafts and have not all been reviewed by native speakers.

- Edit the matching UTF-8 files beside `en.json`. Preserve the key order, placeholders such as `{name}`, keyboard shortcuts and file extensions. Queue states, filenames and URLs must remain unchanged on disk.
- Edit `browser.json` for popup text, right-click actions and handoff messages. Edit `../installer/strings.json` for setup text. Standard installer strings come from NSIS.
- Edit the English installation guide and shared stylesheet in `../docs/browser-install.html`. The language picker is generated. Edit `guide.json` for other languages. Preserve placeholders so button names match the desktop and extensions. Run `node tests/guide.cjs docs/browser-install.html` with Playwright to check all 12 pages offline after generation.
- Run `node locales/generate.mjs` at the project root, then `node locales/generate.mjs --check`. This regenerates `src/localization_data.blood`, both extension copies of `messages.js` and the offline guides. Rebuild the app, reload the extensions and reopen the popup.
- Run `py -B tests/languages_live.py dist/BloodDM.exe` on an interactive Windows desktop, then `node --test tests/extensions.cjs`. Both use local data.

The language in the user profile takes precedence over the installer’s `language.txt` beside the application. Unrecognized settings fall back to the installed language and then English. The browser popup reads the app language when connected. Otherwise it uses a matching browser locale or English. The context-menu titles follow the most recently connected popup.
