"""archive 幂等与陈旧清理单测。"""

from __future__ import annotations

from pathlib import Path

from arcpkg.archive import archive_packs, prune_stale_outputs
from arcpkg.fsutil import clean_recreate


def _make_pack(packs_dir: Path, name: str, content: str) -> Path:
    pack = packs_dir / name
    (pack / "inner").mkdir(parents=True)
    (pack / "index.yml").write_text(content, encoding="utf-8")
    return pack


def test_archive_skip_unchanged_then_rebuild_on_change(tmp_path: Path):
    packs = tmp_path / "packs"
    out = tmp_path / "out"
    _make_pack(packs, "qings.A", "index-a\n")

    stats = archive_packs(packs, out, publisher="qings")
    assert (stats.rebuilt, stats.skipped) == (1, 0)
    pkg = out / "qings.A.arcpkg"
    assert pkg.is_file()
    mtime_first = pkg.stat().st_mtime_ns

    # 内容未变 -> 跳过（不重写文件）
    stats = archive_packs(packs, out, publisher="qings")
    assert (stats.rebuilt, stats.skipped) == (0, 1)
    assert pkg.stat().st_mtime_ns == mtime_first

    # 内容变化 -> 重建
    (packs / "qings.A" / "index.yml").write_text("index-changed\n", encoding="utf-8")
    stats = archive_packs(packs, out, publisher="qings")
    assert (stats.rebuilt, stats.skipped) == (1, 0)

    # --no-skip-unchanged 强制重建
    stats = archive_packs(packs, out, publisher="qings", skip_unchanged=False)
    assert stats.rebuilt == 1


def test_archive_prunes_stale_outputs(tmp_path: Path):
    packs = tmp_path / "packs"
    out = tmp_path / "out"
    clean_recreate(out)
    _make_pack(packs, "qings.A", "a\n")
    # 模拟上次运行残留的陈旧产物
    (out / "qings.Gone.arcpkg").write_bytes(b"stale")
    (out / "qings.Gone.arcpkg.manifest.json").write_text("{}", encoding="utf-8")
    (out / "unrelated.zip").write_bytes(b"user file")  # 非本工具前缀，不应被碰

    stats = archive_packs(packs, out, publisher="qings")
    assert stats.pruned == 1
    assert not (out / "qings.Gone.arcpkg").exists()
    assert not (out / "qings.Gone.arcpkg.manifest.json").exists()
    assert (out / "unrelated.zip").exists()
    assert (out / "qings.A.arcpkg").is_file()


def test_prune_stale_outputs_direct(tmp_path: Path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "qings.Gone.arcpkg").write_bytes(b"gone")
    (out / "qings.Keep.arcpkg").write_bytes(b"keep")
    (out / "other.pub.arcpkg").write_bytes(b"other")  # 非 qings. 前缀，不应触碰
    pruned = prune_stale_outputs(out, {"qings.Keep"}, "qings")
    assert pruned == 1
    assert not (out / "qings.Gone.arcpkg").exists()
    assert (out / "qings.Keep.arcpkg").exists()
    assert (out / "other.pub.arcpkg").exists()
