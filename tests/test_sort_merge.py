"""sort_dl 与 merge_songs 单测。"""

from __future__ import annotations

from pathlib import Path

import pytest

from arcpkg.errors import MissingInput
from arcpkg.merge_songs import merge_songs
from arcpkg.sort_dl import sort_dl


def _touch(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def test_sort_missing_dir_raises(tmp_path: Path):
    with pytest.raises(MissingInput):
        sort_dl(tmp_path / "nope", tmp_path / "charts")


def test_sort_naming_rules(tmp_path: Path):
    dl = tmp_path / "dl"
    for name in (
        "song_a_0",
        "song_a_1",
        "song_a_2",
        "song_a_audio_0",
        "song_a_audio_1",
        "song_a_audio_2",
        "song_a",  # 无扩展名基础音频
        "song_a_video.mp4",
        "song_a_cover.jpg",
    ):
        _touch(dl / name)
    charts = tmp_path / "charts"
    files, groups = sort_dl(dl, charts)

    folder = charts / "song_a"
    assert sorted(p.name for p in folder.iterdir()) == [
        "0.aff",
        "0.ogg",
        "1.aff",
        "1.ogg",
        "2.aff",
        "2.ogg",
        "base.ogg",
        "cover.jpg",
        "video.mp4",
    ]
    assert (folder / "base.ogg").read_bytes() == b"x"
    # 统计口径
    assert groups == 1 and files == 9


def test_sort_prefix_not_confused_by_similar_name(tmp_path: Path):
    dl = tmp_path / "dl"
    for name in ("ab_0", "abc_0", "abc_extra.png"):
        _touch(dl / name)
    charts = tmp_path / "charts"
    sort_dl(dl, charts)
    assert (charts / "ab" / "0.aff").is_file()
    assert (charts / "abc" / "0.aff").is_file()
    # abc_extra.png 应归入 abc（最长匹配），而非 ab
    assert (charts / "abc" / "extra.png").is_file()
    assert not (charts / "ab" / "c_extra.png").exists()


def test_sort_skips_partial_pre_files(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """`.pre` 是未完成下载的占位后缀：必须跳过并告警，不得剥掉后缀伪装成成品。"""
    dl = tmp_path / "dl"
    _touch(dl / "done_0")
    _touch(dl / "done_audio_0")
    for name in (
        "partial_0.pre",
        "partial_1.pre",
        "partial.pre",
        "partial_video.mp4.pre",
    ):
        _touch(dl / name)

    files, groups = sort_dl(dl, tmp_path / "charts")

    charts = tmp_path / "charts"
    assert groups == 1 and files == 2  # 只有 done 入组
    assert (charts / "done" / "0.aff").is_file()
    assert not (charts / "partial").exists()  # 未产生任何 partial 目录
    out = capsys.readouterr()
    combined = out.out + out.err
    assert ".pre" in combined and "4 个未完成下载" in combined


def test_sort_rebuilds_charts_without_stale_files(tmp_path: Path):
    """charts 每轮确定性重建：上一轮的残留（假谱面、陈旧 arcproj）必须消失。"""
    dl = tmp_path / "dl"
    _touch(dl / "a_0")
    charts = tmp_path / "charts"
    _touch(charts / "ghost" / "0.aff")  # 模拟上轮 .pre 假谱面残留
    _touch(charts / "a" / "project.arcproj", b"stale-arcproj")

    sort_dl(dl, charts)

    assert not (charts / "ghost").exists()
    assert not (charts / "a" / "project.arcproj").exists()
    assert (charts / "a" / "0.aff").is_file()


def test_merge_dl_prefix_and_free_folders(tmp_path: Path):
    songs = tmp_path / "songs"
    _touch(songs / "dl_paid" / "1080_base.jpg")
    _touch(songs / "free_song" / "0.aff")
    _touch(songs / "tutorial" / "x.txt")
    _touch(songs / "pack" / "y.txt")
    (songs / "songlist").write_text("{}", encoding="utf-8")  # 文件应被跳过

    charts = tmp_path / "charts"
    dl_count, free_count = merge_songs(songs, charts)

    assert (charts / "paid" / "1080_base.jpg").is_file()
    assert (charts / "free_song" / "0.aff").is_file()
    assert not (charts / "tutorial").exists()
    assert not (charts / "pack").exists()
    assert dl_count == 1 and free_count == 1


def test_merge_into_existing_folder_overwrites(tmp_path: Path):
    songs = tmp_path / "songs"
    _touch(songs / "dl_x" / "jacket.jpg", b"new")
    charts = tmp_path / "charts"
    _touch(charts / "x" / "jacket.jpg", b"old")
    merge_songs(songs, charts)
    assert (charts / "x" / "jacket.jpg").read_bytes() == b"new"
