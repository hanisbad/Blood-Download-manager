# Blood interface

Windows controls and a native Blood renderer serve two layouts. The installer shows a [Neutral preview](docs/setup-layout.png) and a [Blood preview](docs/setup-blood.png) using actual windows. Layout and theme are independent. Under View, the layout command names the layout it will switch to.

## Classic

[Classic Blood](docs/layout-classic-blood.png) and [Classic Neutral](docs/layout-classic-neutral.png) keep the toolbar, categories and queue in one window. At 125% scaling the menu is 38 pixels high and rows are 28 pixels high, or 23 in dense mode. The command buttons share the available width. The menu, title buttons and queue use the same scale for drawing and hit testing. The grid reserves space for every column before sharing extra width among the text fields. Dragged column widths stay fixed at their chosen logical size.

The drop wakes during a transfer. The cat's water level follows measured progress. Both stay in spare space below the categories and hide if the panel is too short. The stop and removal icons are red in Blood. Other commands keep distinct colors and unavailable actions are gray.

A favicon goes beside the Web label when there is room and the Blood theme allows site art. Both layouts keep the file type in the File Name column. Text labels remain legible separately from the icons. See the [running](docs/classic-blood-idm.png) and [narrow](docs/classic-blood-narrow.png) states.

## Modern

[Modern Blood](docs/layout-modern-blood.png) has red action buttons, neutral filenames and distinct colors for the file types. A red drop sits on the lower wave. [Modern Neutral](docs/layout-modern-neutral.png) uses blue actions, a cat and a water dispenser.

### Scanning the queue

- The full window opens at 1260 × 650 logical pixels in Classic and 1060 × 680 in Modern. Compact opens at 660 × 370. The sidebar narrows as available width decreases. Compact keeps the row action and moves speed to the footer. Additional browser handoffs grow the same window.
- Header buttons, list painting and pointer tests share column positions. Rows are 54 logical pixels high or 34 in dense and short windows. A 22-pixel file icon can carry a smaller site icon. Neutral mode hides site artwork.
- Use Segoe UI for text. The main heading is 28 pixels, reduced to 21 in compact view. Body text is 14, supporting text 13. Keep status words and focus marks legible without relying on color.
- Files has a single folder picker and the same row actions as the queue. It shows the selected path in the footer when idle. Search, folder and file type are intersecting filters. Enter reveals the selection in Windows Explorer. Removing a completed entry leaves the file intact.

## Download File Info and resizing

Use one owned [Download File Info window](docs/browser-folder.png) for pasted links, batches and browser requests. It stays above the manager and processes one pending file at a time. Keep the borderless window compact, with a charcoal background in dark mode. Show the file name, icon, known size and editable path. Put the read-only URL, category and description under **Details**. The remembered folder applies to this process only. **Download Later** keeps the current job paused. **Start Download** is the default action. Escape and the close button discard only this request.

The full and compact windows remember separate bounds for the session. A browser request restores a minimized window without changing the user's layout. Keep all four edges and corners available for resizing over the toolbar, title buttons and status bar. The queue continues to update during a drag. Escape returns to the original bounds.

Windows supplies the scale of the current monitor. Full windows have a minimum of 630 × 360 logical pixels and compact windows use 550 × 320. If the minimum full window would exceed the desktop work area, reduce the scale just enough to fit. During a mouse drag, batch control positions and present them together. Reuse the current queue contents between transfer updates.

## Appearance and motion

Setup offers Blood by default. Before an appearance choice is recorded, the welcome screen and the extension use neutral imagery. Neutral mode remains available from onboarding and Settings. The two themes each support light and dark appearance. Use the Windows system palette in high contrast. The native palette stores Windows COLORREF values in BGR order, while the footer bitmap uses BGRX bytes.

In Modern, the wave surface and the mascot share a 65 ms timer while transferring. The active strip occupies at most 28 logical pixels in full view and 15 in short windows. The idle surface uses 40% of that height with no animation timer. List space remains fixed across the transition. Windows reduced motion applies by default. A user can explicitly enable just the liquid motion without changing Windows. The actual meter, file progress and 28-sample speed graph update separately every 200 ms.

The [cat dispenser](docs/cat-progress.png) and [red drop](docs/drop-progress.png) fill from the same measured byte count. Native gradients and the two wave contours are drawn locally. The design references from 21st.dev were [Prism Grain Mesh](https://21st.dev/community/shaders/prism-grain-mesh-e1495759-e041-4bac-bf86-41458f85ef29) for color transitions and [Texture Progress](https://21st.dev/@anasaran05/components/texture-progress) for the progress edge. The desktop executable uses no webview or shader dependency.

## Reproducing the views

Pass the executable and an output directory to `tests/layout_shots.py`, `tests/classic_live.py`, `tests/appearance.py`, `tests/files.py` and `tests/waves.py`. Without an output directory, `tests/layout_shots.py` checks the colors of the controls, both mascots and the file icons in all eight layout, theme and brightness combinations using Pillow. Use `--screens` for `tests/layout.py` and `tests/desktop.py`. These native tests use a separate profile. Run one at a time. The editable artwork lives in `src/assets/`. The rendering modules in `src/` include `paint.blood`, `surface.blood`, `waves.blood`, `courier.blood` and `cat.blood`.
