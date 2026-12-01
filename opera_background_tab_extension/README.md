# JARVIS Background Tabs for Opera GX

This local extension is what lets JARVIS create a genuinely inactive tab. It
uses Opera's `tabs.create({ active: false })` API, so the tab you are working in
never changes.

## Install once

1. Start JARVIS (`python -m jarvis`).
2. In Opera GX, open `opera://extensions`.
3. Enable **Developer mode**.
4. Select **Load unpacked** and choose this `opera_background_tab_extension`
   folder.
5. Keep the extension enabled. After updating this project, press Reload on the extension card in `opera://extensions`.

After that, tell JARVIS to open a site in a background tab. If your JARVIS
server uses a port other than 8000, update the port in `background.js` and the
entry in `manifest.json`, then press Reload on the extension card.
