#!/usr/bin/env python3
"""
Adobe Project Asset Collector
==============================
Scans a folder of Premiere Pro (.prproj) and After Effects (.aep) projects,
extracts every file actually referenced by each project, copies only those
files into a clean output folder, and compresses the result into a ZIP archive.

Features
--------
- Parses .prproj (gzip-compressed XML) and .aep (binary RIFX) to find
  exactly the assets each project uses — no spare or duplicate files.
- Searches the full Mac filesystem (including external /Volumes drives) to
  locate assets that live outside the project folder.
- Excludes _Render / __Render folders entirely.
- Skips Premiere/AE cache files (.cfa, .pek, .ims, etc.) and video-preview
  cache files (Rendered - *.mov inside .PRV folders).
- Preserves subfolder structure for files inside the project folder.
  Files found elsewhere on the Mac are placed in an _External/ subfolder.
- Deletes the temporary unzipped folder after a successful ZIP.
- Maintains a log (collected_log.txt) so folders are never processed twice.

Requirements
------------
- Python 3.9+ (stdlib only — no pip installs needed)
- macOS (relies on ~/Documents layout and /Volumes for drive search)

Usage
-----
    python3 collect.py

Configuration is done in the CONFIG block at the top of this file.
"""

import gzip
import re
import os
import shutil
import zipfile
import datetime

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURATION — edit these paths to match your setup
# ─────────────────────────────────────────────────────────────────────────────

# Root folder that contains both Full/ and Collect/ subfolders.
# Leave as None to auto-detect from ~/Documents (works on Omer's Mac).
WORKSPACE_PATH = None

# If WORKSPACE_PATH is None, the script looks for a folder named 'Done Proj'
# inside ~/Documents/<MacBook folder>/Projects/
WORKSPACE_FOLDER_NAME = "Done Proj"

# Extra roots to search when looking for linked assets.
# /Volumes covers all mounted external drives automatically.
EXTRA_SEARCH_ROOTS = [
    "/Volumes",
    os.path.expanduser("~/Desktop"),
]

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

# File extensions to skip entirely (cache/preview files, not real media)
SKIP_EXT = {
    ".cfa", ".pek", ".pkf", ".prv", ".mdc",
    ".xmp", ".asd", ".ims", ".mpgindex",
}

# Directory names to skip when building the file index
SKIP_DIRS = {
    "_Render", "__Render",
    ".Spotlight-V100", ".Trashes", ".fseventsd",
    "Adobe Premiere Pro Audio Previews",
    "Adobe Premiere Pro Video Previews",
    "Media Cache", "Media Cache Files", "CacheClip",
    "Adobe Premiere Pro Auto-Save",
    "Adobe After Effects Auto-Save",
    "Peak Files",
}


# ─────────────────────────────────────────────────────────────────────────────
# WORKSPACE RESOLUTION
# ─────────────────────────────────────────────────────────────────────────────

def find_workspace() -> str:
    """Return the absolute path to the workspace root (contains Full/ and Collect/)."""
    if WORKSPACE_PATH:
        return WORKSPACE_PATH

    docs = os.path.expanduser("~/Documents")
    # Handle macOS iCloud folder names that contain a curly apostrophe
    macbook_dir = next(
        (d for d in os.listdir(docs) if "MacBook" in d),
        None,
    )
    if macbook_dir:
        candidate = os.path.join(docs, macbook_dir, "Projects", WORKSPACE_FOLDER_NAME)
        if os.path.isdir(candidate):
            return candidate

    raise FileNotFoundError(
        f"Could not locate workspace '{WORKSPACE_FOLDER_NAME}'. "
        "Set WORKSPACE_PATH at the top of this script."
    )


# ─────────────────────────────────────────────────────────────────────────────
# FILE INDEX — Mac-wide filename → [absolute paths]
# ─────────────────────────────────────────────────────────────────────────────

