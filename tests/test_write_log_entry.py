import re
import pytest
from collect import write_log_entry


def make_result(
    copied=5,
    zip_mb=10.5,
    missing=None,
    prproj_files=None,
    aep_files=None,
    type_counts=None,
):
    return {
        "copied": copied,
        "zip_mb": zip_mb,
        "missing": missing if missing is not None else [],
        "prproj_files": prproj_files if prproj_files is not None else ["project.prproj"],
        "aep_files": aep_files if aep_files is not None else [],
        "type_counts": type_counts or {"footage": 3, "audio": 1, "project": 1, "stills": 0},
    }


class TestWriteLogEntry:
    def test_creates_log_file(self, tmp_path):
        log = str(tmp_path / "log.txt")
        write_log_entry(log, "MyProject", make_result())
        assert (tmp_path / "log.txt").exists()

    def test_appends_multiple_entries(self, tmp_path):
        log = str(tmp_path / "log.txt")
        write_log_entry(log, "Project1", make_result())
        write_log_entry(log, "Project2", make_result())
        content = (tmp_path / "log.txt").read_text()
        assert "Project1" in content
        assert "Project2" in content

    def test_no_missing_shows_none(self, tmp_path):
        log = str(tmp_path / "log.txt")
        write_log_entry(log, "Proj", make_result(missing=[]))
        content = (tmp_path / "log.txt").read_text()
        assert "NONE" in content

    def test_missing_files_listed(self, tmp_path):
        log = str(tmp_path / "log.txt")
        write_log_entry(log, "Proj", make_result(missing=["clip.mp4", "audio.wav"]))
        content = (tmp_path / "log.txt").read_text()
        assert "clip.mp4" in content
        assert "audio.wav" in content

    def test_folder_name_in_log(self, tmp_path):
        log = str(tmp_path / "log.txt")
        write_log_entry(log, "UniqueProjectName", make_result())
        content = (tmp_path / "log.txt").read_text()
        assert "UniqueProjectName" in content

    def test_zip_size_in_log(self, tmp_path):
        log = str(tmp_path / "log.txt")
        write_log_entry(log, "Proj", make_result(zip_mb=42.75))
        content = (tmp_path / "log.txt").read_text()
        assert "42.75" in content

    def test_utc_timestamp_format(self, tmp_path):
        log = str(tmp_path / "log.txt")
        write_log_entry(log, "Proj", make_result())
        content = (tmp_path / "log.txt").read_text()
        assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", content)

    def test_asset_type_counts_in_log(self, tmp_path):
        log = str(tmp_path / "log.txt")
        tc = {"footage": 7, "audio": 2, "project": 1, "stills": 3}
        write_log_entry(log, "Proj", make_result(type_counts=tc))
        content = (tmp_path / "log.txt").read_text()
        assert "7 footage" in content
        assert "2 audio" in content
        assert "3 stills" in content

    def test_both_prproj_and_aep_listed(self, tmp_path):
        log = str(tmp_path / "log.txt")
        write_log_entry(
            log, "Proj",
            make_result(prproj_files=["edit.prproj"], aep_files=["motion.aep"]),
        )
        content = (tmp_path / "log.txt").read_text()
        assert "edit.prproj" in content
        assert "motion.aep" in content

    def test_render_excluded_note_present(self, tmp_path):
        log = str(tmp_path / "log.txt")
        write_log_entry(log, "Proj", make_result())
        content = (tmp_path / "log.txt").read_text()
        assert "Excluded" in content
