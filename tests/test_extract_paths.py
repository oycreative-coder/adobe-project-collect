import gzip
import pytest
from collect import extract_prproj_paths, extract_aep_paths


# ─── helpers ────────────────────────────────────────────────────────────────

def write_prproj(tmp_path, xml: str, compressed: bool = True) -> str:
    path = str(tmp_path / "project.prproj")
    data = xml.encode("utf-8")
    if compressed:
        with gzip.open(path, "wb") as f:
            f.write(data)
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write(xml)
    return path


def write_aep(tmp_path, data: bytes) -> str:
    path = str(tmp_path / "project.aep")
    with open(path, "wb") as f:
        f.write(data)
    return path


# ─── extract_prproj_paths ───────────────────────────────────────────────────

class TestExtractPrprojPaths:
    def test_relative_paths_extracted(self, tmp_path):
        xml = (
            "<Root>"
            "<RelativePath>../Footage/clip.mp4</RelativePath>"
            "<RelativePath>Audio/track.wav</RelativePath>"
            "</Root>"
        )
        results = extract_prproj_paths(write_prproj(tmp_path, xml))
        assert ("relative", "../Footage/clip.mp4") in results
        assert ("relative", "Audio/track.wav") in results

    def test_absolute_paths_extracted(self, tmp_path):
        xml = "<Root><ActualMediaFilePath>/Users/omer/Footage/video.mp4</ActualMediaFilePath></Root>"
        results = extract_prproj_paths(write_prproj(tmp_path, xml))
        assert ("absolute", "/Users/omer/Footage/video.mp4") in results

    def test_numeric_absolute_path_skipped(self, tmp_path):
        xml = (
            "<Root>"
            "<ActualMediaFilePath>-1</ActualMediaFilePath>"
            "<ActualMediaFilePath>12345</ActualMediaFilePath>"
            "</Root>"
        )
        results = extract_prproj_paths(write_prproj(tmp_path, xml))
        assert results == []

    def test_both_tag_types_returned(self, tmp_path):
        xml = (
            "<Root>"
            "<RelativePath>clip.mp4</RelativePath>"
            "<ActualMediaFilePath>/Volumes/Drive/clip.mp4</ActualMediaFilePath>"
            "</Root>"
        )
        results = extract_prproj_paths(write_prproj(tmp_path, xml))
        kinds = {r[0] for r in results}
        assert "relative" in kinds
        assert "absolute" in kinds

    def test_fallback_to_plain_text(self, tmp_path):
        xml = "<Root><RelativePath>clip.mp4</RelativePath></Root>"
        results = extract_prproj_paths(write_prproj(tmp_path, xml, compressed=False))
        assert ("relative", "clip.mp4") in results

    def test_empty_tags_skipped(self, tmp_path):
        xml = "<Root><RelativePath>   </RelativePath></Root>"
        results = extract_prproj_paths(write_prproj(tmp_path, xml))
        assert results == []

    def test_missing_file_returns_empty(self, tmp_path):
        results = extract_prproj_paths(str(tmp_path / "nonexistent.prproj"))
        assert results == []

    def test_corrupted_file_returns_empty(self, tmp_path):
        path = str(tmp_path / "bad.prproj")
        with open(path, "wb") as f:
            f.write(b"\x00\x01\x02\x03not gzip at all\xff\xfe")
        results = extract_prproj_paths(path)
        assert results == []


# ─── extract_aep_paths ──────────────────────────────────────────────────────

class TestExtractAepPaths:
    def test_users_path_extracted(self, tmp_path):
        data = b"\x00/Users/omer/Footage/clip.mp4\x00"
        results = extract_aep_paths(write_aep(tmp_path, data))
        paths = [p for _, p in results]
        assert any("clip.mp4" in p for p in paths)

    def test_volumes_path_extracted(self, tmp_path):
        data = b"\x00/Volumes/Drive/project/audio.wav\x00"
        results = extract_aep_paths(write_aep(tmp_path, data))
        paths = [p for _, p in results]
        assert any("audio.wav" in p for p in paths)

    def test_windows_path_backslash_normalized(self, tmp_path):
        data = b"\x00C:\\Users\\omer\\clip.mp4\x00"
        results = extract_aep_paths(write_aep(tmp_path, data))
        paths = [p for _, p in results]
        assert any("/" in p and "clip.mp4" in p for p in paths)

    def test_skip_ext_excluded(self, tmp_path):
        data = b"\x00/Users/omer/Media Cache/preview.cfa\x00"
        results = extract_aep_paths(write_aep(tmp_path, data))
        assert results == []

    def test_all_results_tagged_absolute(self, tmp_path):
        data = b"\x00/Users/omer/video.mov\x00"
        results = extract_aep_paths(write_aep(tmp_path, data))
        assert all(k == "absolute" for k, _ in results)

    def test_missing_file_returns_empty(self, tmp_path):
        results = extract_aep_paths(str(tmp_path / "nonexistent.aep"))
        assert results == []
