"""loaders 单测：损坏 JSON 必须响亮报错；packlist 两种形态兼容。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from arcpkg.errors import BadJson, MissingInput
from arcpkg.loaders import load_packlist, load_songlist


def test_songlist_missing_raises_missing_input(tmp_path: Path):
    with pytest.raises(MissingInput):
        load_songlist(tmp_path / "songlist")


def test_songlist_corrupt_reports_position(tmp_path: Path):
    path = tmp_path / "songlist"
    path.write_text('{"songs": [ {"id": "a"}, ', encoding="utf-8")
    with pytest.raises(BadJson) as excinfo:
        load_songlist(path)
    assert "行" in str(excinfo.value) and str(path) in str(excinfo.value)


def test_songlist_bad_structure(tmp_path: Path):
    path = tmp_path / "songlist"
    path.write_text(json.dumps({"not_songs": []}), encoding="utf-8")
    with pytest.raises(BadJson):
        load_songlist(path)


def _write_songlist(tmp_path: Path, songs: list[dict]) -> Path:
    path = tmp_path / "songlist"
    path.write_text(json.dumps({"songs": songs}), encoding="utf-8")
    return path


def test_songlist_entry_parsing(tmp_path: Path):
    path = _write_songlist(
        tmp_path,
        [
            {
                "id": "song1",
                "set": "core",
                "bpm_base": "175.5",
                "bpm": "75 - 210",
                "difficulties": [
                    {"ratingClass": 0, "rating": 3.0},
                    {"ratingClass": 2, "rating": 9.6},
                    {"ratingClass": 4},  # 缺 rating -> 忽略
                ],
                "artist": "Someone",
            },
            {"no_id": True},
        ],
    )
    entries = load_songlist(path)
    assert set(entries) == {"song1"}
    entry = entries["song1"]
    assert entry.set_ == "core"
    assert entry.bpm_base == 175.5
    assert entry.bpm_raw == "75 - 210"
    assert entry.ratings == {0: 3, 2: 9.6}


def test_packlist_array_and_object_forms(tmp_path: Path):
    array_form = [{"id": "core", "name_localized": {"en": "Core", "ja": "コア"}}]
    path = tmp_path / "packlist1"
    path.write_text(json.dumps(array_form), encoding="utf-8")
    assert load_packlist(path) == {"core": {"en": "Core", "ja": "コア"}}

    object_form = {"packs": array_form}
    path = tmp_path / "packlist2"
    path.write_text(json.dumps(object_form), encoding="utf-8")
    assert load_packlist(path) == {"core": {"en": "Core", "ja": "コア"}}


def test_packlist_missing_warns_but_continues(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    result = load_packlist(tmp_path / "nonexistent")
    assert result == {}
    captured = capsys.readouterr()
    assert "未找到 packlist" in captured.out or "未找到 packlist" in captured.err
