"""把解包的 songs/ 合并进 charts/：dl_ 开头文件夹去前缀补到对应歌曲，其余整文件夹并入。"""

from __future__ import annotations

import os
from pathlib import Path

from arcpkg.console import info
from arcpkg.errors import MissingInput
from arcpkg.fsutil import copytree_merged

# 非正式歌曲/特殊文件夹，不拷贝进 charts/
SKIP_FOLDERS = {"tutorial", "random", "pack"}


def merge_songs(songs_dir: Path, charts_dir: Path) -> tuple[int, int]:
    """执行合并，返回 (dl_ 额外信息文件夹数, 免费歌曲文件夹数)。"""
    if not songs_dir.is_dir():
        raise MissingInput(f"songs 目录不存在: {songs_dir}（请先解压 in/songs.zip）")
    charts_dir.mkdir(parents=True, exist_ok=True)

    dl_count = 0
    free_count = 0
    for entry in sorted(os.listdir(songs_dir)):
        src = songs_dir / entry
        if not src.is_dir() or entry in SKIP_FOLDERS:
            # 只处理目录；无后缀的 songlist 等文件自然跳过
            continue

        if entry.startswith("dl_"):
            dest = charts_dir / entry[3:]
            dl_count += 1
        else:
            dest = charts_dir / entry
            free_count += 1
        copytree_merged(src, dest)

    info(f"合并完成！处理 {dl_count} 个 dl_ 额外信息文件夹，{free_count} 个免费歌曲文件夹。")
    return dl_count, free_count
