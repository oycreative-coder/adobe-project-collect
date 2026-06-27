import pytest
from collect import resolve_path


def test_render_path_filtered():
    path, status = resolve_path("absolute", "/some/_Render/file.mp4", "/proj", "/root", {})
    assert status == "render"
    assert path is None


def test_double_render_path_filtered():
    path, status = resolve_path("absolute", "/some/__Render/file.mp4", "/proj", "/root", {})
    assert status == "render"
    assert path is None


def test_no_extension_skipped():
    path, status = resolve_path("absolute", "/some/file", "/proj", "/root", {})
    assert status == "skip"


def test_skip_ext_cfa():
    path, status = resolve_path("absolute", "/some/cache.cfa", "/proj", "/root", {})
    assert status == "skip"


def test_skip_ext_pek():
    path, status = resolve_path("absolute", "/some/cache.pek", "/proj", "/root", {})
    assert status == "skip"


def test_relative_path_found(tmp_path):
    media = tmp_path / "footage" / "clip.mp4"
    media.parent.mkdir()
    media.write_bytes(b"")

    path, status = resolve_path("relative", "footage/clip.mp4", str(tmp_path), str(tmp_path), {})
    assert status == "found"
    assert path == str(media)


def test_relative_path_missing_falls_through_to_absolute(tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"")

    # kind=relative but the relative join won't resolve; absolute path does
    path, status = resolve_path("relative", str(media), "/nonexistent/proj", str(tmp_path), {})
    assert status == "found"
    assert path == str(media)


def test_absolute_path_exists(tmp_path):
    media = tmp_path / "video.mov"
    media.write_bytes(b"")

    path, status = resolve_path("absolute", str(media), "/proj", str(tmp_path), {})
    assert status == "found"
    assert path == str(media)


def test_absolute_path_missing_no_index():
    path, status = resolve_path("absolute", "/missing/video.mp4", "/proj", "/root", {})
    assert status == "missing"


def test_index_lookup_single_match(tmp_path):
    media = tmp_path / "video.mp4"
    media.write_bytes(b"")
    index = {"video.mp4": [str(media)]}

    path, status = resolve_path("absolute", "/original/path/video.mp4", "/proj", str(tmp_path), index)
    assert status == "found"
    assert path == str(media)


def test_index_lookup_no_match():
    path, status = resolve_path("absolute", "/original/video.mp4", "/proj", "/root", {"other.mp4": ["/x/other.mp4"]})
    assert status == "missing"


def test_index_multiple_matches_prefers_in_project(tmp_path):
    inside = tmp_path / "project" / "video.mp4"
    inside.parent.mkdir()
    inside.write_bytes(b"")

    outside = tmp_path / "other" / "video.mp4"
    outside.parent.mkdir()
    outside.write_bytes(b"")

    folder_root = str(tmp_path / "project")
    index = {"video.mp4": [str(outside), str(inside)]}

    path, status = resolve_path("absolute", "/original/video.mp4", "/proj", folder_root, index)
    assert status == "found"
    assert path == str(inside)


def test_index_multiple_matches_shortest_path_wins(tmp_path):
    long_path = tmp_path / "a" / "b" / "c" / "video.mp4"
    long_path.parent.mkdir(parents=True)
    long_path.write_bytes(b"")

    short_path = tmp_path / "x" / "video.mp4"
    short_path.parent.mkdir()
    short_path.write_bytes(b"")

    index = {"video.mp4": [str(long_path), str(short_path)]}

    path, status = resolve_path("absolute", "/original/video.mp4", "/proj", "/unrelated", index)
    assert status == "found"
    assert path == str(short_path)


def test_backslash_in_raw_path_normalized(tmp_path):
    media = tmp_path / "video.mp4"
    media.write_bytes(b"")

    raw_windows = str(media).replace("/", "\\")
    path, status = resolve_path("absolute", raw_windows, "/proj", str(tmp_path), {})
    assert status == "found"
    assert path == str(media)


def test_render_paths_filtered_from_index(tmp_path):
    render_path = str(tmp_path / "_Render" / "video.mp4")
    index = {"video.mp4": [render_path]}

    path, status = resolve_path("absolute", "/original/video.mp4", "/proj", str(tmp_path), index)
    assert status == "missing"


def test_filename_without_dot_returns_missing():
    # basename has no extension → treated as missing (not found via index)
    path, status = resolve_path("absolute", "/some/noext", "/proj", "/root", {})
    assert status == "skip"
