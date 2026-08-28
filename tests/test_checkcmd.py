"""checkcmd 单测：引用缺失、identifier 重复、归档校验。"""

from __future__ import annotations

from pathlib import Path

from arcpkg.archive import zip_dir_deterministic
from arcpkg.checkcmd import check_archives, check_pack_dir


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _healthy_pack(root: Path) -> Path:
    pack = root / "qings.A"
    song = pack / "song_a"
    _write(song / "project.arcproj", "charts:\n- chartPath: 0.aff\n  audioPath: base.ogg\n")
    _write(song / "0.aff", "aff")
    _write(song / "base.ogg", "ogg")
    _write(pack / "inner" / "pack.yml", "packName: A\n")
    (pack / "inner" / "pack.png").write_bytes(b"png")
    index = (
        "- directory: song_a\n"
        "  identifier: qings.songa\n"
        "  settingsFile: project.arcproj\n"
        "  version: 0\n"
        "  type: level\n"
        "- directory: inner\n"
        "  identifier: qings.inner\n"
        "  settingsFile: pack.yml\n"
        "  version: 0\n"
        "  type: pack\n"
    )
    _write(pack / "index.yml", index)
    return pack


def test_healthy_pack_no_findings(tmp_path: Path):
    findings = check_pack_dir(_healthy_pack(tmp_path))
    assert [f.severity for f in findings if f.severity == "error"] == []


def test_missing_referenced_audio_is_error(tmp_path: Path):
    pack = _healthy_pack(tmp_path)
    (pack / "song_a" / "base.ogg").unlink()
    findings = check_pack_dir(pack)
    errors = [f.message for f in findings if f.severity == "error"]
    assert any("audioPath" in m for m in errors)


def test_duplicate_identifiers_are_error(tmp_path: Path):
    pack = _healthy_pack(tmp_path)
    _write(
        pack / "index.yml",
        (
            "- directory: song_a\n"
            "  identifier: qings.songa\n"
            "  settingsFile: project.arcproj\n"
            "  version: 0\n"
            "  type: level\n"
            # 第二条声明复用同一 identifier（不同文件夹映射到相同值）
            "- directory: song_a\n"
            "  identifier: qings.songa\n"
            "  settingsFile: project.arcproj\n"
            "  version: 0\n"
            "  type: level\n"
        ),
    )
    findings = check_pack_dir(pack)
    assert any("重复" in f.message for f in findings if f.severity == "error")


def test_unparsable_arcproj_is_error(tmp_path: Path):
    pack = _healthy_pack(tmp_path)
    (pack / "song_a" / "project.arcproj").write_text("a: [unclosed\n", encoding="utf-8")
    findings = check_pack_dir(pack)
    assert any("无法解析" in f.message for f in findings if f.severity == "error")


def test_missing_cover_is_error(tmp_path: Path):
    pack = _healthy_pack(tmp_path)
    (pack / "inner" / "pack.png").unlink()
    findings = check_pack_dir(pack)
    assert any("封面缺失" in f.message for f in findings if f.severity == "error")


def test_check_archives_valid_and_broken(tmp_path: Path):
    out = tmp_path / "out"
    out.mkdir()
    healthy = _healthy_pack(tmp_path / "src")
    zip_dir_deterministic(healthy, out / "qings.A.arcpkg")
    assert not [f for f in check_archives(out) if f.severity == "error"]

    broken = out / "qings.B.arcpkg"
    broken.write_bytes(b"not a zip")
    findings = check_archives(out)
    assert any(f.where == "qings.B.arcpkg" and f.severity == "error" for f in findings)
