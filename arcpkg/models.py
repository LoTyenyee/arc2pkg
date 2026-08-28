"""核心数据模型与标量规范化。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


def coerce_number(value: object) -> int | float | None:
    """把数值/数值字符串规范化为 int（积分时）/float；不可解析返回 None。

    用于 bpm_base/rating/bpmText 等「JSON 里可能是数字也可能是字符串」的字段，
    保证发射到 YAML 时保持与旧手写实现相同的解析类型（裸标量数字）。
    """
    if isinstance(value, bool):  # bool 是 int 子类，显式排除
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    if isinstance(value, str):
        s = value.strip()
        if re.fullmatch(r"-?\d+", s):
            return int(s)
        try:
            f = float(s)
        except ValueError:
            return None
        return int(f) if f.is_integer() else f
    return None


@dataclass
class SongEntry:
    """songlist 中一首歌的精简视图。"""

    sid: str
    set_: str | None  # 原始 set 字段；缺失或为 null 时为 None
    bpm_base: int | float | None  # 缺失时为 None（arcproj 步骤视为致命错误）
    bpm_raw: object  # songlist 的原始 bpm 字段（str/int/float/None）
    ratings: dict[int, int | float] = field(default_factory=dict)  # ratingClass -> rating
    artist: object = None
    title_localized: object = None
    search_title: object = None


@dataclass
class Pack:
    """一个待生成曲包的归属信息。"""

    key: str  # 包目录名，如 qings.Eternal_Core / qings.Extra
    display: str  # pack.yml 的 packName 显示名
    inner: str  # 包内部子文件夹名
    canonical: str = "unknown"  # 触发建包的规范化 set（封面查找用）
    is_catchall: bool = False  # 是否兜底包（完全查不到 set 的歌曲）
    songs: list[str] = field(default_factory=list)  # 收纳的歌曲文件夹名


@dataclass
class ChartFolder:
    """对一个歌曲文件夹的扫描结果（纯数据，无副作用）。"""

    name: str
    indices: list[int]  # 出现的谱面难度序号（升序）
    audio_for: dict[int, str]  # idx -> 实际使用的音频文件名
    video: str | None = None  # 统一后的视频文件名（base.mp4）或 None
    jacket: str | None = None  # 封面文件名；两种封面都缺时为 None


@dataclass(frozen=True)
class LevelEntry:
    """index.yml 中的一条关卡资产声明。"""

    directory: str
    identifier: str
