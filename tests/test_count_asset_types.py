import os
import pytest
from collect import count_asset_types


def touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").close()


class TestCountAssetTypes:
    def test_footage_extensions(self, tmp_path):
        for name in ["a.mp4", "b.mov", "c.mxf", "d.avi", "e.r3d", "f.braw", "g.dpx", "h.mts"]:
            (tmp_path / name).write_bytes(b"")
        counts = count_asset_types(str(tmp_path))
        assert counts["footage"] == 8

    def test_audio_extensions(self, tmp_path):
        for name in ["a.mp3", "b.wav", "c.aac", "d.aif", "e.aiff", "f.flac"]:
            (tmp_path / name).write_bytes(b"")
        counts = count_asset_types(str(tmp_path))
        assert counts["audio"] == 6

    def test_project_extensions(self, tmp_path):
        (tmp_path / "project.prproj").write_bytes(b"")
        (tmp_path / "motion.aep").write_bytes(b"")
        counts = count_asset_types(str(tmp_path))
        assert counts["project"] == 2

    def test_stills_extensions(self, tmp_path):
        for name in ["a.png", "b.jpg", "c.jpeg", "d.psd", "e.tiff", "f.ai", "g.eps", "h.pdf"]:
            (tmp_path / name).write_bytes(b"")
        counts = count_asset_types(str(tmp_path))
        assert counts["stills"] == 8

    def test_unknown_extension_not_counted(self, tmp_path):
        (tmp_path / "file.xyz").write_bytes(b"")
        (tmp_path / "doc.docx").write_bytes(b"")
        counts = count_asset_types(str(tmp_path))
        assert sum(counts.values()) == 0

    def test_case_insensitive_extensions(self, tmp_path):
        (tmp_path / "VIDEO.MP4").write_bytes(b"")
        (tmp_path / "TRACK.WAV").write_bytes(b"")
        counts = count_asset_types(str(tmp_path))
        assert counts["footage"] == 1
        assert counts["audio"] == 1

    def test_nested_subdirectory_counted(self, tmp_path):
        sub = tmp_path / "sub" / "nested"
        sub.mkdir(parents=True)
        (sub / "clip.mp4").write_bytes(b"")
        counts = count_asset_types(str(tmp_path))
        assert counts["footage"] == 1

    def test_empty_directory(self, tmp_path):
        counts = count_asset_types(str(tmp_path))
        assert counts == {"footage": 0, "audio": 0, "project": 0, "stills": 0}

    def test_mixed_files_counted_independently(self, tmp_path):
        (tmp_path / "video.mp4").write_bytes(b"")
        (tmp_path / "audio.wav").write_bytes(b"")
        (tmp_path / "project.prproj").write_bytes(b"")
        (tmp_path / "image.png").write_bytes(b"")
        counts = count_asset_types(str(tmp_path))
        assert counts["footage"] == 1
        assert counts["audio"] == 1
        assert counts["project"] == 1
        assert counts["stills"] == 1
