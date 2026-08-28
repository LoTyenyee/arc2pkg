"""按 songlist 的 set 字段把歌曲拆分为多个曲包，并物化到 packs/ 目录。

归属判定（与旧 split_packs.py 一致，含边界语义）：
1. 规范化 set（去掉末尾 ``_append_<数字>``）在 packlist 中 -> 官方包（显示名取 packlist）；
2. 歌曲在 songlist 但 packlist 无此包（如 single）-> 以规范化 set 自身为名成包；
3. 完全不在 songlist、或 set 为 null -> 兜底包 ``<publisher>.Extra``；
   （set 为空串时视为在 songlist，以 "unknown" 为名成包——复刻旧实现的边界行为）
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from pathlib import Path

from arcpkg.console import info, warn
from arcpkg.errors import ArcpkgError
from arcpkg.fsutil import clean_recreate, copytree_merged
from arcpkg.loaders import load_packlist, load_songlist
from arcpkg.models import LevelEntry, Pack, SongEntry
from arcpkg.naming import canonical_set, level_identifier, localized_name, safe_filename, sanitize
from arcpkg.ymlgen import write_pack_files

CATCHALL_KEY_SUFFIX = "Extra"
CATCHALL_DISPLAY = "Extra"


def assign_packs(
    charts_dir: Path,
    songlist: Mapping[str, SongEntry],
    packlist: Mapping[str, object],
    publisher: str,
) -> dict[str, Pack]:
    """扫描 charts_dir 下含 project.arcproj 的歌曲文件夹，返回 packkey -> Pack。

    songlist 传 {id: SongEntry}，packlist 传 {id: name_localized 原始值}。
    """
    packs: dict[str, Pack] = {}
    for entry_name in sorted(os.listdir(charts_dir)):
        src = charts_dir / entry_name
        if not src.is_dir() or not (src / "project.arcproj").is_file():
            continue

        song_entry = songlist.get(entry_name)
        raw_set = song_entry.set_ if song_entry is not None else None
        in_songlist = raw_set is not None
        set_raw = raw_set if raw_set else "unknown"
        canonical = canonical_set(set_raw)

        if canonical in packlist:
            display = localized_name(packlist[canonical]) or canonical
            is_catchall = False
        elif in_songlist:
            display = canonical
            is_catchall = False
        else:
            display = CATCHALL_DISPLAY
            is_catchall = True

        packkey = (
            f"{publisher}.{CATCHALL_KEY_SUFFIX}"
            if is_catchall
            else f"{publisher}.{safe_filename(display)}"
        )
        if packkey not in packs:
            packs[packkey] = Pack(
                key=packkey,
                display=display,
                inner=CATCHALL_KEY_SUFFIX if is_catchall else sanitize(canonical),
                canonical=canonical,
                is_catchall=is_catchall,
            )
        packs[packkey].songs.append(entry_name)
    return packs


def find_pack_image(songs_dir: Path, candidates: list[str]) -> Path | None:
    """在 songs/pack/ 下查找 ``1080_select_<候选名>.png``（大小写不敏感）。"""
    pack_dir = songs_dir / "pack"
    if not pack_dir.is_dir():
        return None
    for candidate in candidates:
        target = f"1080_select_{candidate}.png".lower()
        for entry in sorted(os.listdir(pack_dir)):
            if entry.lower() == target:
                return pack_dir / entry
    return None


def place_cover(
    pack_root: Path,
    inner: str,
    image_src: Path | None,
    fallback_image: Path,
    *,
    warn_on_fallback: bool = True,
) -> None:
    """放置封面：官方包优先 songs/pack 封面，缺失回退 fallback_image。"""
    dst = pack_root / inner / "pack.png"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if image_src and image_src.is_file():
        shutil.copy2(image_src, dst)
    elif fallback_image.is_file():
        shutil.copy2(fallback_image, dst)
        if warn_on_fallback:
            warn(f"未找到 songs/pack 封面，回退使用 {fallback_image}")
    else:
        warn(f"未找到任何封面图片，{dst} 缺失")


def materialize_packs(
    packs: dict[str, Pack],
    *,
    charts_dir: Path,
    packs_dir: Path,
    songs_dir: Path,
    fallback_image: Path,
    publisher: str,
) -> int:
    """把歌曲扇出到各包目录并写入 pack.yml/index.yml 与封面。返回包数量。"""
    clean_recreate(packs_dir)

    copied = 0
    for pack in packs.values():
        pack_root = packs_dir / pack.key
        inner_dir = pack_root / pack.inner
        inner_dir.mkdir(parents=True, exist_ok=True)
        for song in pack.songs:
            copytree_merged(charts_dir / song, pack_root / song)
            copied += 1

        entries = [
            LevelEntry(directory=song, identifier=level_identifier(publisher, song))
            for song in sorted(pack.songs)
        ]
        image_src = (
            None if pack.is_catchall else find_pack_image(songs_dir, [pack.canonical, pack.inner])
        )
        place_cover(
            pack_root,
            pack.inner,
            image_src,
            fallback_image,
            warn_on_fallback=not pack.is_catchall,
        )
        write_pack_files(pack_root, pack.inner, entries, publisher=publisher, display=pack.display)
        info(f"曲包 '{pack.key}' (显示名: {pack.display}) 生成完成，含 {len(entries)} 首歌曲")

    info(f"已拷贝 {copied} 个歌曲文件夹到 {len(packs)} 个曲包于 {packs_dir}/")
    return len(packs)


def build_single_pack(
    charts_dir: Path,
    packs_dir: Path,
    *,
    name: str,
    publisher: str,
    fallback_image: Path,
) -> Path:
    """单包模式：所有歌曲打成一个包，封面固定使用 fallback_image。返回包目录。"""
    songs = (
        sorted(
            entry
            for entry in os.listdir(charts_dir)
            if (charts_dir / entry / "project.arcproj").is_file()
        )
        if charts_dir.is_dir()
        else []
    )
    if not songs:
        raise ArcpkgError("没有可打包的歌曲文件夹（均需含 project.arcproj），请先运行前面的步骤")

    inner = sanitize(name)
    pack_root = packs_dir / f"{publisher}.{safe_filename(name)}"
    clean_recreate(pack_root)
    for song in songs:
        copytree_merged(charts_dir / song, pack_root / song)

    entries = [
        LevelEntry(directory=song, identifier=level_identifier(publisher, song)) for song in songs
    ]
    place_cover(pack_root, inner, None, fallback_image)
    write_pack_files(pack_root, inner, entries, publisher=publisher, display=name)
    info(f"单包模式：已将 {len(songs)} 首歌曲打入 '{pack_root.name}' (显示名: {name})")
    return pack_root


def split_packs(
    *,
    charts_dir: Path,
    songlist_path: Path,
    packlist_path: Path,
    songs_dir: Path,
    packs_dir: Path,
    publisher: str,
    fallback_image: Path,
) -> tuple[int, int]:
    """拆分入口：加载官方数据并物化所有曲包。返回 (拷贝歌曲数, 包数)。"""
    if not charts_dir.is_dir():
        raise ArcpkgError(f"目录不存在: {charts_dir}（请先生成 project.arcproj）")

    songlist = load_songlist(songlist_path)
    packlist = load_packlist(packlist_path)
    packs = assign_packs(charts_dir, songlist, packlist, publisher)
    if not packs:
        warn("没有可打包的歌曲文件夹（均需含 project.arcproj）。")
        return 0, 0

    copied = sum(len(pack.songs) for pack in packs.values())
    materialize_packs(
        packs,
        charts_dir=charts_dir,
        packs_dir=packs_dir,
        songs_dir=songs_dir,
        fallback_image=fallback_image,
        publisher=publisher,
    )
    return copied, len(packs)
