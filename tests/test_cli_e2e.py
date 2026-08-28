"""端到端测试：在合成世界上执行完整 CLI 流水线。"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from arcpkg.cli import main
from tests._world import SongSpec, WorldSpec, make_world

PACKLIST: list[dict[str, object]] = [{"id": "testpack", "name_localized": {"en": "Test Pack"}}]


def _default_spec() -> WorldSpec:
    return WorldSpec(
        songs=[
            SongSpec(sid="paid_a", set_="testpack"),
            SongSpec(sid="paid_b", set_="testpack_append_1"),  # 并入 testpack
            SongSpec(sid="free_c", set_="single", paid=False),  # songlist 有但 packlist 无
        ],
        packs=PACKLIST,
    )


def _run(root: Path, *extra: str) -> int:
    return main(["run", "--root", str(root), "--assume-yes", "--jobs", "2", *extra])


def test_full_pipeline_and_idempotence(tmp_path: Path):
    make_world(tmp_path, _default_spec())
    assert _run(tmp_path) == 0

    out = tmp_path / "out"
    # testpack（含 append 合并）+ single 自成包；无兜底包
    assert sorted(p.name for p in out.glob("*.arcpkg")) == [
        "qings.Test_Pack.arcpkg",
        "qings.single.arcpkg",
    ]

    # 包内容：index.yml 在根、内部 pack.yml/pack.png、付费歌与免费歌都在
    with zipfile.ZipFile(out / "qings.Test_Pack.arcpkg") as zf:
        names = set(zf.namelist())
        assert "index.yml" in names
        assert "testpack/pack.yml" in names
        assert "testpack/pack.png" in names
        assert "paid_a/project.arcproj" in names
        assert "paid_b/project.arcproj" in names
        arcproj = zf.read("paid_a/project.arcproj").decode("utf-8")
        assert "difficultyColor: '#3A6B78FF'" in arcproj
        assert "title: 'Paid A'" not in arcproj  # title_localized 未给时回退文件夹名
    single = zipfile.ZipFile(out / "qings.single.arcpkg")
    assert "free_c/project.arcproj" in set(single.namelist())
    single.close()

    # check 通过
    assert main(["check", "--root", str(tmp_path), "--archives"]) == 0

    # 二次运行：全部跳过（不重写产物）
    pkg = out / "qings.Test_Pack.arcpkg"
    mtime = pkg.stat().st_mtime_ns
    assert _run(tmp_path) == 0
    assert pkg.stat().st_mtime_ns == mtime


def test_prune_stale_after_song_removed(tmp_path: Path):
    make_world(tmp_path, _default_spec())
    assert _run(tmp_path) == 0
    out = tmp_path / "out"
    assert (out / "qings.single.arcpkg").is_file()

    # 从 packs 源头移除 single 包后仅重跑 archive 阶段 -> 陈旧包被清理
    import shutil

    shutil.rmtree(tmp_path / "tmp" / "packs" / "qings.single")
    assert main(["archive", "--root", str(tmp_path)]) == 0
    assert not (out / "qings.single.arcpkg").exists()
    assert (out / "qings.Test_Pack.arcpkg").exists()


def test_single_pack_mode(tmp_path: Path):
    make_world(tmp_path, _default_spec())
    assert _run(tmp_path, "--single-pack") == 0
    out = tmp_path / "out"
    assert [p.name for p in out.glob("*.arcpkg")] == ["qings.qings.arcpkg"]
    with zipfile.ZipFile(out / "qings.qings.arcpkg") as zf:
        names = set(zf.namelist())
        assert {"paid_a/project.arcproj", "free_c/project.arcproj"} <= names
        assert "qings/pack.yml" in names


def test_corrupt_songlist_fails_loudly(tmp_path: Path):
    make_world(tmp_path, _default_spec())
    # 先正常解压，再破坏 songlist
    assert main(["unpack", "--root", str(tmp_path), "-y"]) == 0
    songlist = tmp_path / "tmp" / "songs" / "songlist"
    songlist.write_text('{"songs": [', encoding="utf-8")

    rc = main(["arcproj", "--root", str(tmp_path)])
    assert rc == 1


def test_missing_songs_zip_is_fatal(tmp_path: Path):
    make_world(tmp_path, _default_spec())
    (tmp_path / "in" / "songs.zip").unlink()
    assert _run(tmp_path) == 1


def test_missing_bpm_base_is_fatal(tmp_path: Path):
    spec = WorldSpec(
        songs=[SongSpec(sid="paid_x", set_="testpack", bpm_base=None)],
        packs=PACKLIST,
    )
    make_world(tmp_path, spec)
    assert _run(tmp_path) == 1


def test_extra_pack_for_unknown_songs(tmp_path: Path):
    spec = WorldSpec(songs=[SongSpec(sid="paid_x", set_=None)], packs=PACKLIST)
    make_world(tmp_path, spec)
    assert _run(tmp_path) == 0
    # set 为 null 视同不在 songlist -> 兜底包
    assert [p.name for p in (tmp_path / "out").glob("*.arcpkg")] == ["qings.Extra.arcpkg"]
    with zipfile.ZipFile(tmp_path / "out" / "qings.Extra.arcpkg") as zf:
        assert "Extra/pack.yml" in set(zf.namelist())


def test_unpack_validates_top_level_layout(tmp_path: Path):
    """归档缺少顶层 dl/、songs/ 目录时应响亮报错而非静默错位。"""
    in_dir = tmp_path / "in"
    in_dir.mkdir(parents=True)
    with zipfile.ZipFile(in_dir / "dl.zip", "w") as zf:
        zf.writestr("loose.txt", b"x")  # 没有 dl/ 顶层目录
    with zipfile.ZipFile(in_dir / "songs.zip", "w") as zf:
        zf.writestr("songs/songlist", json.dumps({"songs": []}).encode())

    rc = main(["unpack", "--root", str(tmp_path), "-y"])
    assert rc == 1