def build_index(roots: list[str]) -> dict[str, list[str]]:
    """Walk all search roots and build a lowercase-filename → [path] index."""
    index: dict[str, list[str]] = {}

    def _walk(root: str) -> None:
        try:
            for dirpath, dirs, files in os.walk(root, followlinks=False):
                dirs[:] = [
                    d for d in dirs
                    if not d.startswith(".") and d not in SKIP_DIRS
                ]
                for fname in files:
                    if fname.startswith("."):
                        continue
                    if os.path.splitext(fname)[1].lower() in SKIP_EXT:
                        continue
                    index.setdefault(fname.lower(), []).append(
                        os.path.join(dirpath, fname)
                    )
        except PermissionError:
            pass

    for root in roots:
        if os.path.isdir(root):
            print(f"  Indexing {root}", flush=True)
            _walk(root)

    return index


# ─────────────────────────────────────────────────────────────────────────────
# PATH EXTRACTION FROM PROJECT FILES
# ─────────────────────────────────────────────────────────────────────────────

def extract_prproj_paths(prproj_path: str) -> list[tuple[str, str]]:
    """
    Parse a .prproj file (gzip-compressed XML) and return
    a list of (kind, raw_path) tuples where kind is 'relative' or 'absolute'.
    """
    try:
        with gzip.open(prproj_path, "rb") as f:
            xml = f.read().decode("utf-8", errors="replace")
    except Exception:
        try:
            with open(prproj_path, "r", errors="replace") as f:
                xml = f.read()
        except Exception:
            return []

    results = []
    # <RelativePath> — most reliable; resolved from the project file's directory
    for m in re.finditer(r"<RelativePath>([^<]+)</RelativePath>", xml):
        p = m.group(1).strip()
        if p:
            results.append(("relative", p))
    # <ActualMediaFilePath> — absolute path on the original machine
    for m in re.finditer(r"<ActualMediaFilePath>([^<]+)</ActualMediaFilePath>", xml):
        p = m.group(1).strip()
        if p and not p.strip().lstrip("-").isdigit():
            results.append(("absolute", p))
    return results


def extract_aep_paths(aep_path: str) -> list[tuple[str, str]]:
    """
    Extract file path strings from a binary After Effects .aep file.
    AE uses RIFX binary format; we pull plausible path strings via regex.
    """
    try:
        with open(aep_path, "rb") as f:
            data = f.read()
    except Exception:
        return []

    results = []
    pattern = (
        rb"(?:[A-Za-z]:[\\/]|/(?:Users|Volumes|home|mnt|tmp|Applications))"
        rb"[^\x00\x01-\x08\x0e-\x1f\"*?<>|]{4,512}"
    )
    for m in re.finditer(pattern, data):
        try:
            s = m.group(0).decode("utf-8", errors="replace").rstrip("\x00").strip()
            ext = os.path.splitext(s)[1].lower()
            if ext and ext not in SKIP_EXT and len(s) > 5:
                results.append(("absolute", s.replace("\\", "/")))
        except Exception:
            pass
    return results


# ─────────────────────────────────────────────────────────────────────────────
# PATH RESOLUTION
# ─────────────────────────────────────────────────────────────────────────────

def resolve_path(
    kind: str,
    raw: str,
    proj_dir: str,
    folder_root: str,
    index: dict[str, list[str]],
) -> tuple[str | None, str]:
    """
    Resolve a raw extracted path to an actual file on disk.

    Resolution order:
      1. RelativePath — resolved relative to the .prproj directory
      2. Absolute path — used as-is if the file exists on this machine
      3. Filename fallback — searched across the Mac-wide index

    Returns (resolved_path, status) where status is one of:
      'found', 'missing', 'render', 'skip'
    """
    raw = raw.replace("\\", "/")

    if "/_Render/" in raw or "/__Render/" in raw:
        return None, "render"

    ext = os.path.splitext(raw)[1].lower()
    if not ext or ext in SKIP_EXT:
        return None, "skip"

    # 1. Relative path resolved from project file directory
    if kind == "relative":
        candidate = os.path.normpath(os.path.join(proj_dir, raw))
        if os.path.isfile(candidate):
            return candidate, "found"

    # 2. Absolute path directly on this machine
    if os.path.isfile(raw):
        return raw, "found"

    # 3. Filename-based search across Mac-wide index
    fname = os.path.basename(raw).lower()
    if not fname or "." not in fname:
        return raw, "missing"

    matches = [
        p for p in index.get(fname, [])
        if "_Render" not in p and "__Render" not in p
    ]
    if not matches:
        return raw, "missing"
    if len(matches) == 1:
        return matches[0], "found"

    # Multiple matches — prefer the one inside this project's own folder
    in_project = [p for p in matches if folder_root in p]
    if in_project:
        return min(in_project, key=len), "found"
    return min(matches, key=len), "found"


