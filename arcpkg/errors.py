"""错误体系：可预期错误统一由 cli 捕获，打印并返回退出码 1。"""

from __future__ import annotations


class ArcpkgError(Exception):
    """流水线中可预期的失败（输入缺失、数据损坏、产物校验不过等）。"""


class MissingInput(ArcpkgError):
    """必需的输入文件/目录缺失。"""


class BadJson(ArcpkgError):
    """JSON 文件缺失或无法解析（不再静默吞成空表）。"""
