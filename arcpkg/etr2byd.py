"""把目录树中所有名为 4.aff 的谱面重命名为 3.aff（ETR -> BYD）。

独立工具，不参与 run 默认链路（ArcCreate 不支持读取 ETR，需要时手动执行）。
"""

from __future__ import annotations

import os
from pathlib import Path

from arcpkg.console import info
from arcpkg.errors import ArcpkgError


def rename_etr(
    root_dir: Path, *, dry_run: bool = False, force: bool = False, verbose: bool = False
) -> tuple[int, int]:
    """递归重命名 4.aff 为 3.aff，返回 (重命名数, 跳过数)。"""
    root = root_dir.resolve()
    if not root.is_dir():
        raise ArcpkgError(f"'{root_dir}' 不是一个有效目录")

    matches = sorted(root.rglob("4.aff"))
    if not matches:
        info(f"在 '{root_dir}' 中未找到任何 '4.aff' 文件")
        return 0, 0

    info(f"找到 {len(matches)} 个 '4.aff' 文件")
    renamed = 0
    skipped = 0
    for src in matches:
        dst = src.with_name("3.aff")
        if dst.exists() and not force:
            if verbose:
                info(f"  跳过 {src}（目标已存在，使用 --force 强制覆盖）")
            skipped += 1
            continue
        if dry_run:
            info(f"  [模拟] {src} -> {dst}")
            renamed += 1
            continue
        try:
            os.replace(src, dst)
            if verbose:
                info(f"  已重命名 {src} -> {dst}")
            renamed += 1
        except OSError as e:
            raise ArcpkgError(f"重命名失败 {src} -> {dst}: {e}") from e

    suffix = "模拟运行，将会重命名" if dry_run else "实际重命名"
    info(f"{suffix} {renamed} 个文件，跳过 {skipped} 个。")
    return renamed, skipped