# ─────────────────────────────────────────────────────────────────────────────
# ASSET TYPE COUNTER
# ─────────────────────────────────────────────────────────────────────────────

def count_asset_types(directory: str) -> dict[str, int]:
    counts = {"footage": 0, "audio": 0, "project": 0, "stills": 0}
    for root, _, files in os.walk(directory):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in (".mp4", ".mov", ".mxf", ".avi", ".r3d", ".braw", ".dpx", ".mts"):
                counts["footage"] += 1
            elif ext in (".mp3", ".wav", ".aac", ".aif", ".aiff", ".flac"):
                counts["audio"] += 1
            elif ext in (".prproj", ".aep"):
                counts["project"] += 1
            elif ext in (".png", ".jpg", ".jpeg", ".psd", ".tiff", ".ai", ".eps", ".pdf"):
                counts["stills"] += 1
    return counts


# ─────────────────────────────────────────────────────────────────────────────
# MAIN PROCESSING LOOP
# ─────────────────────────────────────────────────────────────────────────────

def process_folder(
    folder_name: str,
    full_dir: str,
    collect_dir: str,
    index: dict[str, list[str]],
) -> dict:
    """
    Collect, ZIP, and log a single project folder.
    Returns a result dict with keys: copied, missing, zip_mb, warnings.
    """
    folder_root = os.path.join(full_dir, folder_name)
    proj_dir    = os.path.join(folder_root, "_Project")
    out_dir     = os.path.join(collect_dir, folder_name)
    os.makedirs(out_dir, exist_ok=True)

    # Find main project files at the top level of _Project/ (not auto-saves)
    def _find(ext: str) -> list[str]:
        if not os.path.isdir(proj_dir):
            return []
        return sorted(
            f for f in os.listdir(proj_dir)
            if f.lower().endswith(ext) and not f.startswith("._")
        )

    prproj_files = _find(".prproj")
    aep_files    = _find(".aep")
    main_prproj  = os.path.join(proj_dir, prproj_files[0]) if prproj_files else None
    main_aep     = os.path.join(proj_dir, aep_files[0])    if aep_files    else None

    print(f"  .prproj : {prproj_files[0] if prproj_files else 'NONE'}")
    print(f"  .aep    : {aep_files[0]    if aep_files    else 'NONE'}")

    # Extract and resolve all referenced paths
    raw_paths: list[tuple[str, str]] = []
    if main_prproj:
        raw_paths += extract_prproj_paths(main_prproj)
    if main_aep:
        raw_paths += extract_aep_paths(main_aep)

    print(f"  Raw references : {len(raw_paths)}", flush=True)

    resolved: dict[str, bool] = {}
    missing:  list[str]       = []

    for kind, raw in raw_paths:
        path, status = resolve_path(kind, raw, proj_dir, folder_root, index)
        if status == "found":
            resolved[path] = True
        elif status == "missing":
            missing.append(os.path.basename(raw))

    # Always include the main project files themselves
    for p in [main_prproj, main_aep]:
        if p and os.path.isfile(p):
            resolved[p] = True

    missing = sorted(set(missing))
    print(f"  Resolved : {len(resolved)} files")
    print(f"  Missing  : {len(missing)} files")
    for m in missing:
        print(f"    ✗ {m}")

    # Copy resolved files — preserve subfolder structure where possible,
    # place external files in _External/
    copied = 0
    for src in resolved:
        if "_Render" in src or "__Render" in src:
            continue
        try:
            rel = os.path.relpath(src, folder_root)
            if rel.startswith(".."):
                rel = os.path.join("_External", os.path.basename(src))
        except ValueError:
            rel = os.path.join("_External", os.path.basename(src))

        dst = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            shutil.copy2(src, dst)
            copied += 1
        except Exception as e:
            print(f"    COPY ERROR {os.path.basename(src)}: {e}")

    print(f"  Copied : {copied} files", flush=True)

    # Count asset types in the collected output
    type_counts = count_asset_types(out_dir)

    # Create ZIP archive directly in Collect/
    zip_path = os.path.join(collect_dir, folder_name + ".zip")
    print(f"  Zipping...", flush=True)
    zip_count = 0
    with zipfile.ZipFile(
        zip_path, "w", zipfile.ZIP_DEFLATED,
        allowZip64=True, strict_timestamps=False,
    ) as zf:
        for root, _, files in os.walk(out_dir):
            for fname in files:
                if fname == ".DS_Store":
                    continue
                fpath   = os.path.join(root, fname)
                arcname = os.path.relpath(fpath, collect_dir)
                zf.write(fpath, arcname)
                zip_count += 1

    zip_mb = os.path.getsize(zip_path) / 1_048_576
    print(f"  ZIP : {zip_count} files, {zip_mb:.2f} MB")

    # Delete temp folder only if ZIP is confirmed non-empty
    if os.path.getsize(zip_path) > 0:
        shutil.rmtree(out_dir)
        print(f"  Temp folder deleted.")
    else:
        print(f"  WARNING: ZIP is empty — temp folder preserved for inspection.")

    return {
        "prproj_files" : prproj_files,
        "aep_files"    : aep_files,
        "copied"       : copied,
        "type_counts"  : type_counts,
        "zip_mb"       : zip_mb,
        "missing"      : missing,
    }


