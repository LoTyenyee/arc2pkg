"""文件系统操作：硬链接优先的拷贝、原子写、内容清单。"""

from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path


def link_or_copy(src: Path | str, dst: Path | str) -> None:
    """硬链接优先；目标已存在则覆盖（对齐旧拷贝覆盖语义）；跨文件系统回退 copy2。

    参数可能是 str：shutil.copytree 内部以 os.path.join 拼接路径，
    传给 copy_function 的不一定是 Path 对象。

    不变式：下游步骤只允许目录项级操作（改名/新增/删除文件），不得原地改写
    已链接文件的内容——硬链接共享 inode，原地改写会波及所有链接位置。
    """
    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dst)
    except FileExistsError:
        dst.unlink()
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def copytree_merged(src: Path, dst: Path) -> None:
    """递归合并拷贝 src 到 dst（已存在文件被覆盖），使用 link_or_copy。"""
    shutil.copytree(src, dst, dirs_exist_ok=True, copy_function=link_or_copy)


def clean_recreate(path: Path) -> None:
    """清空并重建目录。"""
    if path.is_dir():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def atomic_write_text(path: Path, text: str) -> None:
    """先写 .part 再原子替换，统一 UTF-8 + LF。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def hash_file(path: Path) -> str:
    """流式计算 sha256。"""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dir_manifest(root: Path) -> dict[str, tuple[int, str]]:
    """目录内容清单：相对路径 -> (size, sha256)，按相对路径排序。

    供 out/ 幂等比对；源文件 mtime 在重新解压后会变，因此用内容哈希而非 mtime。
    """
    manifest: dict[str, tuple[int, str]] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink():
            rel = p.relative_to(root).as_posix()
            manifest[rel] = (p.stat().st_size, hash_file(p))
    return manifest
