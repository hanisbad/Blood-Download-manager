# Blood · Liquid Folio

This is an offline design study. Open **Blood-Folio-Liquid.html** in a current browser. The links, files, speeds and folder destinations are simulated. The preview never contacts a server, opens a local folder or changes the installed application.

- Press **Play fill** for a nine-second demonstration. **Pause**, **Resume** and **Replay** control the sample.
- Drag the slider to try any fill level. Press the little courier for a ripple while waves are on.
- **Waves** follows the system preference for reduced motion on opening. You can change it for the session. **Swap logo** compares the two small marks.
- Use **Settings** to hide the courier or reset the preview.

The liquid consists of two clipped SVG curves and a small highlight. A damped spring responds to changes in level. Playback schedules at most 24 updates per second, or four in reduced motion. The animation timer stops at rest and when paused, complete, hidden or outside the viewport. This preview does not measure download performance.

## Editing and verification

The HTML template, CSS, SVG artwork and simulation scripts are editable. Run `node pack.mjs` from the extracted folder to rebuild the standalone preview with Node.js 26.13.1. No package installation is required. Run `node pack.mjs --check` and open **Folio-check.html** to exercise the controls with a simulated clock. Check the console for the frame counts and the test result. The published preview contains no test harness.