def write_log_entry(
    log_path: str,
    folder_name: str,
    result: dict,
) -> None:
    tc       = result["type_counts"]
    warnings = ", ".join(result["missing"]) if result["missing"] else "NONE"
    now      = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    entry = (
        f"=====================================\n"
        f"Project:       {folder_name}\n"
        f"Processed:     {now}\n"
        f"Project files: {', '.join(result['prproj_files'] + result['aep_files'])}\n"
        f"Assets linked: {result['copied']} files (project-referenced only, Mac-wide search)\n"
        f"Asset types:   {tc['footage']} footage, {tc['audio']} audio, "
        f"{tc['project']} project files, {tc['stills']} stills\n"
        f"ZIP path:      Collect/{folder_name}.zip\n"
        f"ZIP size:      {result['zip_mb']:.2f} MB\n"
        f"_Render:       Excluded\n"
        f"Warnings (not found on any drive): {warnings}\n"
        f"=====================================\n\n"
    )
    with open(log_path, "a") as f:
        f.write(entry)


def main() -> None:
    # Resolve workspace
    workspace  = find_workspace()
    full_dir   = os.path.join(workspace, "Full")
    collect_dir = os.path.join(workspace, "Collect")
    log_path   = os.path.join(collect_dir, "collected_log.txt")

    if not os.path.isdir(full_dir):
        print(f"ERROR: Full/ folder not found at {full_dir}")
        return

    os.makedirs(collect_dir, exist_ok=True)
    if not os.path.exists(log_path):
        open(log_path, "w").close()

    with open(log_path, "r") as f:
        log_content = f.read()

    # Build Mac-wide file index
    print("Building Mac-wide file index...", flush=True)
    search_roots = [full_dir, os.path.expanduser("~/Documents")] + EXTRA_SEARCH_ROOTS
    index = build_index(search_roots)
    total = sum(len(v) for v in index.values())
    print(f"  Index: {len(index)} unique filenames, {total} total paths\n", flush=True)

    # Process each folder in Full/ that isn't already logged
    folders = sorted(
        d for d in os.listdir(full_dir)
        if os.path.isdir(os.path.join(full_dir, d)) and not d.startswith(".")
    )

    if not folders:
        print("INFO: No project folders found in Full/ — nothing to process.")
        return

    processed = 0
    for folder_name in folders:
        if folder_name in log_content:
            print(f"SKIP (already logged): {folder_name}")
            continue

        print(f"\n{'='*60}\nPROCESSING: {folder_name}\n{'='*60}", flush=True)
        result = process_folder(folder_name, full_dir, collect_dir, index)
        write_log_entry(log_path, folder_name, result)
        log_content += folder_name   # prevent re-processing in same run
        processed += 1

    if processed == 0:
        print("\nAll folders already in log — nothing new to process.")
    else:
        print(f"\n✅ Done. {processed} project(s) collected.")


if __name__ == "__main__":
    main()
