"""带颜色与 emoji 前缀的终端输出（延续原 run.sh 的风格）。"""

from __future__ import annotations

import os
import sys

_GREEN = "\033[0;32m"
_RED = "\033[0;31m"
_YELLOW = "\033[1;33m"
_RESET = "\033[0m"


def _color(code: str) -> str:
    if sys.stdout.isatty() and os.environ.get("NO_COLOR") is None:
        return code
    return ""


def info(message: str) -> None:
    print(message)


def ok(message: str) -> None:
    print(f"{_color(_GREEN)}✅ {message}{_color(_RESET)}")


def warn(message: str) -> None:
    print(f"{_color(_YELLOW)}⚠️  {message}{_color(_RESET)}")


def err(message: str) -> None:
    print(f"{_color(_RED)}❌ {message}{_color(_RESET)}", file=sys.stderr)


def confirm(prompt: str, assume_yes: bool = False) -> bool:
    """y/N 询问，默认否。

    ``assume_yes`` 时直接放行；非交互终端（脚本/CI）等价于旧的「读到空回答」
    即默认否，需要强制时应传 ``--force``/``-y``。
    """
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        return False
    answer = input(f"{prompt} [y/N] ").strip().lower()
    return answer in {"y", "yes"}


def select(prompt: str, options: list[str], *, default: int | None = None) -> int:
    """显示编号菜单并返回选中下标（0-indexed）。

    每个选项显示为 `` 1) option  `` 形式；默认选项（若有）标记 ``*``。
    用户输入选项编号后 ``select`` 返回对应的 0-based 下标；
    输入 ``-1`` 或 ``取消`` 返回 ``-1``；直接回车则选默认。
    非法输入或非数字时重新提示。非交互终端（脚本/CI）直接返回 ``default``
    （未给出时返回 ``0``）。
    """
    if not sys.stdin.isatty():
        return default if default is not None else 0
    while True:
        lines = [f"{prompt}"]
        for i, opt in enumerate(options):
            marker = " *" if i == default else ""
            lines.append(f"  {i + 1}) {opt}{marker}")
        lines.append("  -1) 取消")
        line = input("\n".join(lines) + "\n> ").strip()
        if line == "":
            if default is not None:
                return default
            continue
        try:
            n = int(line)
        except ValueError:
            warn(f"无效输入「{line}」，请重新选择")
            continue
        if n == -1:
            return -1
        if 1 <= n <= len(options):
            return n - 1
        warn(f"请输入 1..{len(options)} 或 -1（取消）")
