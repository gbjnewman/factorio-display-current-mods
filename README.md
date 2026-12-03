# Current Mods Display

A Factorio 2.1 mod that shows the mods active in the current save as a scrolling ticker.

- Lists active mods alphabetically, with their versions.
- Choose a draggable floating window or a ticker in the top-left mod GUI area.
- The floating window snaps to screen edges and remembers its position.
- Switch layouts with the shortcut-bar button or the Display mode setting.
- Configure built-in mods, versions, count, separator and scroll speed.

The list comes from Factorio's active-mod data. Disabled mods and mods that are merely downloaded are not shown.

## Settings

- **Show current mods display** — show or hide the ticker.
- **Display mode** — Floating or Docked.
- **Include built-in mods** — include base, core, space-age, quality, elevated-rails and recycler.
- **Show mod versions** — show each mod's loaded version.
- **Show mod count** — prefix the ticker with the number of listed mods.
- **Ticker separator** — choose a bullet, vertical bar, slash or comma.
- **Scroll speed** — characters advanced per second.
- **Default X position** and **Default Y position** — starting and reset position of the floating window.

## Publishing

The **Publish Mod Portal Release** workflow runs the full test suite before publishing. It creates the first release at the version in info.json; later runs increment the selected version component and update changelog.txt automatically.

For player-facing notes, optionally add a release-notes.txt file with one entry per line before running Publish. The workflow consumes and removes that file when it records the release. If it is absent, the workflow uses commit subjects for the mod's source files.

The workflow needs the Factorio Mod Portal publish key for the first listing and the upload key for later releases. The edit key is optional and is used to update listing information.

## Licence

MIT. See [LICENSE](LICENSE).
