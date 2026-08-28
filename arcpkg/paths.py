"""路径解析：默认锚定仓库根，摆脱「必须从根目录运行」的约束。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# 包目录位于 <仓库根>/arcpkg/，其上一级即仓库根
_REPO_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Paths:
    """以仓库根为锚的各目录位置（均为绝对路径）。"""

    root: Path

    @property
    def in_dir(self) -> Path:
        return self.root / "in"

    @property
    def out(self) -> Path:
        return self.root / "out"

    @property
    def tmp(self) -> Path:
        return self.root / "tmp"

    @property
    def dl(self) -> Path:
        return self.tmp / "dl"

    @property
    def songs(self) -> Path:
        return self.tmp / "songs"

    @property
    def charts(self) -> Path:
        return self.tmp / "charts"

    @property
    def packs(self) -> Path:
        return self.tmp / "packs"

    @property
    def fallback_image(self) -> Path:
        return self.in_dir / "pack.png"


def resolve_paths(root: str | os.PathLike[str] | None = None) -> Paths:
    """:param root: 显式指定优先；其次 $ARCPKG_ROOT；最后按包位置自动探测仓库根。"""
    if root is None:
        root = os.environ.get("ARCPKG_ROOT") or _REPO_ROOT
    return Paths(Path(root).resolve())
