"""把 tmp/packs/ 下各曲包压缩为 out/<packkey>.arcpkg（并行、幂等、清理陈旧产物）。

幂等策略：每个包对应一份内容清单 sidecar ``<packkey>.arcpkg.manifest.json``
（相对路径 -> [size, sha256]）。源文件 mtime 在重新解压后会变，因此用内容
哈希比对：清单一致则跳过重新压缩；sidecar 缺失/损坏视为需重建。
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from arcpkg import __version__
from arcpkg.console import info, ok, warn
from arcpkg.fsutil import dir_manifest
from arcpkg.ziptool import zip_dir_deterministic


@dataclass
class ArchiveStats:
    total: int = 0
    rebuilt: int = 0
    skipped: int = 0
    pruned: int = 0


def _manifest_path(out_dir: Path, pack_name: str) -> Path:
    return out_dir / f"{pack_name}.arcpkg.manifest.json"


def _load_manifest(path: Path) -> dict[str, tuple[int, str]] | None:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("generator_version") != __version__:
        return None
    files = data.get("files")
    if not isinstance(files, dict):
        return None
    result: dict[str, tuple[int, str]] = {}
    for rel, pair in files.items():
        if (
            not isinstance(rel, str)
            or not isinstance(pair, list)
            or len(pair) != 2
            or not isinstance(pair[0], int)
            or not isinstance(pair[1], str)
        ):
            return None
        result[rel] = (pair[0], pair[1])
    return result


def _write_manifest(path: Path, manifest: dict[str, tuple[int, str]]) -> None:
    payload = {
        "generator_version": __version__,
        "files": {rel: [size, sha] for rel, (size, sha) in sorted(manifest.items())},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def prune_stale_outputs(out_dir: Path, expected_names: set[str], publisher: str) -> int:
    """删除当前集合之外的陈旧 ``<publisher>.*.arcpkg`` 及其 sidecar。返回删除数。"""
    pruned = 0
    prefix = f"{publisher}."
    for candidate in sorted(out_dir.glob(f"{prefix}*.arcpkg")):
        name = candidate.name[: -len(".arcpkg")]
        if name in expected_names:
            continue
        warn(f"清理陈旧产物: {candidate.name}")
        candidate.unlink()
        sidecar = _manifest_path(out_dir, name)
        if sidecar.exists():
            sidecar.unlink()
        pruned += 1
    return pruned


def archive_packs(
    packs_dir: Path,
    out_dir: Path,
    *,
    publisher: str,
    jobs: int | None = None,
    skip_unchanged: bool = True,
) -> ArchiveStats:
    """压缩所有曲包。返回统计信息；无包可打包时抛异常。"""
    if not packs_dir.is_dir():
        raise FileNotFoundError(f"目录不存在: {packs_dir}")
    pack_dirs = sorted(d for d in packs_dir.iterdir() if d.is_dir())
    if not pack_dirs:
        raise FileNotFoundError(f"没有可压缩的曲包目录: {packs_dir}")

    out_dir.mkdir(parents=True, exist_ok=True)

    # 清理上次中断遗留的半成品
    for part in out_dir.glob("*.part"):
        part.unlink()

    stats = ArchiveStats(total=len(pack_dirs))
    stats.pruned = prune_stale_outputs(out_dir, {d.name for d in pack_dirs}, publisher)

    targets: list[tuple[Path, Path]] = []
    for pack_dir in pack_dirs:
        out_path = out_dir / f"{pack_dir.name}.arcpkg"
        manifest_path = _manifest_path(out_dir, pack_dir.name)
        if skip_unchanged and out_path.is_file():
            old = _load_manifest(manifest_path)
            if old is not None and old == dir_manifest(pack_dir):
                stats.skipped += 1
                continue
        targets.append((pack_dir, out_path))

    workers = jobs if jobs and jobs > 0 else min(len(targets) or 1, os.cpu_count() or 1)
    if targets:
        info(f"需要压缩 {len(targets)} 个曲包（并行度 {workers}）...")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                (pack_dir, out_path, pool.submit(zip_dir_deterministic, pack_dir, out_path))
                for pack_dir, out_path in targets
            ]
            for pack_dir, out_path, future in futures:
                future.result()
                pack_name = out_path.name[: -len(".arcpkg")]
                _write_manifest(_manifest_path(out_dir, pack_name), dir_manifest(pack_dir))
                ok(f"已生成 {out_path.name}")
                stats.rebuilt += 1

    info(
        f"压缩完成：共 {stats.total} 个曲包，新建/重建 {stats.rebuilt} 个，"
        f"未变化跳过 {stats.skipped} 个，清理陈旧 {stats.pruned} 个。"
    )
    return stats
