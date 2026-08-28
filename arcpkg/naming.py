"""命名、本地化取值等共享工具（收敛原先散落各脚本的重复实现）。"""

from __future__ import annotations

import re


def localized_name(value: object) -> str | None:
    """name_localized 取值：优先 en，否则首个非空值；无可用值返回 None。"""
    if isinstance(value, dict):
        en = value.get("en")
        if en:
            return str(en)
        for v in value.values():
            if v:
                return str(v)
    return None


def resolve_title(title_localized: object, search_title: object, folder_name: str) -> str:
    """标题优先级：title_localized(en 否则首个值) > search_title.ja[0] > ko[0] > 文件夹名。"""
    name = localized_name(title_localized)
    if name:
        return name
    if isinstance(search_title, dict):
        for lang in ("ja", "ko"):
            lst = search_title.get(lang)
            if isinstance(lst, list) and lst:
                return str(lst[0])
    return folder_name


def canonical_set(raw: str) -> str:
    """去掉末尾 _append_<数字> 段，使追加章节并入基础包（alice_append_1 -> alice）。"""
    return re.sub(r"_append_\d+$", "", str(raw))


def sanitize(name: object) -> str:
    """转为安全的内部包文件夹名（ASCII）：空白转下划线，仅保留 [0-9A-Za-z.-]。

    修复记录：旧实现的字符类误写了 ``\\\\``，导致反斜杠被保留。
    """
    s = str(name).strip().replace(" ", "_")
    s = re.sub(r"[^0-9A-Za-z_.\-]+", "", s)
    return s or "unknown"


def safe_filename(name: object) -> str:
    """转为安全文件名（保留 Unicode/中文）：空格转下划线，剔除路径非法字符。"""
    s = str(name).strip().replace(" ", "_")
    s = re.sub(r'[\\/:*?"<>|]', "", s)
    s = s.strip().strip(".")
    return s or "unknown"


def level_identifier(publisher: str, directory: str) -> str:
    """构造关卡 identifier：publisher + 去空格去下划线的文件夹名（沿用旧规则）。

    不同文件夹名可能映射到同一 identifier（如 ``a_b`` 与 ``ab``）；
    碰撞不改变行为，由 check 子命令负责告警。
    """
    mangled = directory.replace(" ", "").replace("_", "")
    return f"{publisher}.{mangled}"
