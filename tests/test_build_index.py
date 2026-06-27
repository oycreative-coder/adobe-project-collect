import os
import pytest
from collect import build_index, SKIP_EXT, SKIP_DIRS


class TestBuildIndex:
    def test_basic_file_indexed(self, tmp_path):
        f = tmp_path / "video.mp4"
        f.write_bytes(b"")
        index = build_index([str(tmp_path)])
        assert "video.mp4" in index
        assert str(f) in index["video.mp4"]

    def test_keys_are_lowercase(self, tmp_path):
        (tmp_path / "Video.MP4").write_bytes(b"")
        index = build_index([str(tmp_path)])
        assert "video.mp4" in index

    def test_hidden_files_skipped(self, tmp_path):
        (tmp_path / ".DS_Store").write_bytes(b"")
        (tmp_path / ".hidden.mp4").write_bytes(b"")
        index = build_index([str(tmp_path)])
        assert ".ds_store" not in index
        assert ".hidden.mp4" not in index

    def test_skip_ext_files_excluded(self, tmp_path):
        for ext in list(SKIP_EXT)[:4]:
            (tmp_path / f"cache{ext}").write_bytes(b"")
        index = build_index([str(tmp_path)])
        for ext in list(SKIP_EXT)[:4]:
            assert f"cache{ext}" not in index

    def test_skip_dirs_not_descended(self, tmp_path):
        render = tmp_path / "_Render"
        render.mkdir()
        (render / "output.mp4").write_bytes(b"")
        index = build_index([str(tmp_path)])
        assert "output.mp4" not in index

    def test_media_cache_dir_skipped(self, tmp_path):
        cache_dir = tmp_path / "Media Cache"
        cache_dir.mkdir()
        (cache_dir / "clip.mp4").write_bytes(b"")
        index = build_index([str(tmp_path)])
        assert "clip.mp4" not in index

    def test_nonexistent_root_ignored(self):
        index = build_index(["/nonexistent/path/that/does/not/exist"])
        assert index == {}

    def test_multiple_files_same_name(self, tmp_path):
        a = tmp_path / "a"
        a.mkdir()
        b = tmp_path / "b"
        b.mkdir()
        (a / "clip.mp4").write_bytes(b"")
        (b / "clip.mp4").write_bytes(b"")
        index = build_index([str(tmp_path)])
        assert len(index["clip.mp4"]) == 2

    def test_multiple_roots_combined(self, tmp_path):
        root1 = tmp_path / "root1"
        root1.mkdir()
        root2 = tmp_path / "root2"
        root2.mkdir()
        (root1 / "a.mp4").write_bytes(b"")
        (root2 / "b.wav").write_bytes(b"")
        index = build_index([str(root1), str(root2)])
        assert "a.mp4" in index
        assert "b.wav" in index

    def test_permission_error_does_not_crash(self, tmp_path):
        # Build an index that includes a path that triggers PermissionError.
        # We pass a mix of a real root and a root we can't read (/root on Linux).
        f = tmp_path / "video.mp4"
        f.write_bytes(b"")
        index = build_index([str(tmp_path), "/root"])
        assert "video.mp4" in index
