"""arcpkg 命令行入口：argparse 子命令分发，统一错误处理与退出码。

退出码约定：0 成功；1 预期错误（ArcpkgError/OSError/自检 error）；
2 用法错误（argparse 默认）；130 用户中断。
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

from arcpkg import __version__
from arcpkg.archive import archive_packs
from arcpkg.arcproj import generate_arcproj
from arcpkg.checkcmd import check_archives, check_pack_dir, report
from arcpkg.console import err, info, ok
from arcpkg.errors import ArcpkgError
from arcpkg.etr2byd import rename_etr
from arcpkg.merge_songs import merge_songs
from arcpkg.packing import build_single_pack, split_packs
from arcpkg.paths import resolve_paths
from arcpkg.sort_dl import sort_dl
from arcpkg.unpack import unpack_inputs

DEFAULT_PUBLISHER = "qings"

# run 的执行顺序；--start-at 由此派生
STAGES = ("unpack", "sort", "merge", "arcproj", "split", "archive")


def _opt(value: str | None, default: Path) -> Path:
    """子命令路径参数为空时回退到 Paths 默认值。"""
    return Path(value) if value else default


def cmd_run(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    start = STAGES.index(args.start_at)
    publisher: str = args.publisher

    if start <= STAGES.index("unpack"):
        unpack_inputs(
            paths,
            dl_zip=Path(args.dl_zip) if args.dl_zip else None,
            songs_zip=Path(args.songs_zip) if args.songs_zip else None,
            force=args.force,
            assume_yes=args.assume_yes,
        )
        ok("解压完成")
    if start <= STAGES.index("sort"):
        info("1. 整理 tmp/dl/ 中零散文件到各歌曲文件夹")
        sort_dl(paths.dl, paths.charts)
        ok("整理完成")
    if start <= STAGES.index("merge"):
        info("1b. 合并 songs 到 charts")
        merge_songs(paths.songs, paths.charts)
        ok("合并完成")
    if start <= STAGES.index("arcproj"):
        info("3. 生成 project.arcproj")
        generate_arcproj(paths.charts, paths.songs / "songlist")
        ok("arcproj 生成完成")
    if start <= STAGES.index("split"):
        if args.single_pack:
            name = args.single_pack or DEFAULT_PUBLISHER
            info(f"4. 单包模式：全部歌曲打入一个曲包 '{name}'")
            build_single_pack(
                paths.charts,
                paths.packs,
                name=name,
                publisher=publisher,
                fallback_image=paths.fallback_image,
            )
        else:
            info("4. 按 set 拆分歌曲为多个曲包")
            _, pack_count = split_packs(
                charts_dir=paths.charts,
                songlist_path=paths.songs / "songlist",
                packlist_path=paths.songs / "packlist",
                songs_dir=paths.songs,
                packs_dir=paths.packs,
                publisher=publisher,
                fallback_image=paths.fallback_image,
            )
            if pack_count == 0:
                err("没有可打包的歌曲，流水线中止")
                return 1
        ok("拆分完成")
    if start <= STAGES.index("archive"):
        info("5. 压缩各曲包为 .arcpkg")
        archive_packs(
            paths.packs,
            paths.out,
            publisher=publisher,
            jobs=args.jobs,
            skip_unchanged=not args.no_skip_unchanged,
        )

    if not args.skip_check:
        info("6. 自检产物")
        findings = []
        for pack_dir in sorted(p for p in paths.packs.iterdir() if p.is_dir()):
            findings.extend(check_pack_dir(pack_dir))
        findings.extend(check_archives(paths.out, publisher=f"{publisher}."))
        if report(findings):
            err("自检发现 error 级问题，请修正后重试")
            return 1

    ok(f"全部转换完成，产物位于 {paths.out}/")
    return 0


def cmd_unpack(args: argparse.Namespace) -> int:
    unpack_inputs(
        resolve_paths(args.root),
        dl_zip=Path(args.dl_zip) if args.dl_zip else None,
        songs_zip=Path(args.songs_zip) if args.songs_zip else None,
        force=args.force,
        assume_yes=args.assume_yes,
    )
    return 0


def cmd_sort(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    sort_dl(_opt(args.dl_dir, paths.dl), _opt(args.charts_dir, paths.charts))
    return 0


def cmd_merge(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    merge_songs(_opt(args.songs_dir, paths.songs), _opt(args.charts_dir, paths.charts))
    return 0


def cmd_arcproj(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    generate_arcproj(
        _opt(args.charts_dir, paths.charts),
        _opt(args.songlist, paths.songs / "songlist"),
    )
    return 0


def cmd_split(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    if args.single_pack:
        name = args.single_pack or DEFAULT_PUBLISHER
        build_single_pack(
            _opt(args.charts_dir, paths.charts),
            _opt(args.packs_dir, paths.packs),
            name=name,
            publisher=args.publisher,
            fallback_image=_opt(args.fallback_image, paths.fallback_image),
        )
        return 0
    _, pack_count = split_packs(
        charts_dir=_opt(args.charts_dir, paths.charts),
        songlist_path=_opt(args.songlist, paths.songs / "songlist"),
        packlist_path=_opt(args.packlist, paths.songs / "packlist"),
        songs_dir=_opt(args.songs_dir, paths.songs),
        packs_dir=_opt(args.packs_dir, paths.packs),
        publisher=args.publisher,
        fallback_image=_opt(args.fallback_image, paths.fallback_image),
    )
    return 1 if pack_count == 0 else 0


def cmd_archive(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    archive_packs(
        _opt(args.packs_dir, paths.packs),
        _opt(args.out_dir, paths.out),
        publisher=args.publisher,
        jobs=args.jobs,
        skip_unchanged=not args.no_skip_unchanged,
    )
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    paths = resolve_paths(args.root)
    packs_dir = _opt(args.packs_dir, paths.packs)
    findings = []
    if packs_dir.is_dir():
        for pack_dir in sorted(p for p in packs_dir.iterdir() if p.is_dir()):
            findings.extend(check_pack_dir(pack_dir))
    out_dir = _opt(args.out_dir, paths.out)
    if args.archives and out_dir.is_dir():
        findings.extend(check_archives(out_dir))
    return 1 if report(findings) else 0


def cmd_etr2byd(args: argparse.Namespace) -> int:
    rename_etr(
        Path(args.directory),
        dry_run=args.dry_run,
        force=args.force,
        verbose=args.verbose,
    )
    return 0


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", default=None, help="仓库根目录（默认自动探测，或 $ARCPKG_ROOT）")
    parser.add_argument("-y", "--assume-yes", action="store_true", help="所有交互询问自动回答 yes")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="arcpkg",
        description="将解包的 Arcaea 谱面转换为 ArcCreate 可导入的 .arcpkg 曲包。",
    )
    parser.add_argument("--version", action="version", version=f"arcpkg {__version__}")
    sub = parser.add_subparsers(
        dest="command",
        required=True,
        metavar="{run,unpack,sort,merge,arcproj,split,archive,check,etr2byd}",
    )

    p = sub.add_parser("run", help="执行完整流水线")
    _add_common(p)
    p.add_argument("--dl-zip", default=None, help="dl 包路径 (默认 <root>/in/dl.zip)")
    p.add_argument("--songs-zip", default=None, help="songs 包路径 (默认 <root>/in/songs.zip)")
    p.add_argument("-p", "--publisher", default=DEFAULT_PUBLISHER, help="发布者名称 (默认 qings)")
    p.add_argument("-f", "--force", action="store_true", help="覆盖已有 tmp/dl、tmp/songs 而不询问")
    p.add_argument(
        "--single-pack",
        nargs="?",
        const=DEFAULT_PUBLISHER,
        default=None,
        metavar="NAME",
        help="单包模式：全部歌曲打成一个包（包名默认 qings），封面用 in/pack.png",
    )
    p.add_argument("--jobs", type=int, default=None, help="并行压缩线程数 (默认 CPU 核数)")
    p.add_argument("--skip-check", action="store_true", help="跳过生成后的自检")
    p.add_argument(
        "--no-skip-unchanged", action="store_true", help="忽略内容清单，强制重新压缩所有曲包"
    )
    p.add_argument(
        "--start-at",
        choices=STAGES,
        default="unpack",
        help="从指定阶段开始执行（用于断点续跑，默认 unpack）",
    )
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("unpack", help="仅解压 in/dl.zip 与 in/songs.zip")
    _add_common(p)
    p.add_argument("--dl-zip", default=None)
    p.add_argument("--songs-zip", default=None)
    p.add_argument("-f", "--force", action="store_true")
    p.set_defaults(func=cmd_unpack)

    p = sub.add_parser("sort", help="整理 tmp/dl/ 零散文件到 tmp/charts/<song>/")
    _add_common(p)
    p.add_argument("--dl-dir", default=None)
    p.add_argument("--charts-dir", default=None)
    p.set_defaults(func=cmd_sort)

    p = sub.add_parser("merge", help="合并 songs/ 到 charts/")
    _add_common(p)
    p.add_argument("--songs-dir", default=None)
    p.add_argument("--charts-dir", default=None)
    p.set_defaults(func=cmd_merge)

    p = sub.add_parser("arcproj", help="为每个歌曲文件夹生成 project.arcproj")
    _add_common(p)
    p.add_argument("--charts-dir", default=None)
    p.add_argument("--songlist", default=None)
    p.set_defaults(func=cmd_arcproj)

    p = sub.add_parser("split", help="按 set 拆分歌曲为多个曲包")
    _add_common(p)
    p.add_argument("--charts-dir", default=None)
    p.add_argument("--songlist", default=None)
    p.add_argument("--packlist", default=None)
    p.add_argument("--songs-dir", default=None)
    p.add_argument("--packs-dir", default=None)
    p.add_argument("-p", "--publisher", default=DEFAULT_PUBLISHER)
    p.add_argument("--fallback-image", default=None)
    p.add_argument(
        "--single-pack", nargs="?", const=DEFAULT_PUBLISHER, default=None, metavar="NAME"
    )
    p.set_defaults(func=cmd_split)

    p = sub.add_parser("archive", help="压缩 tmp/packs/* 为 out/*.arcpkg")
    _add_common(p)
    p.add_argument("--packs-dir", default=None)
    p.add_argument("--out-dir", default=None)
    p.add_argument("-p", "--publisher", default=DEFAULT_PUBLISHER)
    p.add_argument("--jobs", type=int, default=None)
    p.add_argument("--no-skip-unchanged", action="store_true")
    p.set_defaults(func=cmd_archive)

    p = sub.add_parser("check", help="自检 packs/ 与 out/*.arcpkg 的结构完整性")
    _add_common(p)
    p.add_argument("--packs-dir", default=None)
    p.add_argument("--out-dir", default=None)
    p.add_argument("--archives", action="store_true", help="同时校验已压缩的 .arcpkg 归档")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("etr2byd", help="把目录树中的 4.aff 重命名为 3.aff（ETR->BYD，手动工具）")
    p.add_argument("directory", nargs="?", default=".", help="要搜索的根目录（默认当前目录）")
    p.add_argument("-n", "--dry-run", action="store_true", help="仅显示将执行的操作")
    p.add_argument("-f", "--force", action="store_true", help="覆盖已存在的目标文件 (3.aff)")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(func=cmd_etr2byd)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler: Callable[[argparse.Namespace], int] = args.func
    try:
        return handler(args)
    except ArcpkgError as e:
        err(str(e))
        return 1
    except OSError as e:
        err(f"文件系统错误: {e}")
        return 1
    except KeyboardInterrupt:
        err("用户中断")
        return 130
