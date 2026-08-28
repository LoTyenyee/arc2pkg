"""arcproj 单测：字段顺序/取值、BPM 缺失致命性、视频与封面处理。"""

from __future__ import annotations

from pathlib import Path

import pytest

from arcpkg.arcproj import generate_arcproj, normalize_video
from arcpkg.errors import ArcpkgError
from arcpkg.models import SongEntry
from arcpkg.yamlio import dump_yaml


def _make_folder(base: Path, name: str, *, jacket: str = "1080_base.jpg") -> Path:
    folder = base / name
    folder.mkdir(parents=True)
    (folder / "0.aff").write_bytes(b"aff")
    (folder / "base.ogg").write_bytes(b"ogg")
    if jacket:
        (folder / jacket).write_bytes(b"jpg")
    return folder


def _entry(**overrides: object) -> SongEntry:
    defaults: dict[str, object] = {
        "sid": "song1",
        "set_": None,
        "bpm_base": 160,
        "bpm_raw": "75 - 210",
        "ratings": {0: 3.0, 1: 6.5, 2: 9.6},
        "artist": "Test Artist",
    }
    defaults.update(overrides)
    return SongEntry(**defaults)  # type: ignore[arg-type]


def test_build_project_field_order_and_values(tmp_path: Path):
    from arcpkg.arcproj import build_project, scan_chart_folder

    folder = _make_folder(tmp_path, "song1")
    cf = scan_chart_folder(folder)
    assert cf is not None and cf.indices == [0] and cf.jacket == "1080_base.jpg"

    project = build_project(cf, _entry())
    assert list(project) == ["lastOpenedChartPath", "charts"]
    charts_list = project["charts"]
    assert isinstance(charts_list, list) and charts_list and isinstance(charts_list[0], dict)
    chart = charts_list[0]
    assert isinstance(chart, dict)
    # 字段顺序必须与旧产物逐字段一致（jacketPath 紧跟 audioPath）
    assert list(chart) == [
        "chartPath",
        "audioPath",
        "jacketPath",
        "baseBpm",
        "bpmText",
        "syncBaseBpm",
        "title",
        "composer",
        "difficulty",
        "chartConstant",
        "difficultyColor",
        "skin",
        "previewEnd",
    ]
    assert chart["audioPath"] == "base.ogg"
    assert chart["difficulty"] == "Past 3.0" or chart["difficulty"] == "Past 3"
    text = dump_yaml(project)
    lines = text.splitlines()
    assert lines[lines.index("charts:") + 1].startswith("- chartPath: 0.aff")
    assert any(line == "  difficultyColor: '#3A6B78FF'" for line in lines)
    assert any(line == "  bpmText: 75 - 210" for line in lines)


def test_missing_jacket_omits_field_and_video_added(tmp_path: Path):
    from arcpkg.arcproj import build_project, scan_chart_folder

    folder = _make_folder(tmp_path, "song1", jacket="")
    (folder / "clip.mp4").write_bytes(b"v")
    cf = scan_chart_folder(folder)
    assert cf is not None and cf.jacket is None and cf.video == "base.mp4"
    project = build_project(cf, _entry())
    charts = project["charts"]
    assert isinstance(charts, list) and charts and isinstance(charts[0], dict)
    chart = charts[0]
    assert "jacketPath" not in chart
    assert chart["videoPath"] == "base.mp4"


def test_normalize_video_deterministic_and_renames(tmp_path: Path):
    folder = tmp_path / "s"
    folder.mkdir()
    (folder / "b.mp4").write_bytes(b"b")
    (folder / "a.mp4").write_bytes(b"a")
    video, extras = normalize_video(folder)
    assert video == "base.mp4"
    assert (folder / "base.mp4").is_file()
    assert extras == ["b.mp4"] or extras == ["a.mp4"]
    # 排序后的第一个被采用：a.mp4 -> base.mp4，b.mp4 残留并列入 extras
    assert extras == ["b.mp4"]


def test_generate_missing_bpm_is_fatal(tmp_path: Path):
    charts = tmp_path / "charts"
    charts.mkdir()
    _make_folder(charts, "song1")
    songlist = tmp_path / "songlist"
    songlist.write_text('{"songs": [{"id": "other", "bpm_base": 100}]}', encoding="utf-8")
    with pytest.raises(ArcpkgError):
        generate_arcproj(charts, songlist)


def test_generate_missing_audio_skips_song(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """谱面在而音频（X.ogg 与 base.ogg）全缺 -> 排除该曲并响亮告警，不产出坏引用。"""
    charts = tmp_path / "charts"
    charts.mkdir()
    folder = _make_folder(charts, "song1")
    (folder / "base.ogg").unlink()
    songlist = tmp_path / "songlist"
    songlist.write_text(
        '{"songs": [{"id": "song1", "set": null, "bpm_base": 160}]}', encoding="utf-8"
    )
    generated, skipped = generate_arcproj(charts, songlist)
    assert (generated, skipped) == (0, 1)
    assert not (folder / "project.arcproj").exists()
    out = capsys.readouterr()
    assert "缺失音频" in out.out + out.err and "song1" in out.out + out.err


def test_generate_writes_arcproj_for_each_song(tmp_path: Path):
    charts = tmp_path / "charts"
    charts.mkdir()
    _make_folder(charts, "song1")
    empty = charts / "empty"
    empty.mkdir()  # 无 .aff -> 跳过
    (charts / "loose.txt").write_text("x")  # 文件 -> 忽略
    songlist = tmp_path / "songlist"
    songlist.write_text(
        '{"songs": [{"id": "song1", "set": null, "bpm_base": 160, '
        '"difficulties": [{"ratingClass": 0, "rating": 3.0}]}]}',
        encoding="utf-8",
    )
    generated, skipped = generate_arcproj(charts, songlist)
    assert (generated, skipped) == (1, 1)
    assert (charts / "song1" / "project.arcproj").is_file()
