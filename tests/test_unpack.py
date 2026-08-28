"""unpack 单测：覆盖解压必须清空目标目录，不得残留孤儿文件。"""

from __future__ import annotations

import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

from arcpkg.errors import ArcpkgError, MissingInput
from arcpkg.paths import resolve_paths
from arcpkg.unpack import unpack_inputs


def _touch(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _make_zips(root: Path) -> tuple[Path, Path]:
    in_dir = root / "in"
    in_dir.mkdir(parents=True)
    dl_zip = in_dir / "dl.zip"
    songs_zip = in_dir / "songs.zip"
    with zipfile.ZipFile(dl_zip, "w") as zf:
        zf.writestr("dl/.keep", "")
    with zipfile.ZipFile(songs_zip, "w") as zf:
        zf.writestr("songs/new.txt", "new")
        zf.writestr("songs/songlist", "{}")
    return dl_zip, songs_zip


def test_overwrite_extraction_cleans_stale(tmp_path: Path):
    root = tmp_path
    _make_zips(root)
    songs_dir = root / "tmp" / "songs"
    _touch(songs_dir / "old_song" / "junk.txt")  # 上一份归档的孤儿

    unpack_inputs(resolve_paths(str(root)), force=True, assume_yes=True)

    assert (songs_dir / "new.txt").is_file()
    assert not (songs_dir / "old_song").exists()


def test_overwrite_select_skip(tmp_path: Path):
    """选择「跳过」时保留现有目录，不执行解压。"""
    root = tmp_path
    _make_zips(root)
    songs_dir = root / "tmp" / "songs"
    _touch(songs_dir / "old_song" / "junk.txt")
    # 模拟 dl/ 已存在，触发覆盖询问分支
    (root / "tmp" / "dl").mkdir(parents=True)

    with patch("arcpkg.unpack.select", return_value=1):
        unpack_inputs(resolve_paths(str(root)), force=False, assume_yes=False)

    assert (songs_dir / "old_song" / "junk.txt").is_file()
    assert not (songs_dir / "new.txt").is_file()


def test_overwrite_select_cancel(tmp_path: Path):
    """选择「取消」时抛出 ArcpkgError。"""
    root = tmp_path
    _make_zips(root)
    (root / "tmp" / "dl").mkdir(parents=True)

    with patch("arcpkg.unpack.select", return_value=-1):
        with pytest.raises(ArcpkgError, match="用户取消"):
            unpack_inputs(resolve_paths(str(root)))


def test_missing_dl_select_cancel_raises_missing_input(tmp_path: Path):
    """未找到 dl.zip 且用户选「取消」时抛出 MissingInput。"""
    root = tmp_path
    in_dir = root / "in"
    in_dir.mkdir(parents=True)
    songs_zip = in_dir / "songs.zip"
    with zipfile.ZipFile(songs_zip, "w") as zf:
        zf.writestr("songs/songlist", "{}")
    (root / "tmp" / "dl").mkdir(parents=True)  # 模拟 dl/ 已存在

    with patch("arcpkg.unpack.select", return_value=-1):
        with pytest.raises(MissingInput, match="用户取消"):
            unpack_inputs(resolve_paths(str(root)))
