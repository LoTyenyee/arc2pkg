"""统一的 YAML 发射层：结构交给 PyYAML，引号策略复刻旧的保守规则。

背景：旧 generate_arcproj.py 手写 YAML 拼接 + 自制加引号规则，因为 ArcCreate
的 YAML 解析器对某些裸标量会报 ``did not find expected key``。PyYAML 按 spec
只会在「必要」时加引号（如含 `` #``、起首指示符），比旧规则宽松；为不拿
无法离线验证的外部解析器冒险，这里用自定义 Q 类型强制复刻旧的保守策略。
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from arcpkg.fsutil import atomic_write_text

# 旧 yaml_scalar 的白名单字符集（含空格、斜杠、点、下划线、连字符）
_PLAIN_SAFE = re.compile(r"[0-9A-Za-z_. /\-]+")
# YAML 1.1 会把裸的这些词解析成布尔/null，自由文本命中时必须加引号
_YAML_LITERAL_WORDS = {"y", "n", "yes", "no", "true", "false", "on", "off", "null", "none", "~"}
# 纯数字形字符串若不加引号会被解析成数值（如标题 "2048"）
_NUMERIC_LIKE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)")


class Q(str):
    """需要以单引号风格发射的字符串标量。"""


def _q_representer(dumper: yaml.SafeDumper, data: Q) -> yaml.nodes.ScalarNode:
    return dumper.represent_scalar("tag:yaml.org,2002:str", str(data), style="'")


yaml.SafeDumper.add_representer(Q, _q_representer)


def free_text(value: object) -> str | Q:
    """自由文本字段（title/composer/bpmText 等）：按旧规则判定是否需要保守引号。

    相比旧实现扩展了两类必须加引号的情况（均为类型混淆修复）：
    YAML 布尔/空字面词、纯数字形字符串。
    """
    s = str(value)
    if (
        s == ""
        or s != s.strip()
        or s.startswith("-")
        or not _PLAIN_SAFE.fullmatch(s)
        or s.lower() in _YAML_LITERAL_WORDS
        or _NUMERIC_LIKE.fullmatch(s)
    ):
        return Q(s)
    return s


def dump_yaml(data: object) -> str:
    """统一序列化参数：键序保持插入序、允许 Unicode、块状风格、不折行。"""
    return yaml.safe_dump(
        data,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=4096,  # 默认 80 会在空格处折行长值，ArcCreate 虽能解析但产物 diff 不稳定
    )


def write_yaml(path: Path, data: object) -> None:
    atomic_write_text(path, dump_yaml(data))
