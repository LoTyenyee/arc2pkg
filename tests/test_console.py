"""console 模块单测：select 交互菜单。"""

from __future__ import annotations

from unittest.mock import patch

from arcpkg.console import select


def test_select_interactive_choose_first():
    with (
        patch("arcpkg.console.sys.stdin.isatty", return_value=True),
        patch("arcpkg.console.input", return_value="1"),
    ):
        assert select("测试？", ["A", "B"], default=0) == 0


def test_select_interactive_choose_second():
    with (
        patch("arcpkg.console.sys.stdin.isatty", return_value=True),
        patch("arcpkg.console.input", return_value="2"),
    ):
        assert select("测试？", ["A", "B"], default=0) == 1


def test_select_interactive_default_on_empty():
    """回车选默认。"""
    with (
        patch("arcpkg.console.sys.stdin.isatty", return_value=True),
        patch("arcpkg.console.input", return_value=""),
    ):
        assert select("测试？", ["A", "B"], default=1) == 1


def test_select_interactive_cancel():
    with (
        patch("arcpkg.console.sys.stdin.isatty", return_value=True),
        patch("arcpkg.console.input", return_value="-1"),
    ):
        assert select("测试？", ["A", "B"], default=0) == -1


def test_select_interactive_invalid_then_valid():
    """非法输入后重新提示。"""
    with (
        patch("arcpkg.console.sys.stdin.isatty", return_value=True),
        patch("arcpkg.console.input", side_effect=["abc", "2"]),
    ):
        assert select("测试？", ["A", "B"], default=0) == 1


def test_select_non_interactive_returns_default():
    """非交互终端返回默认值。"""
    with patch("arcpkg.console.sys.stdin.isatty", return_value=False):
        assert select("测试？", ["A", "B"], default=1) == 1


def test_select_non_interactive_default_zero_when_none():
    """非交互且未指定默认值时返回 0。"""
    with patch("arcpkg.console.sys.stdin.isatty", return_value=False):
        assert select("测试？", ["A", "B"]) == 0


def test_select_out_of_range_then_valid():
    """超出范围的输入被拒绝。"""
    with (
        patch("arcpkg.console.sys.stdin.isatty", return_value=True),
        patch("arcpkg.console.input", side_effect=["99", "1"]),
    ):
        assert select("测试？", ["A", "B"], default=0) == 0
