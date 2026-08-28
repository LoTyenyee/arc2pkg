"""yamlio 单测：引号策略与数值发射的字节级行为。"""

from __future__ import annotations

import yaml

from arcpkg.yamlio import Q, dump_yaml, free_text


def test_free_text_policy():
    # 需要保守引号的情形
    assert isinstance(free_text(""), Q)
    assert isinstance(free_text(" padded "), Q)
    assert isinstance(free_text("-leading"), Q)
    assert isinstance(free_text("Gimme×Daikirai"), Q)  # 非 ASCII
    assert isinstance(free_text("a: b"), Q)
    assert isinstance(free_text("#tag"), Q)
    assert isinstance(free_text("2048"), Q)  # 数字形字符串（防类型混淆）
    assert isinstance(free_text("Yes"), Q)  # YAML 布尔词（防类型混淆）
    assert isinstance(free_text("null"), Q)
    assert isinstance(free_text("don't"), Q)  # 含撇号不在白名单字符集
    # 保持裸标量的情形（与旧实现一致）
    assert free_text("75 - 210") == "75 - 210"
    assert free_text("Future 9.6") == "Future 9.6"
    assert free_text("N/A") == "N/A"


def test_dump_yaml_quotes_and_numbers_bytes():
    text = dump_yaml(
        {
            "title": free_text("2048"),
            "composer": free_text("Someone's 'X'"),
            "baseBpm": 160,
            "bpmText": "75 - 210",
            "difficultyColor": Q("#3A6B78FF"),
            "chartConstant": 11.4,
            "skin": {"side": "conflict"},
        }
    )
    lines = text.splitlines()
    assert "title: '2048'" in lines
    assert "composer: 'Someone''s ''X'''" in lines
    assert "baseBpm: 160" in lines
    assert "bpmText: 75 - 210" in lines
    assert "difficultyColor: '#3A6B78FF'" in lines
    assert "chartConstant: 11.4" in lines
    assert "  side: conflict" in lines  # 嵌套缩进 4，对齐旧手写格式


def test_dump_yaml_roundtrip_types():
    data = {"title": free_text("2048"), "n": 10, "f": 9.6, "q": Q("?")}
    back = yaml.safe_load(dump_yaml(data))
    assert back["title"] == "2048" and isinstance(back["title"], str)
    assert back["n"] == 10 and isinstance(back["n"], int)
    assert back["f"] == 9.6
    assert back["q"] == "?"


def test_dump_yaml_does_not_fold_long_values():
    # 纯 ASCII 长标题属白名单字符集 -> 裸标量；width=4096 保证不在空格处折行
    long_title = "A" * 50 + " " + "B" * 50
    text = dump_yaml({"title": free_text(long_title)})
    assert text == f"title: {long_title}\n"
    # 含非 ASCII 的长标题走 Q 引号，同样不折行
    long_unicode = "曲" * 101
    text = dump_yaml({"composer": free_text(long_unicode)})
    assert f"'{long_unicode}'" in text and len(text.splitlines()) == 1


def test_integral_float_stays_int_when_coerced_by_caller():
    # dumper 自身会写 10.0；整数化是调用方（models.coerce_number）的职责
    assert dump_yaml({"v": 10.0}) == "v: 10.0\n"
