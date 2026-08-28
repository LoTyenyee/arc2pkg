"""fsutil / ziptool 单测：原子写、硬链接回退、确定性 zip、清单哈希。"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from arcpkg.fsutil import atomic_write_text, dir_manifest, hash_file, link_or_copy
from arcpkg.ziptool import unzip_archive, zip_dir_deterministic


def _touch(path: Path, content: bytes = b"data") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def test_link_or_copy_overwrites(tmp_path: Path):
    src = tmp_path / "src.bin"
    dst = tmp_path / "sub" / "dst.bin"
    src.write_bytes(b"v1")
    link_or_copy(src, dst)
    assert dst.read_bytes() == b"v1"
    src.write_bytes(b"v2")
    link_or_copy(src, dst)  # 已存在 -> 覆盖
    assert dst.read_bytes() == b"v2"


def test_atomic_write_text_no_partial_left(tmp_path: Path):
    target = tmp_path / "a" / "b.txt"
    atomic_write_text(target, "内容\n")
    assert target.read_text(encoding="utf-8") == "内容\n"
    assert not list(target.parent.glob("*.part"))


def test_dir_manifest_hashes_content(tmp_path: Path):
    _touch(tmp_path / "a.bin", b"aaa")
    _touch(tmp_path / "b" / "c.bin", b"ccc")
    manifest = dir_manifest(tmp_path)
    assert set(manifest) == {"a.bin", "b/c.bin"}
    assert manifest["a.bin"] == (3, hash_file(tmp_path / "a.bin"))
    # 内容变化 -> 哈希变化
    _touch(tmp_path / "a.bin", b"A" * 3)
    assert dir_manifest(tmp_path)["a.bin"] != manifest["a.bin"]


def test_zip_roundtrip_deterministic_names(tmp_path: Path):
    src = tmp_path / "pack"
    _touch(src / "index.yml", b"[]")
    _touch(src / ".hidden", b"h")
    _touch(src / "inner" / "f.bin", bytes(range(256)))
    out1 = tmp_path / "one.arcpkg"
    out2 = tmp_path / "two.arcpkg"
    zip_dir_deterministic(src, out1)
    zip_dir_deterministic(src, out2)
    assert out1.read_bytes() == out2.read_bytes()  # 固定时间戳 + 排序 -> 字节一致
    assert not list(tmp_path.glob("*.part"))

    dest = tmp_path / "extracted"
    unzip_archive(out1, dest, label="test")
    with zipfile.ZipFile(out1) as zf:
        assert sorted(zf.namelist()) == [".hidden", "index.yml", "inner/f.bin"]
        assert zf.read("inner/f.bin") == bytes(range(256))
    assert (dest / "index.yml").read_bytes() == b"[]"


def test_zip_atomic_on_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """压缩中途失败时不应留下半成品 .arcpkg 或 .part。"""
    src = tmp_path / "pack"
    _touch(src / "ok.bin", b"x")
    out = tmp_path / "out.arcpkg"

    # 让源文件不可读（非 root 用户读取将抛 PermissionError, OSError 子类）
    (src / "ok.bin").chmod(0o000)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(OSError):
        zip_dir_deterministic(src, out)

    assert not out.exists()
    assert not list(tmp_path.glob("*.part"))
