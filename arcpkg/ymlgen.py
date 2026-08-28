"""生成 ArcCreate 曲包的 pack.yml 与 index.yml。"""

from __future__ import annotations

from pathlib import Path

from arcpkg.console import warn
from arcpkg.models import LevelEntry
from arcpkg.yamlio import write_yaml


def build_pack_yml(
    display: str, fallback_name: str, image_name: str, identifiers: list[str]
) -> dict[str, object]:
    return {
        "packName": display if display else fallback_name,
        "imagePath": image_name,
        "levelIdentifiers": identifiers,
    }


def build_index_yml(
    entries: list[LevelEntry], inner: str, publisher: str
) -> list[dict[str, object]]:
    """关卡资产声明在前，pack 资产声明追加在后（对齐旧产物顺序）。"""
    assets: list[dict[str, object]] = [
        {
            "directory": entry.directory,
            "identifier": entry.identifier,
            "settingsFile": "project.arcproj",
            "version": 0,
            "type": "level",
        }
        for entry in entries
    ]
    assets.append(
        {
            "directory": inner,
            "identifier": f"{publisher}.{inner}",
            "settingsFile": "pack.yml",
            "version": 0,
            "type": "pack",
        }
    )
    return assets


def write_pack_files(
    pack_root: Path,
    inner: str,
    entries: list[LevelEntry],
    *,
    publisher: str,
    display: str = "",
    image_name: str = "pack.png",
) -> None:
    """在 pack_root 下写入 <inner>/pack.yml 与根级 index.yml。

    entries 由调用方按文件夹名排序传入（旧实现依赖 iterdir 任意顺序，
    导致 levelIdentifiers 每次运行可能不同）；identifier 碰撞仅告警不改名。
    """
    identifiers = [entry.identifier for entry in entries]
    seen: set[str] = set()
    duplicates: list[str] = []
    for identifier in identifiers:
        if identifier in seen and identifier not in duplicates:
            duplicates.append(identifier)
        seen.add(identifier)
    for identifier in duplicates:
        warn(f"identifier 冲突：'{identifier}' 被多个不同文件夹映射到同一值，导入后行为未定义")

    inner_dir = pack_root / inner
    inner_dir.mkdir(parents=True, exist_ok=True)
    write_yaml(inner_dir / "pack.yml", build_pack_yml(display, inner, image_name, identifiers))
    write_yaml(pack_root / "index.yml", build_index_yml(entries, inner, publisher))
