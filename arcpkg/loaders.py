"""官方 songlist / packlist 加载器（损坏即响亮报错，不再吞成空表）。"""

from __future__ import annotations

import json
from pathlib import Path

from arcpkg.console import warn
from arcpkg.errors import ArcpkgError, BadJson, MissingInput
from arcpkg.models import SongEntry, coerce_number


def load_json_strict(path: Path, what: str) -> object:
    """读取 JSON；缺失抛 MissingInput，损坏抛 BadJson（含行列号）。"""
    if not path.exists():
        raise MissingInput(f"{what}不存在: {path}")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise BadJson(f"{what}无法解析: {path}（第 {e.lineno} 行第 {e.colno} 列: {e.msg}）") from e
    except OSError as e:
        raise ArcpkgError(f"{what}读取失败: {path}: {e}") from e


def load_songlist(path: Path) -> dict[str, SongEntry]:
    """读取官方 songlist，返回 id -> SongEntry。"""
    data = load_json_strict(path, "官方 songlist")
    if not isinstance(data, dict) or not isinstance(data.get("songs"), list):
        raise BadJson(f"官方 songlist 结构不符合预期（缺少 songs 列表）: {path}")

    result: dict[str, SongEntry] = {}
    for song in data["songs"]:
        if not isinstance(song, dict):
            continue
        sid = song.get("id")
        if not sid:
            continue
        ratings: dict[int, int | float] = {}
        for diff in song.get("difficulties") or []:
            if not isinstance(diff, dict) or "ratingClass" not in diff:
                continue
            rating = coerce_number(diff.get("rating"))
            if rating is None:
                continue
            ratings[int(diff["ratingClass"])] = rating
        result[str(sid)] = SongEntry(
            sid=str(sid),
            set_=song.get("set"),
            bpm_base=coerce_number(song.get("bpm_base")),
            bpm_raw=song.get("bpm"),
            ratings=ratings,
            artist=song.get("artist"),
            title_localized=song.get("title_localized"),
            search_title=song.get("search_title"),
        )
    return result


def load_packlist(path: Path) -> dict[str, object]:
    """读取 packlist，返回 {id: name_localized 原始值}。

    兼容 JSON 数组或含列表字段的对象两种形态；文件缺失/损坏时响亮警告并按
    空表继续（对齐旧行为的容错，但不再静默）。
    """
    if not path.exists():
        warn(f"未找到 packlist: {path}，所有歌曲将不按官方包归类")
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data: object = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        warn(f"packlist 无法解析（{e}），按空表继续: {path}")
        return {}

    items: list[object] = []
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list):
                items = value
                break
    else:
        return {}

    result: dict[str, object] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        iid = item.get("id")
        if not iid:
            continue
        result[str(iid)] = item.get("name_localized")
    return result
