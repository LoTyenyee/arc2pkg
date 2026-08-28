"""把 tmp/dl/ 中零散的下载文件按歌曲整理到 charts/<song>/。

命名规则（与旧 arcaea_charts_sort.py 一致）：
- ``name_audio_X`` -> ``charts/name/X.ogg``
- ``name_X``       -> ``charts/name/X.aff``
- 无扩展名的 ``name`` -> ``charts/name/base.ogg``（基础音频）
- 其余文件去掉最长匹配的 ``name_`` 前缀后保留（如 ``name_cover.jpg`` -> cover.jpg）
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from arcpkg.console import info, warn
from arcpkg.errors import MissingInput
from arcpkg.fsutil import clean_recreate, link_or_copy

_AUDIO_DIFF = re.compile(r"^(.*)_audio_(0|1|2|3|4)$")
_CHART = re.compile(r"^(.*)_(0|1|2|3|4)$")


def sort_dl(dl_dir: Path, charts_dir: Path) -> tuple[int, int]:
    """执行整理，返回 (处理文件数, 歌曲分组数)。

    目录遍历使用排序后的确定顺序：目标名冲突时由覆盖顺序决定胜者，
    旧实现依赖 os.listdir 的任意顺序，结果不确定。
    """
    if not dl_dir.is_dir():
        raise MissingInput(f"源目录不存在: {dl_dir}（请先解压 in/dl.zip）")
    # charts 每轮全量重建：sort+merge 会重新灌入全部内容，先清空可杜绝
    # 上一轮残留（如已修复的 .pre 假谱面、陈旧 project.arcproj）混进本轮产物
    clean_recreate(charts_dir)

    all_names = sorted(
        name
        for name in os.listdir(dl_dir)
        if not name.startswith(".") and (dl_dir / name).is_file()
    )
    # .pre 是 Arcaea 未完成下载的占位后缀；若不剔除，sort 会剥掉它把半成品
    # 伪装成完整的 .aff/.ogg，进而在下游产出引用缺失的坏曲包
    files = [name for name in all_names if not name.lower().endswith(".pre")]
    skipped_pre = [name for name in all_names if name.lower().endswith(".pre")]

    # 第一遍：收集所有可能的 "name" 基础名
    candidates: set[str] = set()
    for name in files:
        base, ext = os.path.splitext(name)
        match_audio = _AUDIO_DIFF.match(base)
        match_chart = _CHART.match(base)
        if match_audio:
            candidates.add(match_audio.group(1))
        elif match_chart:
            candidates.add(match_chart.group(1))
        elif ext == "":
            candidates.add(base)

    # 第二遍：复制并重命名
    groups: set[str] = set()
    for name in files:
        base, ext = os.path.splitext(name)
        match_audio = _AUDIO_DIFF.match(base)
        match_chart = _CHART.match(base)

        if match_audio:
            group, dest_name = match_audio.group(1), f"{match_audio.group(2)}.ogg"
        elif match_chart:
            group, dest_name = match_chart.group(1), f"{match_chart.group(2)}.aff"
        else:
            # 其他文件：找最长匹配的基础名（防止 name_xxx 被误判）
            best = ""
            for cand in candidates:
                if base == cand or base.startswith(cand + "_"):
                    best = max(best, cand, key=len)
            group = best or base

            if base == group and ext == "":
                dest_name = "base.ogg"
            elif base.startswith(group + "_"):
                dest_name = base[len(group) + 1 :] + ext
            else:
                dest_name = name

        groups.add(group)
        dest_dir = charts_dir / group
        link_or_copy(dl_dir / name, dest_dir / dest_name)

    if skipped_pre:
        examples = "、".join(skipped_pre[:3]) + ("…" if len(skipped_pre) > 3 else "")
        warn(
            f"跳过 {len(skipped_pre)} 个未完成下载的 .pre 文件（{examples}）；"
            f"相关歌曲可能缺失谱面或音频，请重新导出 dl.zip 后重跑"
        )

    info(f"整理完成！处理 {len(files)} 个文件，{len(groups)} 个歌曲分组。")
    return len(files), len(groups)
