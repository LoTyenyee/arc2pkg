"""解压输入包 in/dl.zip 与 in/songs.zip 到 tmp/（替代 bash + bsdtar + pv 编排）。"""

from __future__ import annotations

import shutil
from pathlib import Path

from arcpkg.console import info, select, warn
from arcpkg.errors import ArcpkgError, MissingInput
from arcpkg.paths import Paths
from arcpkg.ziptool import unzip_archive


def _handle_existing(target_dir: Path, *, force: bool, assume_yes: bool) -> bool:
    """目标目录已存在时让用户选择处理方式；返回是否需要解压。

    ``--force`` / ``-y`` 直接覆盖；否则弹出三选项菜单：
    覆盖 / 跳过 / 取消。
    """
    if force or assume_yes:
        return True
    choice = select(
        f"检测到 {target_dir.name}/ 已存在，如何处理？",
        ["覆盖解压（清空旧文件）", "跳过，使用现有目录", "取消"],
        default=1,
    )
    if choice == -1:
        raise ArcpkgError("用户取消操作")
    if choice == 0:
        return True
    warn(f"跳过解压，使用现有 {target_dir}/")
    return False


def _extract_checked(zip_path: Path, dest_parent: Path, expected_dir: Path, label: str) -> None:
    """解压并校验归档顶层布局符合预期（归档应自带 <expected_dir>/ 顶层目录）。

    覆盖解压前先清掉目标目录：往旧目录里混着解压会残留上一份归档的孤儿文件
    （例如重新导出的 dl.zip 里已不存在的歌曲），违背「覆盖」语义。
    注意只删不建——顶层布局校验依赖「解压后该目录由归档自身产出」。
    """
    if expected_dir.is_dir():
        shutil.rmtree(expected_dir)
    unzip_archive(zip_path, dest_parent, label=label)
    if not expected_dir.is_dir():
        raise ArcpkgError(f"解压后未找到 {expected_dir}/：请确认 {zip_path} 的顶层目录结构")


def unpack_inputs(
    paths: Paths,
    *,
    dl_zip: Path | None = None,
    songs_zip: Path | None = None,
    force: bool = False,
    assume_yes: bool = False,
) -> None:
    """按旧 run.sh 的决策树解压两个输入；songs.zip 为必需输入。

    :param dl_zip: dl 包路径，默认 ``<root>/in/dl.zip``
    :param songs_zip: songs 包路径，默认 ``<root>/in/songs.zip``
    :param force: 等价于对覆盖询问回答 yes
    """
    dl_zip = dl_zip or paths.in_dir / "dl.zip"
    songs_zip = songs_zip or paths.in_dir / "songs.zip"
    paths.tmp.mkdir(parents=True, exist_ok=True)

    info("0. 解压 in/dl.zip")
    if dl_zip.is_file():
        if not paths.dl.is_dir() or _handle_existing(paths.dl, force=force, assume_yes=assume_yes):
            _extract_checked(dl_zip, paths.tmp, paths.dl, "dl.zip")
    elif paths.dl.is_dir():
        choice = select(
            "未找到 in/dl.zip，但 tmp/dl/ 已存在，如何处理？",
            ["跳过，使用现有 tmp/dl/", "取消"],
            default=0,
        )
        if choice == -1:
            raise MissingInput("未找到 in/dl.zip 且用户取消，无法继续")
        warn("跳过解压，使用现有 tmp/dl/")
    else:
        raise MissingInput("未找到 in/dl.zip 且 tmp/dl/ 不存在，无法继续")

    info("0b. 解压 in/songs.zip (必需)")
    if not songs_zip.is_file():
        raise MissingInput("未找到 in/songs.zip（必需输入），无法继续")
    if not paths.songs.is_dir() or _handle_existing(
        paths.songs, force=force, assume_yes=assume_yes
    ):
        _extract_checked(songs_zip, paths.tmp, paths.songs, "songs.zip")
