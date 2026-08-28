"""packing 单测：归属判定（含边界语义）、封面查找、单包模式。"""

from __future__ import annotations

from pathlib import Path

from arcpkg.models import SongEntry
from arcpkg.packing import assign_packs, build_single_pack, find_pack_image
from tests._world import TINY_PNG


def _entry(sid: str, set_: str | None) -> SongEntry:
    return SongEntry(
        sid=sid,
        set_=set_,
        bpm_base=160,
        bpm_raw=None,
        ratings={0: 3.0},
        artist="a",
    )


def _make_charts(base: Path, names: list[str]) -> Path:
    charts = base / "charts"
    for name in names:
        folder = charts / name
        folder.mkdir(parents=True)
        (folder / "project.arcproj").write_text("lastOpenedChartPath: 0.aff\n")
    return charts


def test_assign_packlist_hit_uses_localized_name(tmp_path: Path):
    charts = _make_charts(tmp_path, ["song_a"])
    packlist = {"testpack": {"en": "Test Pack"}}
    packs = assign_packs(charts, {"song_a": _entry("song_a", "testpack")}, packlist, "qings")
    assert set(packs) == {"qings.Test_Pack"}
    pack = packs["qings.Test_Pack"]
    assert pack.display == "Test Pack"
    assert pack.inner == "testpack"
    assert pack.songs == ["song_a"]


def test_assign_append_merges_into_base(tmp_path: Path):
    charts = _make_charts(tmp_path, ["song_a", "song_b"])
    packlist = {"base": {"en": "Base"}}
    packs = assign_packs(
        charts,
        {
            "song_a": _entry("song_a", "base"),
            "song_b": _entry("song_b", "base_append_1"),
        },
        packlist,
        "qings",
    )
    assert set(packs) == {"qings.Base"}
    assert packs["qings.Base"].songs == ["song_a", "song_b"]


def test_assign_set_without_packlist_forms_own_pack(tmp_path: Path):
    charts = _make_charts(tmp_path, ["song_a"])
    packs = assign_packs(charts, {"song_a": _entry("song_a", "single")}, {}, "qings")
    assert set(packs) == {"qings.single"}


def test_assign_edge_semantics(tmp_path: Path):
    # 完全不在 songlist -> 兜底包；set 为 null -> 同样兜底；set 为空串 -> "unknown" 自成包
    charts = _make_charts(tmp_path, ["s_absent", "s_nullset", "s_emptyset"])
    songlist = {
        "s_nullset": _entry("s_nullset", None),
        "s_emptyset": _entry("s_emptyset", ""),
    }
    packs = assign_packs(charts, songlist, {}, "qings")
    assert packs["qings.Extra"].songs == ["s_absent", "s_nullset"]
    assert packs["qings.unknown"].songs == ["s_emptyset"]
    assert packs["qings.Extra"].inner == "Extra"
    assert packs["qings.Extra"].is_catchall
    assert not packs["qings.unknown"].is_catchall


def test_find_pack_image_case_insensitive(tmp_path: Path):
    pack_dir = tmp_path / "pack"
    pack_dir.mkdir()
    (pack_dir / "1080_SELECT_Base.PNG").write_bytes(TINY_PNG)
    found = find_pack_image(tmp_path, ["base"])
    assert found is not None and found.name == "1080_SELECT_Base.PNG"
    assert find_pack_image(tmp_path, ["missing"]) is None
    assert find_pack_image(tmp_path / "nope", ["base"]) is None


def test_build_single_pack_layout(tmp_path: Path):
    charts = _make_charts(tmp_path, ["song_a", "song_b"])
    fallback = tmp_path / "fallback.png"
    fallback.write_bytes(TINY_PNG)

    pack_root = build_single_pack(
        charts, tmp_path / "packs", name="qings", publisher="qings", fallback_image=fallback
    )
    assert pack_root.name == "qings.qings"
    index = (pack_root / "index.yml").read_text(encoding="utf-8")
    assert "identifier: qings.songa" in index and "identifier: qings.songb" in index
    pack_yml = (pack_root / "qings" / "pack.yml").read_text(encoding="utf-8")
    assert "packName: qings" in pack_yml
    assert (pack_root / "qings" / "pack.png").is_file()
