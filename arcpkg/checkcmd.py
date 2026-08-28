"""产物自检：校验 packs/ 目录与 out/*.arcpkg 的结构完整性。

error 级发现会使 run/check 以非零退出；warning 仅提示。
"""

from __future__ import annotations

import os
import zipfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from arcpkg.console import err, info, warn


@dataclass
class Finding:
    severity: str  # "error" | "warning"
    where: str
    message: str


def _load_yaml(path: Path) -> object | None:
    """读取 YAML；缺失或无法解析均返回 None（由调用方报告）。"""
    if not path.is_file():
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f)
    except yaml.YAMLError:
        return None


def check_pack_dir(pack_dir: Path) -> list[Finding]:
    """校验单个曲包目录（index.yml / pack.yml / 各歌曲引用完整性）。"""
    findings: list[Finding] = []
    where = pack_dir.name

    index = _load_yaml(pack_dir / "index.yml")
    if index is None or not isinstance(index, list):
        findings.append(Finding("error", where, "index.yml 缺失或不是列表"))
        return findings

    identifiers: list[str] = []
    for asset in index:
        if not isinstance(asset, dict):
            findings.append(Finding("error", where, "index.yml 中存在非映射条目"))
            continue
        if asset.get("type") != "level":
            continue
        identifier = str(asset.get("identifier", ""))
        identifiers.append(identifier)

        song_dir = pack_dir / str(asset.get("directory", ""))
        arcproj = _load_yaml(song_dir / "project.arcproj")
        if arcproj is None or not isinstance(arcproj, dict):
            findings.append(
                Finding("error", where, f"{identifier}: project.arcproj 缺失或无法解析")
            )
            continue
        for chart in arcproj.get("charts") or []:
            if not isinstance(chart, dict):
                continue
            # 必填字段缺失即 error；可选字段（jacket/video）仅在声明时校验存在
            for key in ("chartPath", "audioPath"):
                ref = chart.get(key)
                if not ref:
                    findings.append(Finding("error", where, f"{identifier}: 缺少必填字段 {key}"))
                    continue
                if not (song_dir / str(ref)).is_file():
                    findings.append(
                        Finding("error", where, f"{identifier}: {key} 引用的文件不存在: {ref}")
                    )
            for key in ("jacketPath", "videoPath"):
                ref = chart.get(key)
                if ref and not (song_dir / str(ref)).is_file():
                    findings.append(
                        Finding("error", where, f"{identifier}: {key} 引用的文件不存在: {ref}")
                    )

    seen: set[str] = set()
    for identifier in identifiers:
        if identifier in seen:
            findings.append(Finding("error", where, f"levelIdentifiers 存在重复: {identifier}"))
        seen.add(identifier)

    # pack 资产声明与其封面
    inner_dirs = [
        entry
        for entry in sorted(os.listdir(pack_dir))
        if (pack_dir / entry / "pack.yml").is_file() and (pack_dir / entry).is_dir()
    ]
    for inner in inner_dirs:
        if not (pack_dir / inner / "pack.png").is_file():
            findings.append(Finding("error", where, f"{inner}/pack.png 封面缺失"))
    return findings


def check_archives(out_dir: Path, publisher: str = "") -> list[Finding]:
    """轻量校验各 .arcpkg：zip 可打开、index.yml 在根且可解析、声明文件齐全。"""
    findings: list[Finding] = []
    pattern = f"{publisher}*.arcpkg" if publisher else "*.arcpkg"
    for archive in sorted(out_dir.glob(pattern)):
        try:
            with zipfile.ZipFile(archive) as zf:
                names = set(zf.namelist())
                raw = zf.read("index.yml") if "index.yml" in names else None
        except (zipfile.BadZipFile, KeyError) as e:
            findings.append(Finding("error", archive.name, f"归档损坏或缺少 index.yml: {e}"))
            continue
        if raw is None:
            findings.append(Finding("error", archive.name, "归档根目录缺少 index.yml"))
            continue
        try:
            index = yaml.safe_load(raw)
        except yaml.YAMLError:
            findings.append(Finding("error", archive.name, "index.yml 无法解析"))
            continue
        if not isinstance(index, list):
            findings.append(Finding("error", archive.name, "index.yml 不是列表"))
            continue
        for asset in index:
            if isinstance(asset, dict):
                settings = str(asset.get("settingsFile", ""))
                directory = str(asset.get("directory", ""))
                if settings and f"{directory}/{settings}" not in names and settings not in names:
                    findings.append(
                        Finding(
                            "error",
                            archive.name,
                            f"{asset.get('identifier')}: 归档内缺少 {directory}/{settings}",
                        )
                    )
    return findings


def report(findings: list[Finding]) -> bool:
    """打印发现项；返回是否存在 error 级问题。"""
    errors = [f for f in findings if f.severity == "error"]
    warnings = [f for f in findings if f.severity == "warning"]

    for finding in errors:
        err(f"[{finding.where}] {finding.message}")
    for finding in warnings:
        warn(f"[{finding.where}] {finding.message}")
    if not findings:
        info("自检通过：未发现任何问题。")
    elif not errors:
        info(f"自检完成：{len(warnings)} 条警告，无 error。")
    return bool(errors)
