# EGT GDA Sync

A local-first studio asset sync application for Ubuntu and Windows: a **Python** backend (**FastAPI** + uvicorn), a **Vue 3** interface styled with the [StarAdmin](https://github.com/BootstrapDash/StarAdmin-Free-Bootstrap-Admin-Template) Bootstrap admin template, and a standalone executable that starts the backend, opens your browser, and stops when you close the page.

## Launch the finished application

| Platform | Executable | Launch |
| --- | --- | --- |
| Linux x64 (Ubuntu 24.04+, glibc 2.39+) | `dist/egt-gda-sync` | `./dist/egt-gda-sync` |
| Windows 10/11 x64 | `dist/egt-gda-sync.exe` | Double-click, or `.\dist\egt-gda-sync.exe` in PowerShell |

Both start the backend on the configured port (default **http://127.0.0.1:3456**) and open the app in your default browser, in the browser that is already open (see Launch options for a new window or kiosk mode). Each executable is a single file containing the Python runtime, the backend and its libraries, the Vue interface, and its fonts. Python, Node.js, and npm are not required on the user's machine. Linux opens the page and folders with `xdg-open`; Windows uses the shell's default handler. The Windows executable is unsigned, so SmartScreen may ask for confirmation on first launch; it uses a console window that closes when the backend exits.

To add **EGT GDA Sync** to your Ubuntu application menu and `~/.local/bin`:

```bash
./scripts/install-desktop.sh
```

The Linux installer works entirely in your user account, with no `sudo`, and copies `workspace.json` alongside the installed executable on first installation. Reinstalling preserves the installed configuration. The Windows executable runs from any folder without installation; keep its `workspace.json` next to it.

**The backend stops when you close the page.** The page keeps an event-stream connection to the backend; closing or navigating away from the last EGT GDA Sync page stops the backend after a two-second grace period. Refreshing reconnects during that grace period, and another open EGT GDA Sync tab keeps the app running. Switching tabs or minimizing the browser keeps it running. Active file copies finish before shutdown. You can also use Workspace settings → Stop application to quit immediately.

## Direct debug start 

```bash
npm --prefix frontend ci
```

```bash
PORT=3457 VITE_PORT=5174 npm --prefix frontend run dev -- --debug
```

## Try the demo

The app opens on the **Dashboard**, where workspace cards show each game's GDA and Game folders. Choose a card to open that workspace's **Asset library**; the current workspace is marked, and lists of more than eight workspaces can be filtered by name or id. The **EGT GDA Sync** link in the top header returns to the Dashboard and its workspace cards. **Sync**, **Assets**, and **Game** remain in the navigation for the current workspace. A guide at the top of the page explains comparing resources and copying updated GDA files to the Game folder. The dashboard's totals, trend lines, charts, and file lists combine the GDA folders of every configured workspace, each file compared with the Game folder's file at the same relative path: GDA changes and synced files over time (1D, 1W, 1M, or all), the file-format mix, storage per workspace and folder, sync coverage per asset type, files waiting for sync, the largest assets, recent changes, and sync activity. Inspecting a file opens its owning workspace. Unavailable workspace folders or files are listed beside the statistics.

Launching without an existing workspace configuration creates the **Verdant** workspace with 18 real sample files: textures, DDS maps, OBJ models, materials, and audio. Five assets are new, three are modified, and ten are already in sync.

- Browse the game's resources in the **Asset library**: its **Rescan** writes an asset report of everything the game's descriptors declare, in the Game path and the folders it includes, and the library shows the newest one. Search paths, ids and sequences, and filter by section (**Images**, **ImagesSeq** for image sequences, **Audio**, **Fonts**, **RTFs**, **ElementsList** for views), status or folder.
- Switch between grid and list views.
- Click an asset to open its details: a large preview, its type, the descriptor entries that load it, its metadata, and its path. A text file (`.csv`, `.json`, `.txt`, `.ini` and similar, up to 1 MB, UTF-8) opens in a simple text editor in place of the preview: **Save** writes it back, keeping its line endings and byte order mark, after saving the previous version in the backups; a `.json` file must stay valid JSON, and a descriptor a valid descriptor. An asset that no descriptor declares has **Create**, which adds an entry that declares it to a descriptor of the game. The trash button of every asset, on its card or in its row of the list view, removes it after a confirmation: its files in the game folder are deleted and the entries that declare it (its RssKeys) are removed from the descriptors, all saved in one backup that also records each removed entry with its fields, so restoring the backup puts the files back and adds each entry back to its descriptor as it was, keeping what changed in the descriptor since. An asset without RssKeys is kept in the backup by its path alone. The file of an asset in the common folder or another game's folder stays, since other games share it; only the game's RssKeys are removed. When views use its RssKeys (an element's `rssKey` or `rssKeys`, or for a Text element, the font of its text style), a second confirmation lists them with the elements that use them, each view's name opening its details, and **Remove anyway** removes it (`GET /api/asset-report/uses?asset=<id>` lists the views; `POST /api/asset-report/remove` refuses such an asset unless `confirmUsed` is true). **Backups** shows, with an operation's files, the RssKeys it removed and their fields.
- Play the game on the **Play** page (the sidebar's **Game** section): the workspace's game runs in the browser from the same resources the Asset library lists, with its own math file, modules configs and views, all read through the backend (`GET /api/game/project`, `GET /api/game/data`, the asset library's previews). Burning Crown Tetra Spins 10 plays its main and tetra rounds, big win movies and capping splash, with the cabinet's info screen (its RTF help pages) and topper screen under the game; Space starts, A toggles autoplay, the arrows change the bet. The camera button (Ctrl+S) takes a screenshot of the game screen alone at 1920×1080, as the C++ ScreenshotsManager does: it is copied to the clipboard and saved to the app data folder's `screenshots/<workspace>` (`POST /api/game/screenshot`), outside the repository. **Game stats** shows the state machine and the match, forces the next round's outcome, lowers the maximum award, and lists resource diagnostics. **Developer** contains C++ import and export; **Export to C++** writes the game's whole C++ plugin to the app data folder's `game-exports` (`POST /api/game/export`): its state machine, math module (from the game's math description), view module and modules config generated, the states, views, visuals and software buttons changed or made in the browser translated from their TypeScript to C++ (`POST /api/game/translate`, which runs the app's TypeScript-to-C++ translator on Node.js), its other sources copied from the C++ game sources (`GET /api/game/cpp`) and the C++ of the browser's fixes; what the translator cannot translate is listed as C++ to update by hand, with why. [frontend/src/game/README.md](frontend/src/game/README.md) describes how it mirrors the C++ game.
- Sync on the **Sync** page: select resources of the GDA sync report and choose **Sync selected**, sync an individual resource, or **Sync all pending**, then review and confirm the copy.
- Use **Re-sync** on the Sync page after editing a GDA file to compare the game with the GDA again and retry any failed previews.
- Open the GDA or Game folder in your file manager, or copy a file's full path.
- Review the sync history: the workspace's settings, then a card for every GDA sync run with its result, counts and what changed since the previous run, and every copy to the Game folder, including the individual files copied.
- Connect your own source and GDA folders under **Workspace settings**, which warns when a folder does not exist.

`Ctrl+K` (or `⌘K`) focuses search; `Esc` closes dialogs. Fonts, icons, and sample previews are bundled, so the application works offline.

## Workspace configuration

When you start the project with `python -m egt_gda_sync` or `python scripts/dev.py`, it reads **`config/workspace.json`**. Global ports live in the `config` section. The `workspaces` list contains `game_name` (game name), `gda_path` (GDA folder, the origin of a sync), and `game_path` (game folder, where files are copied to) for each workspace. Saving settings in the app updates this same file; manual edits take effect on the next launch. The launcher prints the active configuration path.

For first use, copy the tracked template before launching:

```bash
cp config/workspace.json.template config/workspace.json
```

On Windows, use PowerShell:

```powershell
Copy-Item config/workspace.json.template config/workspace.json
```

Edit each workspace in `config/workspace.json` with your project name and the absolute Game folder path; add a separate GDA folder when you want sync. Configure or remove the template's example entries; until you do, the app still starts, lists no assets for them and warns in **Workspace settings** that the folders do not exist. Windows paths can use forward slashes, for example `C:/Users/you/assets/source`. Invalid JSON or invalid settings (for example a relative path, nested folders, or a path that is a file) stop startup with an explanation. Folders that do not exist, such as an unplugged drive, do not. **`config/workspace.json` is Git ignored** so each user's paths stay local; `config/workspace.json.template` is shared as the starting point.

The template includes multiple workspaces and a `defaultWorkspace` ID:

```json
{
  "config": {
    "port": 3457,
    "vite_port": 5174
  },
  "defaultWorkspace": "egt",
  "workspaces": [
    { "id": "egt", "game_name": "EGT GDA Sync", "game_path": "/assets/egt/source", "gda_path": "/assets/egt/gda" },
    { "id": "another", "game_name": "Another project", "game_path": "/assets/another/source", "gda_path": "/assets/another/gda" }
  ]
}
```

#### Global paths

Workspaces often share the folder their games or GDA folders are in. A top-level field of `workspace.json` whose name ends with `_path`, such as `games_root_path`, is a **global path**, and any field of a workspace whose name ends with `_path` (`game_path`, `gda_path`, `common_gda_path`) can use it as `{games_root_path}`:

```json
{
  "games_root_path": "/assets/games",
  "gda_root_path": "/assets/gda",
  "defaultWorkspace": "joker_reels_coins_10",
  "workspaces": [
    { "id": "joker_reels_coins_10", "game_name": "Joker Reels Coins 10",
      "game_path": "{games_root_path}/resources/joker_reels_coins_10", "gda_path": "{gda_root_path}/10_joker_reels_coins_italy/DEV" }
  ]
}
```

Only fields whose names end with `_path` are expanded; other fields keep a `{…}` as written. A global path can also be in the `config` section, and can use another global path, but not itself. A global path that is not defined, defined both at the top level and in `config`, or that uses itself stops startup with an explanation. The app saves each workspace's paths as they are written, with their placeholders. In **Workspace settings**, the folder fields show the paths as `workspace.json` writes them, with what a path that uses a global path expands to, a button to copy that full expanded path, and the global paths themselves. A folder entered as an absolute path inside a global path is saved with it (`/assets/games/resources/nordic_tale` is saved as `{games_root_path}/resources/nordic_tale`, the longest global path first), and a folder can be entered with a global path too.

Each workspace needs a unique, non-empty ID and a Game folder. The GDA folder is optional; when configured, it must be separate from the Game folder. Restart after editing the list. The Dashboard's workspace cards load this list and save the active selection; Workspace settings edits only the selected entry. Older files using `name`, `source`, `destination`, `activeWorkspace`, and top-level ports still load. In those files `source` is the folder files are copied from and `destination` the folder they are copied to, so they keep their direction. Saving a workspace list writes the new field names and nested `config` section.

Omit `gda_path`, set it to `null`, or leave it empty for a workspace that only uses game assets. The sidebar hides
its entire **Sync** section; Asset library, Play, game tools, and Image studio remain available. Asset reports can be
generated without GDA. Workspace settings can add or clear the optional GDA path later. A specified GDA path that
is temporarily unavailable still shows Sync and the existing missing-folder warnings.

The template includes **Burning Crown Tetra Spins 10 (No GDA)** (`burning_crown_tetra_spins_10_no_gda`), which uses
the same game folder as the normal Burning Crown workspace and omits `gda_path` for initial tests.

The optional `config.port` field sets the backend's listening port, for example `"config": { "port": 4567 }`. The template uses `3457`; files without this field use `3456`. The `PORT` environment variable supplied when launching the app overrides the value in `workspace.json`, for example `PORT=5678 ./dist/egt-gda-sync`. Ports must be integers between `1` and `65535`. Launch overrides apply for that run and leave the configured port intact; saving Workspace settings also preserves it. Restart the app after changing its configured port.

The optional `config.vite_port` field sets the development UI port used by `python scripts/dev.py`, for example `"config": { "vite_port": 5174 }`. The template uses `5174`; files without this field use `5173`. `VITE_PORT` overrides it for one launch, for example `VITE_PORT=5175 python scripts/dev.py`. It follows the same port validation and is preserved when saving Workspace settings. The Vite and backend ports must be different.

The optional `config.working_path` field sets the **working folder**, where the app keeps its data (history, reports, backups, caches, exports and screenshots; see [File behavior](#file-behavior)), for example `"config": { "working_path": "/media/data/egt-gda-sync" }` to keep it off a small system disk. Files without this field use the default data directory. It is a global path like the other `*_path` fields: it can use them, such as `"{data_root_path}/egt-gda-sync"`, and must be absolute. The app reads it when it starts and creates the folder if needed; a value that is not an absolute path, or a folder the app cannot create, stops startup with an explanation. **Global settings**, the gear in the site header on the Dashboard, edits it: it shows the folder in use, the folder the next start uses, and the configuration file, and refuses a relative path, a file, a folder it cannot create, and a folder inside a workspace's GDA or Game folder. A new working folder takes effect on the next start, and the data stays in the old folder: to keep the history, reports and backups, stop the app, move the old folder's contents into the new one, and start the app again. `EGT_GDA_SYNC_HOME` overrides it for a launch.

If no project configuration exists, the first launch creates it from your previously saved workspace, or starts the Verdant demo for a new user. Generated demo settings also include an internal `demo` flag; omit it when configuring your own folders.

### GDA sync

**Re-sync** starts the GDA sync for the selected workspace in a background process. It answers one question: for every resource of the game, does the GDA folder hold an identical copy? It never changes a file. The rules are those of `docs/rss_sync/gda_sync.py`, described in `docs/rss_sync/sync.md`. It reads the `*Data.json` descriptors in `game_path` and compares every file there, plus the shared files the descriptors name. A GDA file matches by file name, in any folder, and by SHA-256. A DDS file that differs only in its mip levels also counts as in sync. Only a file inside `game_path` is reported missing: a shared file outside it (for example in `../common`) without a GDA file of the same name is left out of the report and not counted as compared.

An image sequence (an entry of `imagesSeq`) is one resource. Its frames, usually a `{N-M}` range such as `osnovna_left_{00-70}.dds` for the files `osnovna_left_00.dds` to `osnovna_left_70.dds`, are compared file by file, and the sequence takes the status of its files: **different** if any file differs, otherwise **invalid**, **missing** or **in sync**, in that order, with a count such as `different SHA-256 (2 of 71 files)`. Its frame files are not reported again on their own, unless another descriptor entry declares them too.

A file in `game_path` that no descriptor (and no `resource_paths` entry) declares is **supplementary**: the game does not load it, so it is listed but not compared with the GDA, and it does not count as compared or as not in sync. Only files with a compared extension are listed. Supplementary images in one folder named `<name><number>.<ext>`, with the same name and extension and at least five numbers in a row, are guessed to be an image sequence, for example `osnovna_left00.dds` to `osnovna_left70.dds` as `osnovna_left{00-70}.dds`. A guessed sequence has no id and plays with `frameTime` 50 and `loopCount` 0; a gap in the numbers starts another sequence, and numbered files that are not images, such as sounds, stay on their own. Open **Sync → In sync** to see the result: resources in sync, missing from the GDA, different, declared but invalid, or supplementary.

On the **Sync** page, each resource of the report that has an action can be selected, and the main button applies the action of each selected resource by its status: a **different** resource is synced (an image from the GDA image chosen on its card, or else the one most likely to show the same picture, any other file from its closest GDA file, is copied over the game file), an **invalid** one has its declarations removed from the `*Data.json` descriptors that declare it (each entry, image sequence, or audio sample that names it; an audio event left without samples goes as a whole), and a **supplementary** one is deleted from `game_path`, a guessed sequence with all its files. A **missing** resource has no action, nor does an invalid one that only `resource_paths` declares; but a missing image can be synced from a GDA image chosen on its card. Without a selection the button syncs every different resource. A descriptor is edited as text, so its indentation, line endings, and key order stay as they are, and the result must still be a valid descriptor. Every replaced game file, changed descriptor, and deleted file is saved in `backups/` first, and the GDA sync then compares again. The report can be out of date, so an invalid resource whose file exists now, or a supplementary file that a descriptor declares now, is left alone.

Images are also matched **by their contents**, as [docs/image_compare/implementation.md](docs/image_compare/implementation.md) describes step by step. For each `.dds` and `.png` image that the sync compares (and `.jpg`, `.jpeg`, `.webp` and `.bmp` when `extensions` lists them), the report gives the probability, from 0.0 to 100.0 %, that a GDA image shows the same picture, with its match type: `exact_file`, `exact_pixels`, `near_duplicate`, `transformed_duplicate`, `visually_similar`, `semantically_similar`, `uncertain` or `different`. An image in sync stops at its SHA-256. Every other image is searched for among all the GDA images, whatever their names, by the same SHA-256, the same decoded pixels, a near pHash, and with the GPU algorithms its nearest CLIP and DINOv2 embeddings. Each candidate is then verified with pHash, dHash, SSIM and SIFT, and the report keeps every algorithm's value, such as pHash's Hamming distance. The GDA images from `image_match_threshold` are the image's **possible matches**: a renamed or edited copy of a missing image is found this way. Statuses still follow names and SHA-256. On the Sync page, a different or missing image's card shows these GDA images, with its same-named GDA files, on one line, and the one to sync from is chosen by clicking it; without a choice, Sync copies the most likely image that differs from the game file. Features, embeddings and the results of each pair are kept in `<app-data>/compare-cache.sqlite3` by the files' contents, so a rescan only decodes images that changed. The first run of a large GDA folder decodes every GDA image, which can take minutes.

The sync treats `game_path` as `<resources folder>/<game>` and `gda_path` as the game's GDA folder. Each workspace can also set these optional fields:

| Field | Default | Meaning |
| --- | --- | --- |
| `common_gda_path` | none | GDA folder for the shared files under `<resources folder>/common`. A relative path is resolved against the folder of `workspace.json`. |
| `extensions` | `[".csv", ".dds", ".ini", ".json", ".mov", ".png", ".rtf", ".ttf", ".wav"]` | File extensions to compare. `.json` compares only views (see [Views](#views)); the `*Data.json` descriptors and other JSON files are never compared. |
| `resource_paths` | `[]` | Extra paths to check, relative to `game_path`. |
| `ignore_dds_mips` | `true` | Count DDS files that differ only in mip levels as in sync. |
| `multithreading` | `true` | Hash files and match images on up to 8 threads; `false` runs the whole sync on one thread. |
| `use_gpu` | `false` | Also match images with the GPU algorithms, CLIP and DINOv2, on a CUDA GPU. They need `pip install -e ".[gpu]"` in a project environment and download their models (about 700 MB) on first use; the packaged executables do not include them. Without them the report says why and the CPU algorithms still run. |
| `image_match_threshold` | `50.0` | The probability, 0.0 to 100.0, from which a GDA image is listed as a possible match of a game image. |

Every run saves its own report as `<app-data>/sync-reports/<workspace id>-<Unix timestamp>.json`, named with the epoch seconds when the run finished, for example `joker_reels_coins_10-1791195194.json`. Earlier reports are kept, and their names sort by time; runs that finish within the same second add `_2`, `_3`, and so on. A report describes only the run that wrote it. Its `workspace` holds the exact workspace settings the run used, so it stays accurate after `workspace.json` changes, and its `run` holds the state, start and finish times, and any error. A successful run's report adds the JSON form of the script's `sync_report.md`: the folders and extensions used, then `descriptors`, the `*Data.json` files it parsed with how many resource paths each declares (and how many files those name once `{N-M}` ranges are expanded), then the summary and the resources that differ, plus the files in sync. An image sequence's row has a `sequence` with its `id`, `frameTime`, `loopCount`, `loopTo`, its frame paths and every frame with its status, GDA files and `source` rectangle; its `resource` is the first frame path. An RTF's row is its folder, like in the asset report: its `gdaFiles` are the GDA folders that hold a `.rtf` file named like its own (usually `project.rtf`), the closest first, by the folder names their paths share and then by the words their own folder names share, so `10_Burning_Crown` matches `10_Burning_Crown_Tetra_Spins_Lottomatica`. It is **identical** when one of them has the same files with the same contents (a DDS file that differs only in its mip levels counts as identical), **different** otherwise, with a status such as `different SHA-256 (9 changed, 76 only in the GDA, 12 only in the game)`, **missing** when no GDA folder holds such a file, **invalid** when its declared `.rtf` file does not exist, and **supplementary** when nothing declares it. Its `directory` holds the game and closest GDA `.rtf` files and every file of both folders with its `change`: `identical`, `changed`, `added` (only in the GDA) or `removed` (only in the game). `rtf` and `gdaRtf` hold the pages of both, as in the asset report. The files in an RTF's folder are not rows of their own unless a descriptor declares them. Each resource's `requiredBy` lists every entry that declares it with its `descriptor`, `line`, entry `type` and `id`, and a `Font` entry's `chars` and `size`. An image's row, and each frame of a sequence, has an `imageMatch`: its best `probability` and `matchType` among the GDA images verified, how many `candidates` were verified, and its `matches`, the possible matches from the threshold, most likely first, each with `sameName`, `foundBy` (`name`, `sha256`, `pixels`, `phash`, `clip`, `dinov2`), its `probability` and `matchType`, and `algorithms`, the value of each algorithm that ran and the probability it gives alone. Each same-named GDA file in its `gdaFiles` has this evaluation as its `match`, whatever the threshold. The report's `imageCompare` holds the run's image matching settings, the algorithms with their parameters and calibration, whether the GPU was used and why not, counts, cache statistics and times. [Report versions](#report-versions) lists which version of the format added what. A failed run's report holds only that, and the app keeps showing the last successful result. **Sync → Sync history** shows the workspace's settings and a card for every report file of the workspace, newest first, one run each. Reports are never deleted automatically: each run's card has **Delete report**, which deletes its report file after you confirm (`POST /api/rss-sync/delete-report` with the file's name; only a report of the selected workspace can be deleted, and it cannot be restored). Deleting the latest successful run's report makes the Sync page show the one before it. Reports named with a UTC date (`…-20261005T101314Z.json`) by an earlier version are read in time order with the others, and a report saved before names had a timestamp is read as the oldest.

To create reports without starting the app, use the `report` command. It reads the same `workspace.json` as the app, runs the GDA sync in the terminal, and saves each report where the app reads it, so the next launch shows the result and the run in Sync history:

```bash
python -m egt_gda_sync report                       # the default workspace
python -m egt_gda_sync report joker_reels_coins_10  # the listed workspaces
python -m egt_gda_sync report --all                 # every workspace
./dist/egt-gda-sync report --all                    # the same with the packaged executable
python -m egt_gda_sync report --all --gpu --match-threshold 30   # image matching options for this run only
```

`--multithreading` / `--no-multithreading`, `--gpu` / `--no-gpu` and `--match-threshold PERCENT` replace the workspace's `multithreading`, `use_gpu` and `image_match_threshold` for that run, without changing `workspace.json`; the report records the values used. It prints one summary line per workspace, a line about its image matching (how many images were in sync or searched for, the possible matches found, and the GPU used or why it was not), and the path of its report. The exit status follows `gda_sync.py`: `0` when every compared resource is in sync, `1` when differences exist (supplementary files are not differences), and `2` when a sync could not run, for example because of an unknown workspace id or a missing `*Data.json` descriptor. Avoid running it for a workspace while the app is syncing the same workspace: whichever finishes last overwrites the other's report.

### Asset reports

An image can be a standalone `Image` and a frame of an `ImageSequence` at the same time. Explicit sequence ranges
include both endpoints and keep their declared order and playback settings. When inferring an animation from numbered
files, the asset inventory includes matching frames also declared as Images, while preserving their separate Image
cards. It does not infer another animation from an entirely declared set of still images or extend an explicit sequence
beyond its declared boundaries. The inferred animation has no sequence declaration; its individual frames retain their
own loaded or supplementary status. GDA sync cleanup continues to group only undeclared files.

The **Asset library** shows the newest asset report of the selected workspace, which its **Rescan** writes as `<app-data>/asset-reports/<workspace id>-<Unix timestamp>.json`, named like a GDA sync report. It is an inventory of the game without a comparison with the GDA folder, and takes about a second, since it only reads the descriptors and the files' sizes and image headers. It lists every file that the `*Data.json` descriptors, and the descriptors they `include`, (or `resource_paths`) declare, wherever it is, such as the shared files of `../common` and the views and images of an included `../common/features/taxation/RssData.json`, with the descriptor, line, entry type (`Image`, `ImageSequence`, `Font`, `AudioEvent`, `RawFile`…) and id of each entry that loads it, and the files of `game_path` with a compared extension that nothing declares. Only `game_path` is searched for such supplementary files: an included or shared folder's files that nothing declares are not listed. (The GDA sync report is unchanged: it leaves out a declared file outside `game_path` that has no GDA copy, and compares only the game's own views.) Each asset is **available** (declared, and the file exists), **missing** (declared, but the file does not exist), **invalid** (the declared path leads outside the resources folder), or **supplementary** (not declared). Image sequences follow the GDA sync: a sequence is one asset with its frames, it takes the first of invalid, missing and available that any of its files has, with a count such as `missing: source file does not exist (1 of 3 files)`, and supplementary numbered images are guessed to be sequences. A report holds `version`, the `workspace` settings it used, the parsed `descriptors`, its `folders`, a `summary` with the run's state and times and the counts of assets by status, type and library section (`sections`) and their total size, and the `assets`. The sidebar lists the library's sections: textures are split into **Images**, the single images (`image`), and **ImagesSeq**, the image sequences (`sequence`), declared or guessed; the other sections are the other types. The `folders` are where the assets are, the game folder first, each with its `path`, its `relative` path from the game folder, its `kind` and its number of `assets`: `game`, `shared` (a folder directly in the resources folder that holds other declared files, such as `../common` or another game's folder), and `outside` (the folder of a path outside the resources folder). Each asset's `folder` is the path of the one that holds it, so the files of an included feature, such as `../common/features/taxation/p/tax.dds`, are in `../common`. Above the assets, the library lists the folders on separate lines with their kinds and asset counts: clicking one shows only its assets, and the status counts count them, clicking it again shows every folder, and its open button opens it (`POST /api/rss-sync/open-folder` with `isFolder`).

An asset's details show its type (its library section, and the format of its files) and, under **Loaded by**, the entries that load it. An asset that no descriptor declares, and whose files exist, has **Create** beside *No JSON descriptor*: it opens the **Create RssKey** dialog, which adds an entry declaring the asset to a `*Data.json` descriptor of the game folder. The asset's type gives the kinds of entries that can declare it, the usual one first: an image as an `Image` (in `images`), or the bitmap of a `Font`, an image sequence, declared or guessed, as an `ImageSequence` (`imagesSeq`), whose frames are written as one `{N-M}` range when that names them all, an audio file as an `AudioEvent` (`audioEvents`, with the file as its sample), a font as a `Font` (`fonts`), an RTF as an `Rtf` (`rtfs`, its `.rtf` file), a view as an `Element` (`elements`), a movie (such as a `.mov`, `.mp4` or `.mpg` file) as a `Movie` (`movies`), and any single file as a `RawFile` (`rawFiles`), which has no key. The descriptor is the one dedicated to the list, such as `RssImagesData.json`, wherever it is in the game folder, or another of the game folder's descriptors whose list of that kind has entries; when several can hold it, the dialog lets you choose. The dialog has its fields on the left and the entry as it will be written on the right, where the part that the field being edited writes is highlighted. It asks for the RSS key (the entry's `id`) and the fields that the games' descriptors give each kind: `resolution`, `language`, `integration` and the `source` area of an `Image`; `frameTime`, `loopCount`, `loopTo`, `resolution` and `language` of an `ImageSequence`; `polyphonyGroup`, `loop`, `fadeIn` and `fadeOut` of an `AudioEvent`; `chars`, `size` and `resolution` of a `Font`; `integration` of an `Rtf`; `resolution` and `integration` of an `Element`; and `movieFormat` of a `Movie`. The game's own entries of the kind suggest the rest: a key with their usual prefix and case (such as `IMAGE_`, `ANIM_`, `SOUND_` and `FONT_`, or those when the game has none) and the asset's name, a number added when another entry has it; for each field, the values its entries have, most common first, and how many have it; and as each field's default, its most common value when most entries have it, except an `integration`, a `language` and a `loopTo`, which pick a variant or depend on the sequence. The form starts with the fields an entry needs and those with a default; **Add field** adds the kind's other fields, and an optional field can be removed again. A resolution and a language are chosen from a dropdown of those that the game's entries of every kind use (and a resolution in the asset's path), most common first, or typed with **Other…**. A key that another entry of the kind has is allowed, since the game picks between the entries of one key by resolution, language or integration, and the dialog says so. The entry goes after the last entry of the descriptor's list, laid out like the others (their indentation, line endings and key order), and the rest of the descriptor stays as it is; the descriptor it replaces is saved in your backups, the activity records the edit, and a new asset report is generated, whose details then show the entry (`GET /api/asset-report/declaration?asset=<id>` gives the dialog's options and `POST /api/asset-report/declaration` adds the entry). An asset that a descriptor declares now, or whose files are gone, is refused: rescan to update the report. The GDA sync report is not changed until the next GDA sync.

An image sequence's details have **Make movie**, which makes the sequence into a movie, as the games' win animations were made by hand (Burning Crown's `m/coin_animations/Big_Win23-rgba.mov`, from `art/1920x1080/coin_animations/Big_Win/Big_Win_{01-75}.dds`). FFmpeg (the `ffmpeg` program on the PATH) crops each frame to its `source` area and encodes it in `yuv420p` in a new file in the game folder with the chosen **Encoder**: H.264 (libx264, a `.mov` or `.mp4` file, the default), H.265 / HEVC (libx265, `.mov` or `.mp4`), MPEG-2 (mpeg2video, an `.mpg` file, without B-frames and capped at 16 Mbit/s, as the games' MPEG movies were made) or MPEG-4 Part 2 (mpeg4, `.mp4`, `.mov` or `.avi`). Choosing an encoder gives the path its file type. H.264 and H.265 take a **CRF** from 0 to 51, by default 23 and 28; H.264's CRF 0 preserves the converted YUV frames losslessly. MPEG-2 and MPEG-4 Part 2 take a **Quality (q:v)** quantizer from 1 to 31, by default 2; lower is better for both. **Frame rate (FPS)** defaults to 1000 / `frameTime` and accepts decimal values. Changing it changes the movie's duration while keeping every source frame. MPEG-2 stores only some frame rates, so it is encoded at the nearest one, every frame kept, and the dialog says which (a 42 ms `frameTime` plays at 23.976 frames per second); FFmpeg's `-force_fps` keeps it from repeating or dropping frames to reach a standard rate. **Size** defaults to the frames' width and height. Changing it scales the picture and its alpha mask apart with Lanczos, the picture premultiplied so its edges keep their color. With **Keep the aspect ratio** ticked the other side follows, rounded to an even number. **Keyframe interval (-g)** sets the maximum interval in frames, defaults to the encoder's (250, or 25 for MPEG-2), and shows the equivalent in seconds at the selected FPS. `valpha` puts grayscale alpha below the premultiplied picture, `valpha-top` puts it above, `halpha` puts it on the right, and `halpha-left` puts it on the left. `halpha-rotated` turns the alpha a quarter clockwise and scales it to the **Mask width** and the picture's height, on the right, as the games' MPEG movies were made (a 1280 × 800 picture with a 500 × 800 mask); the mask width defaults to the turned mask's own aspect ratio at the picture's height, rounded to an even number, follows the size until it is changed, and is declared in the format, as `halpha-rotated-500`. GDA Sync previews and plays all five layouts. The native C++ renderer supports `valpha` and `halpha`. Native playback of `valpha-top`, `halpha-left` and `halpha-rotated` requires a renderer change. **Opaque** puts the picture over black. Frames must have one size; an odd width or height gets a transparent column or row. The **FFmpeg Command** shows the command the movie is encoded with; the arguments that the field being edited sets are highlighted (the encoder's `-c:v` and options, the path's muxer and file, `-s`, `-framerate`, the quality and `-g`). The movie is declared in the game's `RssMoviesData.json` under a new RSS key, by default the sequence's with `_MOVIE` (a key no other resource of the game has), at `m/` plus the frames' folder without `art/`, the resolution and a last folder named like the sequence, named like the sequence with `-rgba` for packed alpha. When several `ImageSequence` entries of the sequence's RSS key name its frames, such as one per resolution, the movie gets a `Movie` entry for each of them, with its `resolution` and `language`. Entries of the key with other frames, such as another language's, are left out: make their sequence into a movie on its own. The sequence stays: name the movie's key in an Anim element's `rssKey` instead of the sequence's, and set the element's `loopCount` when the sequence loops (a movie plays once otherwise). The descriptor it replaces is saved in your backups and the movie recorded as created, so restoring the backup removes it; then a new asset report is generated and the movie's details open (`GET /api/asset-report/movie?asset=<id>` gives the dialog's options and `POST /api/asset-report/movie` makes the movie).

The details of a `.mov`, `.mp4`, `.mpg` or `.avi` movie have **Make movie** too. By default the recreated movie keeps its path and RSS keys, encoded by default with the encoder of its codec. Its **Path** can be changed, and so can its file type, which a chosen encoder that does not write the movie's file type changes: a new file is made there (it must not exist yet), and the movie stays. With **Move its RSS keys to the new file** ticked (the default), the movie's `Movie` entries name the new file, so the game loads it instead; unticked, they stay with the movie. This turns a `valpha` `.mov` into a `halpha-rotated` MPEG-2 `.mpg`, as the games' MPEG movies were made. **Source** is the image sequence to encode, by default the one the movie was likely made of (by its RSS key, path or name), or the movie's own frames. The frame rate defaults to the movie's. **Size** defaults to the source's picture, without a packed alpha mask, and scales it the same way. Any format can be chosen: the movie's own frames repack its picture and mask in another layout (a movie without packed alpha can only be made opaque again), and the `Movie` entries that name the file are given the new format; **Opaque (over black)** strips the mask and removes the format field. The replaced movie and any changed descriptors are saved in your backups, a new file is recorded as created, so restoring the backup removes it, and a new asset report is generated (`GET /api/asset-report/movie-file?asset=<id>&source=<id>` gives the options and `POST /api/asset-report/movie-file` recreates the movie, with `path` and `moveKeys` for a new file).

Fonts (`.ttf`, `.otf`) are an asset type of their own. The report reads a font's format, family, style, version, and glyph count from the file, and for each `Font` entry that declares it, checks the entry's `chars` (ranges such as `[U+0020-U+00FF][U+20AC]`) against the font's character map: its `coverage` holds how many of the declared characters the font has and the first ones it misses. Control characters and unassigned code points are not drawn, so they are not checked. A `Font` entry of a bitmap font (a PNG atlas) keeps its `chars` and `size` without a check. GDA sync reports also list each declaring entry's type and id, and a `Font` entry's `chars` and `size`, so the Sync page can check both versions of a font. A game without descriptors has only supplementary assets. A report that cannot be generated, for example because of a malformed descriptor, is an error, and the library keeps showing the newest one.

RTFs (`.rtf`) are an asset type of their own, in the **RTFs** section. Despite the extension, an RTF is not Rich Text Format but a project of the RTF Tool, such as a game's help screens, which `Rtf` entries of `RssRtfsData.json` declare: JSON with pages, each with a resolution, a background image and text sections, rectangles with a text style and a text in each of the project's languages. An RTF is its whole folder: one asset, named by the folder that holds its `.rtf` file (usually `project.rtf`), whose `resource` and `resourcePath` are the folder's, with every file in it in `directory.files` (each with its path in the folder, type, size, modification time and image size), their total size and newest time, and the `.rtf` file's path in `directory.project`. It takes the status of its `.rtf` file and lists the entries that declare it. The files in its folder, such as its `data` images, video frames and `translations.xlsx`, are not assets of their own, nor guessed image sequences, unless a descriptor declares them; searching for one of their paths finds the RTF. A `.rtf` file directly in the game folder is listed as a file, since its folder would be the whole game. The report reads its tool version, languages and pages, how many images and videos its pages draw, its texts and styles, and the images and videos that its pages draw but that do not exist (`missing`, with `missingCount`), such as a background or an inline image whose file is not in the project's `data` folder. Paths such as `app:/data/rules.dds` are relative to the project's folder; a video is a folder of numbered frames. A `.rtf` file that is not such a project has an `rtfError`. A card shows the background of the first page that has one, a strip of every page's background to choose from, the number of pages, languages and files, and how many files its pages miss. The details draw the chosen page as the game does, approximately: the background and each section's default text (the one without tags) in its rectangle, alignment and style, in the language chosen, with inline images and a video's first frame, and smaller when it does not fit, as the RTF Tool draws it. The text is drawn with the app's font; a paytable figure, which the game computes, and a variable that the game fills in, such as `_serial_number_`, are outlined, and a variable that the project's `dynamics` name shows its value. **Text areas** outlines every section with its name. The details also list the pages with their resolutions, sections and backgrounds, which show a page when clicked, the missing files, and every file of the folder; the folder button opens the RTF's folder itself. The page layout comes from `GET /api/rss-sync/preview` for the `.rtf` file, read when the details open.

#### Views

Views are an asset type of their own, in the **ElementsList** section (named after `RssElementsListData.json`, which declares them): every `.json` file in the game's `v` folder, such as `v/1920x1080/BetBarView.json` or `v/1920x1080/SwButtons/InfoSwButtonView.json`, except the `*Data.json` descriptors kept there. The game's view elements (`GameVideoCtrl/ViewElements`) draw a view: a list of elements, drawn in order on a screen of the resolution its folder names (1920 × 1080 when none does). `RssElementsListData.json` declares the views, so their cards say which `Element` entries load them; a view that no descriptor declares is supplementary. An element names its resources by id, which the game's descriptors declare; of several entries with one id, the one for the view's resolution is used:

| Element | Drawn as |
| --- | --- |
| `Image` | Its image (`rssKey`, or the first of `rssKeys`), cut to its `source` rectangle |
| `Button`, `ToggleButton` | Its first image, the idle state; its `touchArea` is outlined in the details. A button without images, or with only `DUMMY_AREA`, is a touch area alone. |
| `Anim` | Its image sequence, played in the details and drawn with its first frame in cards; a movie is not drawn |
| `Text` | A sample text in its style's font and size, since the game fills in its text at runtime; its `fitBox` is outlined with its id |
| `Rtf` | The background of the RTF's first page that has one |
| `Dummy` | Nothing: a hidden point, which the details mark with a cross |

Each element is placed as `BaseElement::GetTransform` places it: moved by its `alignment` (by its size) and its `pivot`, scaled (`scale`) and rotated (`rotation`, degrees) around its pivot, at its `position`, tinted and faded by its `color`. A `hidden` element is drawn only on request. An `Image` or `Anim` without an id gets its image at runtime, so it draws nothing here without missing anything. A `Text` element is drawn as the game's `TextElement` draws it, with a sample text: in the font that its text style's `font_id` names, at the style's `size`, tinted and faded by the element's `color`, aligned by the text's own size, and, larger than its `fitBox`, shrunk uniformly into it around the box's point that its `alignment` names; a `Vertical` one is a column, one character under another. A font is a TrueType or OpenType file, drawn with Pillow, or an image font: an image of glyphs, one for each character its `chars` declare, in order, cut as the C++ game's `video_ctrl` cuts them (each from a cyan pixel of the first row up to the next, that pixel's column included, the font's `size` tall below that row), scaled by the style's size over the font's; an image font draws only the characters it has. Unless one is given, the sample suits the font: `1 234.56` in one with a decimal point, such as the credit and win fonts, and `10` in one of digits alone, such as a counter's. In the details, **Sample text** draws another in every text (empty for the one that suits each font), and **Texts** turns them off; the elements list says what each text draws. A style whose font is not declared, or whose font file does not exist, is a missing resource. The preview and the elements take the sample as `text` (an empty one draws no text), and `GET /api/rss-sync/view-text` draws one element's text alone, for a moved text element. The details play each `Anim` whose image sequence has more than one frame as the game's `ImageSeqElement` plays it: a frame every `frameTime` milliseconds, `loopCount` times (the element's own `loopCount`, or else the sequence's; `0` repeats forever, each loop after the first starting at frame `loopTo`), each frame placed by its own size and faded by the element's alpha (its color's red, green and blue are not applied to the frames). **Pause** stops the animations and **Replay** plays them again from their first frames; one that plays a set number of times stops on its last frame. To keep each animation over and under the elements around it, the backend draws the view's still elements in segments (`segment=N` of the preview: segment 0 the elements before the first animation, segment N those after the Nth), and the browser draws each animation's frames between them, from `GET /api/rss-sync/view`, which lists each `Anim`'s frames, how they play and its `placement`. The whole render shows until every segment has loaded, and an animation shows its first frame until its frames have loaded. Cards draw the first frame. The backend composes a view into a PNG image (`GET /api/rss-sync/preview` with `width`, `hidden`, `crop` and `segment`), keeping decoded images and renders in memory, and reads only images inside the workspace's folders. A card shows the part of the screen the view draws on, with its name, its elements by type, and how many elements name resources that cannot be found. The details draw the whole screen at the view's size over a checkerboard where the view is transparent, with **Elements** to outline every element (missing ones in red), **Hide text names** to keep the text areas outlined without their names, **Hidden elements** to draw the hidden ones too, and the list of elements, from `GET /api/rss-sync/view`, which outlines the element clicked. As the game shows several views at once, the Asset library's view cards have a check box: select two or more views and **Show together** opens one dialog that draws them on one screen, in the order they were selected, the first at the bottom (each card shows its place), with a chip per view to hide it or draw it higher or lower, its own list of elements, and a table of the views. Only views open together; any other asset opens on its own. A view that a descriptor the game includes declares in another folder, such as `../common/features/responsible_gaming/v/1920x1080/ResponsibleGamingSetupView.json`, is a view too, and is drawn with the game's descriptors, which name its files from the game folder. In the Asset library, a view's details (and **Show together**) also move its elements. Drag an element on the screen: the one drawn on top moves, unless an element picked in the list is under the pointer, which then moves though another covers it; with Shift it moves only across or only up and down. Or change its position in the list of elements: click x or y to type the exact number (Enter or leaving the field keeps it, Escape restores it), press Up or Down in the field to step it by 1 (10 with Shift), or drag the number, left and right for x and up and down for y, a view pixel per screen pixel (10 with Shift). A moved element is drawn where it is moved to, outlined in orange and marked in the list, the browser drawing it between the segments of the other elements like an animation (`cuts` names the elements a segment is cut at), tinted and faded by its `color`. **Undo** (Ctrl+Z) takes back the last change, **Discard** all of them, and **Save** writes the positions into the view's file (`POST /api/rss-sync/view-positions` with the layout's `revision`): only the `x` and `y` numbers change, and an element without a `position` gets one after its last member, laid out like its other members, so the rest of the file stays as it is. The file it replaces is saved in your backups, the activity records the edit, and a view changed on disk since its details opened is refused. Only the views of the game's resources folder can be edited, and closing the details with moves that are not saved asks first. A report keeps each view's `view` facts (`name`, `resolution`, `elements`, `types`, `hidden`, `images`, `missing`, `missingCount`), or a `viewError` when the file is not a view. In the GDA sync a view is compared by name and SHA-256 like any file, and a different view's row also has `gdaView`, the facts of its closest GDA file, which the Sync page draws beside it.

### Move assets and rename RssKeys

Asset cards and details have **Move**. The compact guided dialog starts with a destination folder and an editable
file or RTF folder name. **Review changes** opens the second step; **Back** keeps the destination and name so you can
adjust them before applying. The preview lists
file copies, moves or reuse of identical files, every descriptor edit, and warnings or blockers. Apply changes all
matching declarations, including audio samples and every sequence frame; `{N-M}` templates stay templates. An RTF
moves with its whole folder so its `app:/` paths keep working. A target with different contents, split sequence,
unsafe path or a file named by `resource_paths` blocks the operation.

Moving a sequence updates its frame paths and every Image or other descriptor entry that points to one of those frames.
For example, moving `Bell_{00000-00049}.dds` updates an Image pointing at `Bell_00000.dds` to the same destination;
the Image id and the sequence's timing and loop settings stay the same.

The move dialog browses the game's actual folders, including empty ones: the scrolling path breadcrumbs jump to any
parent, and the compact **Open subfolder** dropdown goes one level deeper. **Browse destination folder** opens a native
folder chooser starting at the game folder and uses the selected folder as the destination; cancel keeps the current
path. On Linux it uses Zenity or KDialog. Only folders inside the game can be selected. **Game folder** selects the root.
The **Target folder** field is always visible for
entering a new relative path. A single file's or RTF folder's current name is already filled in, ready to edit a prefix or suffix.
The dialog keeps a fixed size with a scrolling body and visible footer actions on both steps.
`GET /api/asset-report/move/folders?path=<relative path>` lists the immediate child folders without following links.
`POST /api/asset-report/move/browse` returns the selected game-relative path, or `null` when the chooser is cancelled.

Version 8 distinguishes **Common** from **Other game**. Other-game assets use the `other-game` scope; the summary's
`otherGame` counts them. Their details warn that the other game can change independently and offer **Copy into this
game…**. **Copy all into this game…** on a folder line keeps its subfolders inside this game and updates all of its
references. Files from outside the game are always copied. A game file used by a sibling game is also copied, with
a warning, to preserve that game's references. Common descriptors and other common files are never edited; the
preview blocks such changes and lists games that include the file's folder.

Each named **Loaded by** entry has **Rename RssKey**. The preview renames every variant of that kind and checks view
`rssKey`/`rssKeys`/`rssStyleId`, text-style `font_id`, and exact JSON string values in views, idata and included feature
folders. Optional value matches can be excluded. Same-kind collisions and common-file references block a rename.
Whole-word matches in `.ini`, `.csv`, `.xml`, `.lua` and `.txt` are warnings and remain unchanged. The game's source
code is not checked, so review its references separately.

Both operations reject a stale preview and save one operation under **Backups**. Restore puts edited descriptors
and moved files back, and deletes copies created by the operation only if their contents still match; changed copies
are kept and reported as failures. Failed apply writes roll back the files already written. The asset report and
GDA comparison refresh after applying; the details follow the moved asset.

API: `POST /api/asset-report/move/preview` and `/move` take `{assets?: [id], folder?: path, target, name?}`; choose
assets or one folder. An empty target preserves the original subfolders when copying a folder into the game.
`POST /api/asset-report/rename-key/preview` and `/rename-key` take `{kind, key, newKey, excluded?: [referenceId]}`.
Apply also requires the preview's `fingerprint`. Preview is read-only; all four endpoints use the usual session guard.

### Image metadata and generation

**Game → Image studio** in the sidebar opens a full-page studio; **Image metadata…** in an Image/ImageSeq's details opens the same tools in a popup for that asset. **Describe**
image assets with a local or remote LM Studio vision model: it writes a description, scene, objects, tags and the text in
the image. The backend Python package `egt_gda_sync.images.metadata` adapts the vision client (`ImageDescriber`),
metadata format and stable-diffusion.cpp runner from the sibling `image-analyzer` project. It also decodes DDS
(including BC7) to PNG for vision input. Width, height, transparency and the original file's SHA-256 come from the
image, rather than the model. Supported inputs are DDS, PNG, JPEG, WebP, BMP, TGA and TIFF.

The **Metadata** tab filters the assets by asset type (Images / ImagesSeq), by metadata (**With metadata**: those
with a metadata file, drafts included; **Without metadata**: those without one), by asset status, by folder
(including its subfolders), and by name. **Tree view** groups images and animations into collapsible
folders; common or other-game assets appear under **Shared resources**. **List view** keeps the full paths visible.
Use Expand all / Collapse all or the arrow keys to browse the tree; searching opens matching branches. Filters stay
set when switching studio tabs. Filtering an open image out keeps its editor and unsaved changes available.
A folder lists the matching images in it and its subfolders, even while collapsed. The separate arrow expands or
collapses a folder without changing the listed folder. Space or Enter chooses the focused row; the arrow keys navigate
and expand or collapse folders.

Click an image in the asset list to select it and open its metadata. **Ctrl+Click** (**⌘+Click** on a Mac) adds an
image to the selection or removes it, and **Shift+Click** selects the listed images from the one clicked last to the
one clicked now (**Ctrl+Shift+Click** adds them to the selection). The selection stays across filters and layouts;
the list says how many selected images the filters hide. With several images selected, the editor shows them as a
grid of thumbnails, in the asset list's order, without the **Metadata file** switch; clicking a thumbnail selects that
image alone. As the editor is hidden then, selecting several images asks before discarding unsaved edits.
**Describe** queues one job for each selected image whose source exists, one after another in the list's order; when
some already have metadata files, it asks first, offering to describe them all again or to skip them. **Generate
images** queues one image for each selected image with saved metadata, including image drafts, and follows **Replace
existing…**. Metadata counts refresh after saving metadata or completing a Describe job.

Metadata is UTF-8 JSON in the app-data folder, never in the resources folder. Each resources folder has a metadata
store there, `image-metadata/<folder name>-<path hash>/`, that mirrors its layout: `<resources>/game/bell.dds` is
described by `image-metadata/resources-1a2b3c4d5e6f/game/bell.dds.json`. The hash of the folder's path separates
resources folders with the same name, and workspaces that share a resources folder share its metadata. **Metadata
file** shows the file's path, with buttons that open it in VS Code or open its folder.

Selecting an image or animation loads its metadata file when it has one; otherwise the editor starts a draft with the
image's dimensions and transparency. The structured editor shows description, scene, objects, tags, OCR text and
provenance, and edits **Output resolution**, **Model render resolution**, transparency and an optional **Generation
prompt**. An empty custom prompt uses the description and scene. Render sizes are multiples of 32; generated PNGs are
resized to the exact output size. **Save metadata** works without a model. The file keeps the image-analyzer schema,
including the name of its `analysis` object, which holds what Describe wrote, so files can be copied between the
projects. Saving refuses a stale revision instead of overwriting another edit.

**Describe** on an image or animation that already has a metadata file asks first, in a confirmation popup that names
the file. Confirming replaces the file when the model finishes, including its generation prompt and render resolution,
whatever **Replace existing…** is set to, and discards unsaved edits; **Cancel** queues nothing. Without a metadata
file, **Describe** starts at once.

An ImageSeq has **one description and generation prompt for the entire animation**, with one JSON file in the store's
`<game>/.asset-metadata/sequences/<asset-id>.imageseq.json`. Its metadata includes the ordered frame list, source
rectangles, range paths, timing and loop settings. Each animation has its own metadata even when it shares DDS files
with another animation or an Image. A separately declared Image still has its own metadata file.

**Describe** on an animation submits one model request containing a chronological contact sheet of up to 12
representative frames, evenly covering the animation and including its first and last frame. Atlas frames are cropped
to their declared source rectangles before they are described. The model is asked for one description of the subject,
appearance, motion and changes over time; sampled frame indices are recorded. Long animations are sampled, so short
events between samples may need manual description. Describe creates no per-frame metadata files and never edits the
descriptor. The editor shows this one animation entry, its representative frames, and shared description/prompt.
Output sizes start with the first frame's dimensions. Generating from animation metadata creates one still PNG from
its shared prompt; it does not synthesize an animated sequence. **Describe** / **Generate images** with several images
selected submit one job per selected image or animation; repeated selections of the same asset are deduplicated.

**New image metadata** creates metadata for an image path relative to the game folder, even when that image does not
exist yet. Enter a prompt and sizes, then **Generate image**. The editor stays open so more render scales can be queued.
Each generation captures its metadata and model settings at submission. Different scales or prompts create separate
jobs and retained PNGs in the store's `<game>/.asset-metadata/generations`; **View** opens that job's result. The common generated PNG
beside the metadata follows the latest successful generation. Repeating the same settings keeps the existing result
unless **Replace existing…** is enabled. The original source image stays intact;
the generated result is `bell.dds.json.generated.png`, viewable in the studio. **Keep original** also saves the model's
unresized PNG as `bell.dds.json.generated.original.png`. New drafts can be reopened from the studio before an asset
report includes their generated images. The per-submission **Replace existing…** checkbox controls regeneration;
otherwise existing outputs are skipped. Failed or cancelled jobs preserve existing output.

**Generation queue** is one persistent worker for the entire Library, across workspaces. **Cancel All** cancels all
queued jobs and requests cancellation of the running job in the current workspace, keeping completed history and other workspaces' jobs.
**Clean** clears finished jobs (succeeded, skipped, failed or cancelled) from the current workspace's list. Queued and
running jobs, generated images, and saved configurations are kept; cleared rows stay hidden after a restart. Describe and
image generation never run concurrently. Pending jobs with the current operation type and model settings are
drained together before switching types, reducing vision/diffusion model switches. Jobs capture their workspace,
input revisions and settings when submitted. Changing workspaces or settings does not redirect queued work. Generation
uses its captured metadata, so later prompt or size edits can be submitted independently. Changing source pixels or
animation inputs still invalidates the queued result; Describe also refuses to replace metadata edited after submission.
Cancel stops a queued job immediately; an active vision request discards its
result on return, and an active diffusion runner is terminated. Leaving Image studio or closing an asset popup keeps work running. On application
restart, queued jobs resume and interrupted jobs are marked failed for explicit retry. Queue history is stored in
`image-jobs.json` in the app-data folder, retaining the newest 1000 completed jobs.
Each queued Describe or generation job also saves its execution configuration in the store's
`<game>/.asset-metadata/jobs/<workspace-hash>/<job-id>/config.json`. The hash separates workspaces that share a game folder.
The worker reads that file, including captured model settings, generation metadata and animation inputs. **Generate**
on a skipped job reuses that saved configuration, so later editor changes cannot alter its render size or prompt.
**Retry** also keeps the saved generation inputs, while accepting updated model settings to fix connection or model-path
errors. Jobs queued before metadata moved to the app-data folder cannot be resumed or retried: queued ones fail on
startup with a message to queue them again. Their generated results stay viewable.

Earlier versions saved metadata in the resources folder: `bell.dds.json` beside the image, and `.asset-metadata` in the
game folder. The first time Image studio opens a game, it copies the metadata files found there, with their generated
PNGs, into the store, never replacing a file already in it. The originals are kept: delete them, and the game's
`.asset-metadata` folder, once the studio shows your metadata.

Configure **Local models** once: LM Studio base URL and vision model, and installed diffusion, text encoder, VAE and
`sd-cli` paths. Defaults match `image-analyzer` (Qwen vision / Qwen-Image generation). Settings live in the app-data
folder's `image-analyzer.json`, with Describe's under `analysis`, the original project's key; `IMAGE_ANALYZER_CONFIG` selects a different file, including the original project's
configuration. Relative weights/executable paths resolve against that file. LM Studio authentication uses
`LM_STUDIO_API_KEY`. No model or runner is downloaded automatically. The runner must support Qwen-Image-2.1;
the matching VAE is required. Model unloading options are editable because they affect other local model clients.

**Remote models** has independent switches for **Remote LM Studio** (Describe) and **Remote ComfyUI** generation.
Disabled switches use the corresponding Local models configuration. The remote settings are stored under
`remote.analysis` and `remote.generation` in the same `image-analyzer.json`; existing configurations default to local.
For LM Studio, enter the other computer's API URL (including `/v1`), vision model, and timeout. Enable
[Serve on Local Network](https://lmstudio.ai/docs/developer/core/server/serve-on-network) on that computer.
Model loading and unloading are configurable; unloading other users' remote models is off by default.
If authentication is enabled, set `LM_STUDIO_REMOTE_API_KEY` before starting EGT GDA Sync, or configure a different
API key environment variable. Only the variable's name is stored, not its value.

For ComfyUI, enter its reachable server URL (for example `http://your-host:8188`), then paste a workflow from
**File → Export (API)**. The workflow selects the model, weights and custom nodes installed on that computer.
Configure the positive **Prompt node ID** (`text` input), **Size node ID** (`width` and `height` inputs), optional
**Sampler node ID** (`steps`, `cfg`, and `seed` or `noise_seed` inputs), and **Output node ID** that returns images.
Defaults `6`, `5`, `3`, and `9` match ComfyUI's standard basic workflow; use the IDs in your own export.
Leaving Sampler node ID empty preserves its workflow settings. Otherwise the configured steps, seed (negative for
random), and guidance scale override the sampler. Model render dimensions come from metadata; the downloaded image
is resized to its output dimensions. Transparency requires an RGBA-producing workflow, and **Keep original** also
saves its unresized PNG. Optional Bearer authentication uses `COMFYUI_API_KEY` or the configured environment variable.
Requests are sent by the backend, using ComfyUI's [prompt, history, and view routes](https://docs.comfy.org/development/comfyui-server/comms_routes).
Cancelling or timing out removes only this prompt from the remote pending queue. A running remote workflow can
finish on its server, but its result is discarded; other users' running workflows are never interrupted.
Queued jobs retain the connection and workflow settings captured at submission. No request is sent merely by saving settings.

API: `GET /api/image-studio/catalog?asset=<optional id>`, `GET /metadata?file=<image path or sequence key>` and `POST /metadata`
with `{file, metadata, revision}`; `POST /open-metadata` and `POST /open-folder` with `{file}` open the metadata file in
VS Code or its folder; `GET /jobs`, `POST /jobs` with `{kind: "metadata" | "image", assets?: [id],
files?: [image path], overwrite?: false}` (`metadata` is Describe), and `POST /jobs/cancel` with `{id}` or `POST /jobs/cancel-all` for the current workspace; `GET /settings` and `POST /settings`
with `{settings}`. These paths share the `/api/image-studio` prefix. `GET /generated?file=<image path>` serves the
result PNG. Animation entries use the catalog's `sequence:<asset-id>` key in place of an image path;
`GET /sequence-preview?file=<sequence key>` serves their contact sheet. Mutations use the usual session guard. Images are read
inside workspace resources without links; metadata, generated images and job configurations are written only in the
metadata store, also without links. New drafts are images of the game folder.

### Report versions

Each report file holds the `version` of the format that wrote it. The app reads earlier versions. To get the latest report features after an update, use **Re-sync** on Sync and **Rescan** in the Asset library for each workspace.

#### Sync report

GDA sync reports are at version 7. The Sync page's **Re-sync** writes a new one.

| Feature | Added in version | With an older report |
| --- | --- | --- |
| Views (the `.json` files of the game's `v` folder) compared with the GDA, with what they and their GDA files draw (`view`, `gdaView`), drawn on their cards and in their details | 7 | No views on the Sync page. |
| Images matched by their contents: each image's `imageMatch`, with its probability, match type and possible matches of any name, shown as possible matches on its card | 6 | No possible matches: a renamed copy of an image is only **missing**. |
| Each same-named GDA file's `match`: the probability that it shows the same picture and every algorithm's value (SHA-256, pixels, pHash, dHash, SSIM, SIFT, CLIP, DINOv2), shown on its card and in the details | 6 | No probabilities; the details list no image matching. |
| An image's GDA images on one line on its card, one of which is chosen to sync from; without a choice, Sync and its details use the most likely one; a missing image can be synced from a chosen image | 6 | An image is synced from its closest same-named GDA file, and a missing image cannot be synced. |
| Same-named GDA files in equally close folders ordered by probability | 6 | Equally close ones are ordered by path. |
| The run's image matching settings in `workspace` (`multithreading`, `use_gpu`, `image_match_threshold`) and its `imageCompare`, shown in **Sync history** and **Sync in progress** | 6 | No image matching settings. |
| An RTF as one row, its folder, compared file by file with the closest GDA folder and synced as a whole, with the pages of both | 5 | Each file of an RTF's folder is a row of its own, and the ones that no descriptor declares are supplementary. |
| Each declaring entry's `type` and `id` in `requiredBy`, shown in **Declared in** | 4 | Only the descriptor and line. |
| A `Font` entry's `chars` and `size` in `requiredBy`: the Sync page checks the game and GDA fonts against the declared characters | 4 | Run **Re-sync** to check the declared characters. |
| An image sequence as one row with its frames: sequence cards and their playback on the Sync page | 3 | Each frame file is a row of its own, so counts in **Sync history** drop once at the first version 3 run. |
| The run's settings kept only in `workspace` | 2 | Version 1 also repeats them at the top level. |

#### Assets report

Asset reports are at version 9. The Asset library's **Rescan** writes a new one.

| Feature | Added in version | With an older report |
| --- | --- | --- |
| Inferred animations include matching frames also declared as standalone Images | 9 | Declared still frames are excluded from inferred animations; rescan to include them. |
| Common and other-game folder kinds and scopes, with the summary's `otherGame` count | 8 | Other games are grouped as shared folders; rescan to enable **Copy all into this game…**. |
| Movies as their own type, with frame dimensions, frame rate, duration and codec | 7 | Movies are other files. |
| The summary's `sections`: the counts of the sidebar's **Images** and **ImagesSeq** | 6 | The sidebar counts image sequences as images and shows 0 for **ImagesSeq**, though both sections list the right assets; the library notes that the report is out of date. |
| The `folders` the assets are in and each asset's `folder`: the library's folder lines and folder filter | 5 | Only the Game path is shown, and it does not filter; the library notes that the report is out of date. |
| The declared views of other folders, such as those of an included feature, as views | 5 | They are other files. |
| Views as their own type, in the **ElementsList** section, drawn as the game draws them, with their elements and the resources they miss | 4 | Views are other files, and a view that no descriptor declares is not listed; the library notes that the report is out of date. |
| RTFs (`.rtf`) as their own type, in the **RTFs** section: each RTF's folder is one asset, named by the folder, with every file in it | 3 | `.rtf` files are other files, and the files in an RTF's folder are assets of their own, mostly supplementary; the library notes that the report is out of date. |
| An RTF's tool version, languages, pages with their backgrounds, and the images and videos its pages miss | 3 | No pages in cards; the details show the file only. |
| Fonts as their own type, in the **Fonts** section | 2 | `.ttf` and `.otf` files are other files; the library notes that the report is out of date. |
| A font's format, family, style, version, glyph count and the samples it draws | 2 | No font facts in the details. |
| Each `Font` entry's `coverage` of its declared characters: missing-character warnings and marks | 2 | No character check. |
| The game's asset inventory, shown in the **Asset library** | 1 | — |

Drawing a font with itself, in cards and specimens, needs no particular report version: the font file brings its names and samples when it is drawn. An RTF's pages in the details are read from the project file when they are drawn, so its text shows the file as it is now.

### Packaged applications

**Packaging copies `config/workspace.json` to `dist/workspace.json`**, beside `egt-gda-sync` or `egt-gda-sync.exe`. Configure the source file before running `python scripts/package.py`. Each packaging run refreshes the copy. Distribute or move the executable and this configuration together, and adjust folder paths for the destination machine. Both targets share `dist/workspace.json` when they are built together.

The packaged application always loads `workspace.json` beside the actual executable, even when launched from another folder or through a symlink. Saving Workspace settings updates that same file; manual edits take effect on the next launch. The launcher prints the active configuration path. Invalid JSON or invalid folders stop startup with an explanation.

`EGT_GDA_SYNC_HOME` controls the data directory, over `config.working_path`. For project launches it also selects `<EGT_GDA_SYNC_HOME>/workspace.json`; packaged executables continue to use the configuration beside them. If a packaged configuration is missing, the app recreates it from saved settings or a new demo. The executable directory must be writable to save settings.

## File behavior

Sync is one-way: GDA → Game (`gda_path` → `game_path`). Relative subfolders and original file bytes are preserved. File size and SHA-256 contents determine whether a Game file matches. Copies use temporary files in the Game folder and an atomic rename. GDA changes during copying are rejected. Existing Game files are backed up before replacement. GDA files and extra Game files are never deleted. Earlier versions copied the other way, from `game_path` to `gda_path`: check the direction before syncing with a configuration written by one of them.

History, demo files, and backups use the working folder that `config.working_path` names (see [Workspace configuration](#workspace-configuration)), or these default data directories:

- Linux: `${XDG_DATA_HOME:-~/.local/share}/egt-gda-sync/`
- Windows: `%LOCALAPPDATA%\EGT GDA Sync\` (normally `C:\Users\<user>\AppData\Local\EGT GDA Sync\`)

Both use this layout:

```text
<app-data>/
├── workspace.json          # Legacy settings / project EGT_GDA_SYNC_HOME overrides
├── activity.json
├── dev.json                # Processes of a running scripts/dev.py session (dev-frontend.json / dev-backend.json for one part); always in the default data directory
├── sync-reports/<workspace-id>-<unix-timestamp>.json
├── asset-reports/<workspace-id>-<unix-timestamp>.json
├── compare-cache.sqlite3   # The GDA sync's file hashes, image features and pair results; safe to delete
├── view-layout-image-cache/   # Decoded DDS images the view-layout skill's helper keeps between its calls, pruned to 1 GB; safe to delete
├── demo/gda/               # The demo's GDA folder: where its files are copied from
├── demo/game/              # The demo's game folder: where they are copied to
├── backups/<operation-id>/<relative-file-path>
└── backups/<operation-id>.json    # The operation's record: when, what, the workspace and the folder it changed
```

The **Backups** page lists and restores the files that operations replaced or deleted; see [Backups](#backups). Set `EGT_GDA_SYNC_HOME` to use a different app data directory; `config/workspace.json.template` shows the configuration format. The GDA and Game folders must be separate; nested roots are rejected. A folder that does not exist does not stop the app: Workspace settings warns about it, no assets are listed for a missing GDA folder, and syncing or opening a missing folder is refused until it exists (the app never creates a folder itself). Symbolic links (and Windows junctions) are skipped. Hidden files and folders are skipped: names starting with `.`, and on Windows also items with the Hidden attribute. The demo supports up to 10,000 files per workspace.

DDS previews decode the first surface and mip of **DXT1, DXT3, DXT5, RGB24, RGB32, and DX10 BC7 (UNORM / sRGB)**. Other DDS formats remain available for syncing, with a clear preview-unavailable message. DDS previews are limited to 16 megapixels, and all previews to 64 MB. BC7 is decoded by Pillow's C decoder, with the same pixels as the app's NumPy decoder, which takes over when Pillow cannot decode. Preview PNGs are compressed lightly, since the browser is local. A preview of an image, DDS texture, audio file or font has an `ETag` made of the app version and the file's modification time and size: the browser keeps it, and asks again only whether the file changed, which needs no decoding. The server keeps up to 256 MB of decoded DDS textures and movie thumbnails in memory, the least recently used dropped first. Demo model thumbnails are illustrations; arbitrary 3D files are copied but not rendered. Material/audio files use type thumbnails. Browsers play only H.264, VP8, VP9 and AV1 movies: a movie of another codec, such as an MPEG-2 `.mpg`, an MPEG-4 Part 2 or an H.265 one, plays in the details and on the Play page from an H.264 copy that FFmpeg makes on its first request for each version of the file, in the app data folder's `movie-copies`; the copy keeps its frames, their timing and their layout, and the copies of a movie's older versions are removed.

The server binds only to loopback. Write operations require a per-process session token; foreign hosts, cross-site browser requests, and request bodies over 128 KB (over 6 MB for a text file saved in the asset library) are rejected. This is an app for a trusted local desktop, with no account or cloud service.

### Backups

Every operation that changes game files saves each file it replaces or deletes before changing it: syncs and cleanups on the Sync page, and moving view elements and declaring assets in the Asset library. Each operation keeps its files in a folder of its own, `backups/<operation-id>/`, at their paths relative to the folder it changed (the workspace's resources folder, so they start with the game folder's name), with a record beside it, `<operation-id>.json`: the date, the action (`sync`, `cleanup`, `edit` or `restore`), its message, the workspace, that folder, and whether each file was replaced or deleted.

The sidebar's **Backups** page lists the operations, newest first: the selected workspace's, or with **All workspaces** every workspace's. **Files** opens an operation's files, each with what the operation did to it and how it is now: the same as its backup, changed since, or not there. **Restore all**, or a file's **Restore**, copies the backups back where they were after a confirmation (`POST /api/backups/restore`, with an operation's `id` and optionally its `files`). Each file there now is saved in a backup of its own first, a `restore` operation, so a restore can be restored too; a file that is the same as its backup is skipped, and a file the operation deleted is created again with its folders. Restoring files of the selected workspace compares it again. Backups saved before these records are listed too: when all their paths start with a workspace's game folder they are that workspace's, and otherwise they cannot be restored, since where they belong is not known. `GET /api/backups` lists the operations and `GET /api/backups/<id>` an operation's files. Backups are never deleted automatically; the page shows their folder.

## Development

Requires Python 3.10+ (developed and tested with 3.12) and Node.js 20.19+ with npm (Node is only needed to build the interface).

Create a Python virtual environment:

```bash
python3 -m venv .venv
```

Activate the virtual environment on Linux or macOS:

```bash
source .venv/bin/activate
```

On Windows, activate it in Command Prompt:

```bat
.venv\Scripts\activate
```

Install the project and its development dependencies:

```bash
pip install -e ".[dev]"
```

To match images with the GPU algorithms (`use_gpu`), also install the `gpu` extra, torch and transformers, which needs a CUDA GPU (on Windows, install a CUDA build of torch from [pytorch.org](https://pytorch.org/get-started/locally/) first):

```bash
pip install -e ".[gpu]"
```

Build the Vue interface into `egt_gda_sync/static`:

```bash
python scripts/build.py
```

Start the backend and open the app in your browser:

```bash
python -m egt_gda_sync
```

Start the Vite dev server and backend with automatic reload on code changes. The browser is **not** opened automatically; open the development UI (the Vite port, e.g. **http://127.0.0.1:5174**) in your browser:

```bash
python scripts/dev.py
```

`start` is the default action. End a running session from another terminal with:

```bash
python scripts/dev.py stop
```

`stop` waits for the backend and Vite to exit and warns when a port is still in use.

Name a part after the action to start or stop only the frontend (Vite) or only the backend, for example in two terminals:

```bash
python scripts/dev.py start backend    # same as the PyCharm run configuration; options such as --no-open reach the backend
python scripts/dev.py start frontend   # npm ci, then Vite
python scripts/dev.py stop frontend    # also stops the frontend of a session started with plain start
python scripts/dev.py stop             # stops every running part
```

On Linux and macOS, `scripts/start_backend.sh`, `scripts/start_frontend.sh`, `scripts/stop_backend.sh` and `scripts/stop_frontend.sh` run these commands with the project's `.venv` Python and set `PORT=3457`, `VITE_PORT=5174`, `EGT_GDA_SYNC_DEV=1` and `PYTHONUNBUFFERED=1` (`scripts/dev_env.sh`). These ports override `workspace.json`; edit `scripts/dev_env.sh` to change them.

### Debugging in PyCharm

Open the project folder in PyCharm and set the Python interpreter for the `egt-gda-sync` module to the project's `.venv` (`.venv/bin/python` on Linux or `.venv/Scripts/python.exe` on Windows), with `.[dev]` installed. Select the shared backend run configuration (`egt-gday-sync`) and click **Debug**. It runs `python -m egt_gda_sync` from the project root with `EGT_GDA_SYNC_DEV=1`; set breakpoints in `egt_gda_sync/`.

Enable **Attach to subprocess automatically while debugging** in **Settings → Build, Execution, Deployment → Python Debugger** so breakpoints work in the backend worker after each reload. See the [PyCharm debugger settings](https://www.jetbrains.com/help/pycharm/debugger-python.html).

For the development UI, run `npm --prefix frontend ci` once and `npm --prefix frontend run dev` in a separate terminal, then open the URL printed by the backend. Stop any existing backend or `scripts/dev.py` session before debugging. Closing a browser tab keeps the development backend running; use PyCharm's **Stop** button to end it.

### Debugging in VS Code

Open the project folder in VS Code, install the recommended Python/Python Debugger extensions, and use **Python: Select Interpreter** to select the project's `.venv` (with the development dependencies installed above). Install Chrome for browser debugging; Vue - Official is also recommended for editing Vue components.

In **Run and Debug**, select **Development: backend + frontend (Chrome)** and press **F5**. This runs `scripts/dev.py start`, including `npm ci`, and debugs the Python backend subprocess. Once the backend reports its development URL, VS Code opens Chrome with the browser debugger attached. Set Python breakpoints in `egt_gda_sync/` and frontend breakpoints in `frontend/src/` (`.vue` and `.ts` files). The URL follows `workspace.json` and the `PORT` / `VITE_PORT` environment overrides; no debug-specific ports are hard-coded.

Select **Development: backend** to debug the backend, and run Vite separately with `npm --prefix frontend run dev`. Stop any existing backend or `dev.py` session first. Both development launch methods watch Python files under `egt_gda_sync/` and restart the backend on changes, retaining its port and reloading workspace settings. VS Code attaches to the worker subprocess automatically. Vite handles frontend changes separately. Packaged executables never start the Python reloader.

Type-check the Vue code:

```bash
npm --prefix frontend run typecheck
```

Compile the Python application, scripts, launcher, and tests, then lint the application and scripts:

```bash
python scripts/validate_build.py
python scripts/validate_build.py --skip-install --json build/pylint.json
```

Validation uses the project `.venv` and installs `.[dev]` by default. Use `--skip-install` after setting up the environment. Pylint findings produce a nonzero exit status; `--json` also saves the raw lint report.

Run the filesystem, sync, image matching, API, lifecycle, DDS/BC7, packaging, and browser tests:

```bash
pytest
```

The image matching tests use a stand-in for the GPU. With the `gpu` extra and a CUDA GPU, `EGT_GDA_SYNC_GPU_TESTS=1 pytest tests/test_image_compare.py` also runs the real CLIP and DINOv2 models.

Build the executables into `dist/` (both on Linux, the Windows one on Windows):

```bash
python scripts/package.py
```

The build and development scripts run `npm ci` to install the frontend dependencies from the lockfile, including when `node_modules` already exists.

Browser tests need Playwright's Chromium once: `python -m playwright install chromium`. They run against the built interface in isolated temporary workspaces and verify offline rendering, search/filtering, DDS and BC7 previews, mobile layout, configuration, selected sync, full sync, persistence, session renewal, and application shutdown on page close. Screenshots are written to `build/preview-desktop.png` and `build/preview-mobile.png`. Run `pytest -m "not e2e"` to skip them.

### Standalone executables

```bash
python scripts/package.py                   # Linux: both executables (Windows with Wine); Windows: dist\egt-gda-sync.exe
python scripts/package.py --target linux    # On Linux: only dist/egt-gda-sync
python scripts/package.py --target windows  # Only dist/egt-gda-sync.exe (with Wine on Linux)
python scripts/verify_package.py            # Test the executable for the current OS
python scripts/verify_package.py windows    # On Linux: test dist/egt-gda-sync.exe under Wine
```

Executables are built with PyInstaller from `bundle/egt-gda-sync.spec`, as one file with the built interface embedded. Add `--skip-frontend` to reuse an existing interface build. PyInstaller cannot cross-compile, so on Windows the executable is built natively with the active Python environment, and on Linux the Windows build runs a Windows Python under Wine:

- The Windows CPython (3.12.10, from nuget.org) is pinned by SHA-256, and its packages are pinned to the versions in your Linux environment.
- NumPy and Python 3.12 need Windows APIs that Wine implements from version 11. If the system Wine is older, the build downloads the official WineHQ 11.0 packages for Ubuntu 24.04 (pinned by SHA-256 from WineHQ's signed package index) and unpacks them without installing anything system-wide.
- These downloads, the Wine prefix, and the Windows Python are cached outside the project in `${XDG_CACHE_HOME:-~/.cache}/egt-gda-sync-build` (override with `EGT_GDA_SYNC_BUILD_CACHE`). Later builds reuse them offline.

`verify_package.py` copies the executable to an isolated directory with a test `workspace.json`, launches from a different folder, and checks that the packaged settings load and save beside the executable. It also checks demo assets on the Dashboard, sync and backups, Asset library report generation and BC7 previews, persistence, refresh, and automatic process exit on page close, using isolated app-data directories (and an isolated Wine prefix). Windows verification on Linux uses Wine; a check on a real Windows desktop is still recommended before distribution.

### Launch options

```bash
./dist/egt-gda-sync --help
./dist/egt-gda-sync --no-open
./dist/egt-gda-sync --new-window
./dist/egt-gda-sync --kiosk
EGT_GDA_SYNC_HOME=/path/to/app-data ./dist/egt-gda-sync
PORT=4567 ./dist/egt-gda-sync
EGT_GDA_SYNC_NO_OPEN=1 python scripts/dev.py
```

`--new-window` opens the app in a new window of the default browser, which must be Chromium-based or Firefox (otherwise the page opens normally). `--kiosk` opens a new window full screen without browser controls (`--kiosk` of the default browser, which must be Chromium-based or Firefox; otherwise the page opens normally). Leave kiosk mode with Alt+F4, and closing the window stops the backend as usual. Launching a second instance reopens the running app on the same port. If another application occupies the port, EGT GDA Sync exits with an explanation. With `--no-open`, the backend waits for its first page before the page-close shutdown applies. The configured port and `PORT` override apply to both production and development; `scripts/dev.py` passes the resolved backend port to Vite's API proxy. The development UI, browser URL, and backend redirect use `vite_port` (or the `VITE_PORT` override).

On Windows, set environment overrides in PowerShell:

```powershell
$env:EGT_GDA_SYNC_HOME = 'D:\EGT GDA Sync Data'
$env:PORT = '4567'
.\dist\egt-gda-sync.exe --no-open
```

## Structure

```text
egt_gda_sync/    Python backend: FastAPI app, workspace sync, page lifetime, DDS/BC7 decoders, demo generator
  app/           HTTP API, uvicorn runtime, page lifetime, desktop integration
  workspace/     Asset library, paths, backups, asset reports, the report command, demo data
  sync/          GDA sync comparison, descriptor schemas and edits, background runs
  images/        Image matching, its cache and GPU algorithms, DDS/BC7/PNG decoding
  assets/        Fonts, RTF projects, and views
  game/          The files of the browser game: its project, JSON data and exports
  static/        Built Vue interface (generated by scripts/build.py; embedded in executables)
frontend/        Vue 3 + TypeScript interface (Vite), Chart.js charts, and app styles
  src/theme/     StarAdmin template SCSS (Bootstrap 4), compiled with the interface
  src/game/      The browser game: a TypeScript port of the C++ alpha_family game, in its structure
bundle/          PyInstaller specification and executable entry point
scripts/         Build, development, packaging, package verification, Ubuntu desktop installation
config/          Git-ignored workspace.json and the shared workspace.json.template
tests/           Backend, API and lifecycle tests; tests/e2e has the browser workflow tests
build/           Generated screenshots and PyInstaller work files
dist/            Generated standalone Linux and Windows executables with workspace.json
```

| Module | Responsibility |
| --- | --- |
| `egt_gda_sync/__main__.py` | Launcher: app-data location, port checks, single instance, opening the browser |
| `egt_gda_sync/app/server.py` | HTTP API, local-only request guard, session token, embedded interface |
| `egt_gda_sync/app/runtime.py` | uvicorn server that ends page streams before its graceful shutdown |
| `egt_gda_sync/app/lifetime.py` | Page-lifetime event stream and the two-second close grace period |
| `egt_gda_sync/workspace/library.py` | Scanning, hashing, safe paths, sync with backups, settings, activity, previews |
| `egt_gda_sync/sync/rss_sync.py`, `egt_gda_sync/sync/rss_jobs.py` | The GDA sync comparison and its background runs and report files |
| `egt_gda_sync/assets/views.py` | Views: their facts, the place of each element, and their renders |
| `egt_gda_sync/images/image_compare.py`, `egt_gda_sync/images/image_cache.py`, `egt_gda_sync/images/image_gpu.py` | Image matching by contents, its SQLite cache, and the optional CLIP/DINOv2 GPU algorithms |
| `egt_gda_sync/images/dds.py`, `egt_gda_sync/images/bc7.py` | DDS parsing and NumPy-vectorized DXT/RGB/BC7 decoding |
| `egt_gda_sync/workspace/demo.py` | Deterministic demo textures, DDS maps, models, materials, and audio |
| `egt_gda_sync/game/project.py` | The browser game's project (modules config, descriptors), JSON data and C++ exports |

DDS decoding follows Microsoft's [DDS header](https://learn.microsoft.com/en-us/windows/win32/direct3ddds/dds-header) and [block-compression](https://learn.microsoft.com/en-us/windows/win32/direct3d10/d3d10-graphics-programming-guide-resources-block-compression) documentation. The BC7 decoder and partition tables are adapted from [bcdec](https://github.com/iOrange/bcdec) under the MIT license; its copyright and license are retained in `egt_gda_sync/images/bc7.py` and the bundled application. Regression vectors cover all eight BC7 modes, all partition patterns, channel rotations, and index selectors.

The interface uses the SCSS of the [StarAdmin Free Bootstrap Admin Template](https://github.com/BootstrapDash/StarAdmin-Free-Bootstrap-Admin-Template) by BootstrapDash (MIT), compiled against Bootstrap 4.6 with Material Design Icons and Roboto; `frontend/src/theme/staradmin/README.md` lists its few changes.

## Vue views

The interface has the following page views in `frontend/src/views`:

| Vue file | Purpose |
| --- | --- |
| [DashboardView.vue](frontend/src/views/DashboardView.vue) | Workspace selection using [WorkspaceCard.vue](frontend/src/components/WorkspaceCard.vue), with the project usage guide above and combined statistics, charts, and file lists for all configured workspaces. Opening a workspace card selects it and opens Asset library. Inspecting a file selects its owning workspace. |
| [ViewLayoutView.vue](frontend/src/views/ViewLayoutView.vue) | **Game → View layout** (`viewLayout`), immediately after **Tools**. Choose Opus, Sonnet or Haiku (Haiku by default), then upload a PNG, JPEG or DDS preview and run Claude Code's `view-layout` skill with preview first and workspace id second. The selected model is passed explicitly to Claude Code for that run. The backend captures the actual model identifier from Claude Code’s session or main assistant responses and returns it for the execution summary; it shows a pending or unavailable state until a model is reported. The skill validates these inputs against the upload, then checks its execute conditions (`.claude/skills/view-layout/execute_conditions.py`: today, no uncommitted changes in the games repository) and stops without changing anything when one fails. Shows a one-sentence result (finished, stopped by an execute condition, or failed, with how many layout files changed), complete live output, every actual helper call's arguments, exit code and duration, plus total execution time, changed layout files (the game's views and IData, which the skill may change) and the final report, drawn as Markdown ([MarkdownText.vue](frontend/src/components/MarkdownText.vue), as text, never as HTML). Each run saves `helper-calls.jsonl` and `execution.json` alongside its preview in the app data folder's `view-layouts`. |
| [ImageStudioView.vue](frontend/src/views/ImageStudioView.vue) | **Game → Image studio** (`imageStudio`), after **View layout**. Full-page image and animation metadata editing, Describe/generation for one or several selected images, generation queue, and local/remote model settings. Uses [ImageStudio.vue](frontend/src/components/ImageStudio.vue), which also powers the per-asset metadata popup. |
| [AssetsLibraryView.vue](frontend/src/views/AssetsLibraryView.vue) | The sidebar's **Asset library** (`library`). Shows the newest asset report of the workspace (`GET /api/asset-report`), which its **Rescan** writes (`POST /api/asset-report`): the report file, its counts by status (which filter the assets when clicked), and the folders its assets are in, the Game path first, each on its own line, which show only that folder's assets when clicked, then the assets in grid or list form as [AssetCard.vue](frontend/src/components/AssetCard.vue) cards, with status filters, search by path, entry id or sequence, and the sidebar's sections (Images and ImagesSeq for textures, then the other types). A card shows the asset's preview, name, folder, size, status and the entries that load it; an image sequence plays its frames. Clicking an asset opens [AssetDetails.vue](frontend/src/components/AssetDetails.vue), a dialog like the Sync page's resource details: a large preview, what the status means, the descriptor entries that load the asset, its game path with buttons to copy it or open its folder, and its format, size, resolution, pixel format, mip levels and modification time; a sequence also shows how it plays and each frame. A font is drawn with itself, with each Font entry's declared characters, the ones it misses marked, its names and glyph count, and a card warns when a font misses declared characters. An RTF shows its pages: a card has a strip of them, and the dialog draws the chosen page in each language, with [RtfPreview.vue](frontend/src/components/RtfPreview.vue), and lists its pages and the files they miss. Escape closes the dialog. Views can be selected with their check boxes and shown together in [ViewsDetails.vue](frontend/src/components/ViewsDetails.vue), drawn one over another. Inspecting a file on the Dashboard opens the library with a search for its name. |
| [SyncView.vue](frontend/src/views/SyncView.vue) | The sidebar's **Sync** page (`pending`). Shows only the workspace's latest successful GDA sync report, never the library scan. Opens with the workspace section (name, the report file, the report's compared, not-in-sync, in-sync and supplementary counts, and the GDA and Game folders), then lists the report's **Different**, **Missing**, **Invalid** and **Supplementary** resources in report order as [ResourceCard.vue](frontend/src/components/ResourceCard.vue) cards, in the look of the Asset library's cards: the game file's preview, name, folder and the report's status, with status filters, search, and buttons to copy the game path or GDA path. A **Different** resource spans the row and shows each GDA file with its name as a card beside it, closest folder first; the first is the one Sync copies. A **Different** or **Missing** image instead shows, on one line, every GDA image that may show the same picture: its possible matches by content and its same-named GDA files, most likely first, each with its probability and match type, in cards of the game image's card size. Only the GDA images scroll sideways, right of the copy arrow. Clicking anywhere on an image's card chooses it, and clicking it again clears the choice; Left and Right choose the previous and next image; the copy arrow between the cards stays disabled until an image is chosen, then copies the chosen image, which also syncs a missing image. A GDA image with the game file's contents cannot be chosen, since copying it changes nothing. An image sequence is one card that plays its frames with [SequencePreview.vue](frontend/src/components/SequencePreview.vue): a frame every `frameTime` milliseconds, `loopCount` times (`0` repeats forever), each loop after the first starting at frame `loopTo`, showing only the `source` rectangle of a frame that has one. Its frames load when the card comes into view, and it plays only while in view; clicking the preview plays it again from the first frame. The card lists the sequence's files that are not in sync, and a **Different** sequence plays its GDA frames beside it. Clicking a card, or its details button, opens [ResourceDetails.vue](frontend/src/components/ResourceDetails.vue), a dialog like the Asset library's asset details: a large preview, beside the GDA file's when the GDA has one, what the status means, where the resource is declared, its game and GDA paths with buttons to copy them or open their folders, and the format, size, resolution, pixel format, mip levels and modification time of the game and GDA files side by side, with values that differ in red. An image sequence plays in the dialog, with its frame time, loops, the duration of one loop, the totals of its files and the status of each frame. **Sync this resource** asks to sync it, and Escape closes the dialog. An image's details show only the game image and one GDA image, with the image matching algorithms' values for the pair: the image chosen on its card, or else the most likely one, which **Sync this resource** copies. Left and Right choose the previous and next GDA image without closing the dialog, which then compares the game image with the new one (only the new image's file details are read), and the card shows the new choice. The file details come from `POST /api/rss-sync/details`, which reads only files inside the workspace's resources and GDA folders. An RTF is one card for its folder, with its pages and the files that are not in sync; a **Different** one shows the closest GDA folder's pages beside it, labelled with what Sync changes, and the other GDA folders that hold its `.rtf` file. Its details draw the game and GDA pages side by side, on the same page, compare the two projects, and list every file with what Sync does to it. Syncing an RTF makes the game's folder a copy of the closest GDA folder: it copies the changed files and the ones only the GDA has, and deletes the ones only the game has, unless a descriptor declares them, each replaced or deleted file saved in your backups. Deleting a **Supplementary** RTF deletes its whole folder, and removing an **Invalid** one's declarations removes the entries that declare its `.rtf` file. The check box of a card with an action selects it; a **Missing** card has none. Previews come from `GET /api/rss-sync/preview`, which serves only image, audio, and font files, and the page layout of an RTF (`.rtf`) as JSON, inside the workspace's resources and GDA folders. A font is drawn with itself by [FontPreview.vue](frontend/src/components/FontPreview.vue): a card shows "Aa" and a line of text once it scrolls into view, and offers to load a font larger than 2 MB instead of loading it; the details dialog is a specimen: the font's family and style, its alphabets and digits, a sample of each writing system it can draw (Latin Extended, Cyrillic, Greek, Arabic, Hebrew, Thai, Japanese, Chinese, Korean) and its currency signs, a waterfall of text to type from 12 to 72 px with the declared size marked, and each declared range, with the characters the font misses marked. The preview response's `X-Font-Facts` header names the samples the font can draw, so a card shows the font's own writing system. A different font shows the game and GDA versions side by side with the same text, and the table compares their names, glyph counts, and how many of each `Font` entry's characters they have, from `POST /api/rss-sync/details` with the entries' `chars`. **Sync all pending**, and **Sync selected** for a selection of **Different** resources, copy the GDA image chosen on each image's card, or else its most likely GDA image, the closest GDA file of any other file, or of each different frame of a sequence, over the game resource (`POST /api/rss-sync/copy`, with the chosen image of each image in `gdaFiles`; the backend refuses one that is not a candidate of the image in the report), back up the replaced file, and start a new comparison. For other selections the button reads **Remove declarations** (**Invalid**), **Delete selected** (**Supplementary**), or **Apply to selected** (several statuses), and a confirmation lists the resources by action before `POST /api/rss-sync/apply` applies them. Each resource is sent with the status it was selected with, and one that a newer report gives another status is refused. The sidebar's Sync badge counts the report summary's resources that are not in sync. Without a report it shows only a notice and Rescan. |
| [SyncInProgressView.vue](frontend/src/views/SyncInProgressView.vue) | The sidebar's **In sync** page (`rssSync`). Displays the resource comparison report with **In sync**, **Missing**, **Different**, **Invalid**, and **Supplementary** categories, scan progress, matching GDA paths, descriptor references, and DDS mip-level differences. An image sequence is one row with its id and how it plays, and its GDA files are summed up by folder. |
| [SyncHistoryView.vue](frontend/src/views/SyncHistoryView.vue) | Shows the workspace's settings and one card per saved report: its success or failure, duration, counts, and count changes between runs. Also lists file-copy operations, the files copied, and bytes transferred. |
| [SettingsView.vue](frontend/src/views/SettingsView.vue) | Configures the workspace name, GDA folder, and Game folder. Shows backup information and provides the stop-application action. |
| [GlobalSettingsView.vue](frontend/src/views/GlobalSettingsView.vue) | **Global settings** (`globalSettings`), the gear in the site header on the Dashboard. Edits the settings all workspaces share, which `workspace.json` keeps in its `config` section: the working folder (`config.working_path`, `GET`/`PUT /api/app-settings`). Shows the data folder in use, the folder the next start uses, and the configuration file, and provides the stop-application action. |
| [GameView.vue](frontend/src/game/GameView.vue) | The sidebar's **Play** page (`game`): the workspace's game in the browser, its info and topper screens, cabinet buttons and developer panel. |

[App.vue](frontend/src/App.vue) switches pages using `ui.view` from [workspace.ts](frontend/src/workspace.ts), without Vue Router. **AssetsLibraryView** browses the game's files; **SyncView** lists the report's resources that are not in sync and copies them; **SyncInProgressView** displays comparison results without changing files.
