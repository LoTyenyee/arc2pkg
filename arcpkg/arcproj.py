"""为每个歌曲文件夹生成 project.arcproj（ArcCreate 工程文件）。

字段取值全部来自官方 songlist（按文件夹名 == id 匹配）；BPM 信息缺失时
直接报错终止（无默认值兜底）。YAML 发射经 yamlio 统一处理，引号策略与旧
手写实现保持一致；字段顺序与旧产物逐字段对齐。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from arcpkg.console import err, info, warn
from arcpkg.errors import ArcpkgError
from arcpkg.loaders import load_songlist
from arcpkg.models import ChartFolder, SongEntry, coerce_number
from arcpkg.naming import resolve_title
from arcpkg.yamlio import Q, free_text, write_yaml

# 各难度的基名与颜色（含 Beyond/Eternal 以防万一）
DIFFICULTIES = {
    0: ("Past", "#3A6B78FF"),
    1: ("Present", "#566947FF"),
    2: ("Future", "#482B54FF"),
    3: ("Beyond", "#505058FF"),
    4: ("Eternal", "#823E69FF"),
}
_FALLBACK_COLOR = "#888888FF"
_AFF_INDEX = re.compile(r"^(\d+)\.aff$")


def scan_chart_folder(folder: Path) -> ChartFolder | None:
    """扫描歌曲文件夹：无 .aff 时返回 None。纯读取，不做任何修改。"""
    indices = sorted(
        int(m.group(1)) for name in os.listdir(folder) if (m := _AFF_INDEX.match(name))
    )
    if not indices:
        return None
    return ChartFolder(
        name=folder.name,
        indices=indices,
        audio_for={idx: resolve_audio(folder, idx) for idx in indices},
        video=normalize_video_target(folder),
        jacket=resolve_jacket(folder),
    )


def resolve_audio(folder: Path, idx: int) -> str:
    """优先使用对应难度的 X.ogg，否则回退 base.ogg。"""
    if (folder / f"{idx}.ogg").is_file():
        return f"{idx}.ogg"
    return "base.ogg"


def normalize_video_target(folder: Path) -> str | None:
    """文件夹内存在视频（后缀大小写不敏感）即视为 base.mp4。"""
    return "base.mp4" if any(name.lower().endswith(".mp4") for name in os.listdir(folder)) else None


def normalize_video(folder: Path) -> tuple[str | None, list[str]]:
    """若存在视频则统一命名为 base.mp4。

    返回 (统一后的视频文件名或 None, 未处理的多余视频文件名列表)。
    多个视频时确定性选择排序后的第一个改名（旧实现依赖目录遍历顺序），
    其余保持原样并交由调用方警告。
    """
    videos = sorted(name for name in os.listdir(folder) if name.lower().endswith(".mp4"))
    if not videos:
        return None, []
    dst = folder / "base.mp4"
    consumed: str | None = None
    if "base.mp4" not in videos and not dst.exists():
        os.replace(folder / videos[0], dst)
        consumed = videos[0]
    extras = [name for name in videos if name != "base.mp4" and name != consumed]
    return "base.mp4", extras


def resolve_jacket(folder: Path) -> str | None:
    """封面临摹优先级 base.jpg > 1080_base.jpg；两者都缺时返回 None。"""
    if (folder / "base.jpg").is_file():
        return "base.jpg"
    if (folder / "1080_base.jpg").is_file():
        return "1080_base.jpg"
    return None


def build_project(cf: ChartFolder, entry: SongEntry) -> dict[str, object]:
    """构建 project.arcproj 对应的字典（纯函数，便于测试与对拍）。

    调用方需保证 entry.bpm_base 存在；cf.video/cf.jacket 已在扫描阶段定案
    （含缺失时的省略语义）。
    """
    # bpm_base 展示规范化：整数保持 int，浮点四舍五入到两位小数
    # （对齐旧 fmt_bpm 的输出；官方数据实际均为整数）
    assert entry.bpm_base is not None, "调用方需保证 bpm_base 存在"
    bpm_base_display: int | float = entry.bpm_base
    if isinstance(bpm_base_display, float):
        bpm_base_display = (
            int(bpm_base_display) if bpm_base_display.is_integer() else round(bpm_base_display, 2)
        )

    # bpmText：优先 songlist 原始 bpm 字段并数值化（保持旧的裸标量解析类型）；
    # 非数值按自由文本加引号处理；字段缺失时回退 bpm_base 本身
    if entry.bpm_raw is not None:
        bpm_text_value: object = coerce_number(entry.bpm_raw)
        if bpm_text_value is None:
            bpm_text_value = free_text(str(entry.bpm_raw))
    else:
        bpm_text_value = bpm_base_display

    title = free_text(resolve_title(entry.title_localized, entry.search_title, cf.name))
    composer = free_text(str(entry.artist) if entry.artist else "N/A")

    charts: list[dict[str, object]] = []
    for idx in cf.indices:
        diff_base, diff_color = DIFFICULTIES.get(idx, (f"Extra {idx}", _FALLBACK_COLOR))
        rating = entry.ratings.get(idx)

        chart: dict[str, object] = {
            "chartPath": f"{idx}.aff",
            "audioPath": cf.audio_for[idx],
        }
        if cf.jacket:
            chart["jacketPath"] = cf.jacket
        chart["baseBpm"] = bpm_base_display
        chart["bpmText"] = bpm_text_value
        chart["syncBaseBpm"] = True
        if cf.video:
            chart["videoPath"] = cf.video
        chart["title"] = title
        chart["composer"] = composer

        if rating is not None:
            chart["difficulty"] = f"{diff_base} {rating}"
            chart["chartConstant"] = rating
        else:
            chart["difficulty"] = f"{diff_base} ?"
            chart["chartConstant"] = Q("?")
        chart["difficultyColor"] = Q(diff_color)
        chart["skin"] = {"side": "conflict"}
        chart["previewEnd"] = 5000
        charts.append(chart)

    return {
        "lastOpenedChartPath": f"{cf.indices[0]}.aff",
        "charts": charts,
    }


def generate_arcproj(charts_dir: Path, songlist_path: Path) -> tuple[int, int]:
    """为 charts_dir 下每个含 .aff 的歌曲文件夹写 project.arcproj。

    返回 (生成数, 跳过数)。songlist 缺失/损坏、歌曲查不到 BPM 时抛异常终止。
    """
    if not charts_dir.is_dir():
        raise ArcpkgError(f"目录不存在: {charts_dir}（请先运行 sort 与 merge 步骤）")

    songlist = load_songlist(songlist_path)

    generated = 0
    skipped_no_charts = 0
    skipped_no_audio = 0
    for folder_name in sorted(os.listdir(charts_dir)):
        folder = charts_dir / folder_name
        if not folder.is_dir():
            continue

        cf = scan_chart_folder(folder)
        if cf is None:
            skipped_no_charts += 1
            continue

        # 音频与谱面缺一不可：缺失说明源不完整（常见于未剔除干净的 .pre 部分
        # 下载）。与 .pre 跳过同一策略——排除并响亮告警，不产出坏引用；
        # 结构性问题（目录/JSON 损坏）仍走致命路径。
        missing_audio = sorted({f for f in cf.audio_for.values() if not (folder / f).is_file()})
        if missing_audio:
            err(
                f"跳过歌曲 '{folder_name}'：缺失音频文件（{', '.join(missing_audio)}），"
                f"可能存在未完成下载（.pre）或源不完整，请重新导出 dl.zip 后重跑"
            )
            skipped_no_audio += 1
            continue

        entry = songlist.get(folder_name)
        if entry is None or entry.bpm_base is None:
            raise ArcpkgError(
                f"未获取到歌曲 '{folder_name}' 的 BPM 信息"
                f"（songlist 中无该歌曲或缺少 bpm_base），终止程序"
            )

        _, extras = normalize_video(folder)
        for extra in extras:
            warn(f"歌曲 '{folder_name}' 存在多个视频，'{extra}' 未被采用（保留原名打包）")
        if cf.jacket is None:
            warn(f"歌曲 '{folder_name}' 缺少封面 jpg，arcproj 将不含 jacketPath 字段")

        write_yaml(folder / "project.arcproj", build_project(cf, entry))
        generated += 1

    info(f"处理完成！成功生成 {generated} 个 project.arcproj 文件。")
    if skipped_no_charts:
        info(f"跳过 {skipped_no_charts} 个文件夹（无 .aff 谱面文件）。")
    if skipped_no_audio:
        warn(f"共跳过 {skipped_no_audio} 个歌曲（缺失音频，未生成 arcproj）。")
    return generated, skipped_no_charts + skipped_no_audio
