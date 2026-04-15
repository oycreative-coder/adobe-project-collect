# Adobe Project Asset Collector

A Python script that collects only the files actually used by Adobe Premiere Pro and After Effects projects, compresses them into a ZIP archive, and keeps a log to avoid reprocessing.

## The Problem

When archiving an Adobe project, copying the entire project folder grabs everything — render outputs, auto-saves, cache files, duplicate media, footage from other projects — leading to bloated archives. The standard **File > Collect Files** workflow requires Premiere or After Effects to be open and linked, which doesn't scale.

This script solves that by:
1. Parsing the `.prproj` and `.aep` files directly to find only the assets actually referenced in the timeline
2. Searching your entire Mac (including external `/Volumes` drives) to locate those assets wherever they live
3. Packing only what's needed into a clean ZIP — nothing more

---

## Folder Structure

```
Done Proj/
├── Full/                        ← Drop your project folders here
│   ├── My Project/
│   │   ├── Footage/
│   │   ├── Audio files/
│   │   └── _Project/
│   │       ├── My Project.prproj
│   │       └── My Project.aep
│   └── Another Project/
│       └── ...
├── Collect/                     ← ZIPs and log are written here
│   ├── My Project.zip
│   ├── Another Project.zip
│   └── collected_log.txt
├── collect.py                   ← This script
└── README.md
```

---

## How It Works

### 1. Parse project files
- **`.prproj`** (Premiere Pro) — gzip-compressed XML. The script reads `<RelativePath>` and `<ActualMediaFilePath>` tags to get every linked asset.
- **`.aep`** (After Effects) — binary RIFX format. The script extracts plausible file path strings from the binary data.

### 2. Mac-wide file search
Paths stored in project files point to their original location on the editor's machine. The script builds a filename index across:
- The project folder itself
- `~/Documents`
- `~/Desktop`
- `/Volumes` (all mounted external drives)

For each referenced file, it tries:
1. Resolving the relative path from the project file's directory
2. Using the absolute path directly if it exists on this machine
3. Matching by filename across the full index (picks the closest match if duplicates exist)

### 3. Collect and ZIP
- Files inside the project folder are copied preserving their subfolder structure
- Files found elsewhere on the Mac are placed in an `_External/` subfolder inside the ZIP
- `_Render` / `__Render` folders are always excluded
- Cache files (`.cfa`, `.pek`, `.ims`, etc.) and video preview cache (`Rendered - *.mov`) are excluded

### 4. Log
`Collect/collected_log.txt` records every processed folder with a timestamp, file counts, ZIP size, and any warnings. A folder is never processed twice.

---

## Requirements

- **macOS** (uses `/Volumes` and `~/Documents` conventions)
- **Python 3.9+** — stdlib only, no `pip install` needed

---

## Setup

1. Clone or download this repo
2. Place your project folders inside `Full/`
3. Run the script:

```bash
python3 collect.py
```

ZIPs will appear in `Collect/` alongside `collected_log.txt`.

---

## Configuration

Edit the `CONFIG` block at the top of `collect.py`:

```python
# Set an explicit workspace path, or leave as None to auto-detect
WORKSPACE_PATH = None

# Name of the root folder (used when auto-detecting)
WORKSPACE_FOLDER_NAME = "Done Proj"

# Additional roots to search for linked assets
EXTRA_SEARCH_ROOTS = [
    "/Volumes",
    os.path.expanduser("~/Desktop"),
]
```

---

## Understanding Warnings

The log may show warnings for files that couldn't be found on any drive:

| Warning | Meaning |
|---|---|
| `www.iec.ch` or any URL | A web link embedded in the project — not a file, safe to ignore |
| `Rendered - xxxxxxxx.mov` | Premiere's video preview cache — auto-regenerated when you open the project, not real source media |
| A real filename | The file genuinely can't be found — check if the drive it lives on is mounted |

---

## What Gets Excluded

| Excluded | Reason |
|---|---|
| `_Render/` and `__Render/` folders | Final render outputs, not source assets |
| `.cfa`, `.pek`, `.ims`, `.xmp` files | Adobe cache/metadata files, regenerated automatically |
| `Adobe Premiere Pro Audio Previews/` | Audio waveform cache |
| `Adobe Premiere Pro Video Previews/` | Playback render cache |
| `Adobe Premiere Pro Auto-Save/` | Auto-save copies of the project file |
| `Adobe After Effects Auto-Save/` | Auto-save copies of the AE project |

---

## License

MIT
