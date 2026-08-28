"""zip 解压/压缩（替代 bsdtar/zip/pv 外部命令）。"""

from __future__ import annotations

import os
import shutil
import zipfile
from pathlib import Path

from arcpkg.console import info


def unzip_archive(zip_path: Path, dest: Path, *, label: str | None = None) -> None:
    """解压 zip 到 dest，按百分比打印进度（替代 pv 进度条）。

    说明：无 UTF-8 标志的条目名由 zipfile 按 cp437 解码，与 bsdtar 的猜测
    逻辑可能有差异；官方资源包条目名均为 ASCII/带标志，实际不受影响。
    """
    label = label or zip_path.name
    total = 0
    with zipfile.ZipFile(zip_path) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        total = sum(i.file_size for i in infos)
        done = 0
        last_pct = -1
        for member in infos:
            zf.extract(member, dest)
            done += member.file_size
            pct = (done * 100) // total if total else 100
            if pct >= last_pct + 5 or pct == 100:
                last_pct = pct
                print(f"\r解压 {label}: {pct}% ({done}/{total} 字节)", end="", flush=True)
    print()
    info(f"已解压 {label} -> {dest}")


def zip_dir_deterministic(src: Path, out_path: Path, *, compresslevel: int = 6) -> None:
    """把 src 目录打包为 zip：条目按路径排序、固定时间戳；先写 .part 再原子替换。

    条目名使用相对 src 的路径（不带 ``./`` 前缀），对齐旧 ``zip -rq - .`` 产物形状；
    隐藏文件同样打包（对齐旧行为）。
    """
    files = sorted(p for p in src.rglob("*") if p.is_file())
    part = out_path.with_name(out_path.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=compresslevel) as zf:
            for p in files:
                rel = p.relative_to(src).as_posix()
                info_ = zipfile.ZipInfo(rel, date_time=(1980, 1, 1, 0, 0, 0))
                info_.compress_type = zipfile.ZIP_DEFLATED
                info_.external_attr = 0o644 << 16
                with p.open("rb") as fsrc, zf.open(info_, "w") as fdst:
                    shutil.copyfileobj(fsrc, fdst)
        os.replace(part, out_path)
    finally:
        if part.exists():
            part.unlink()
