"""naming 模块单测：重点锁定 sanitize 反斜杠修复与本地化取名优先级。"""

from __future__ import annotations

from arcpkg.naming import (
    canonical_set,
    level_identifier,
    localized_name,
    resolve_title,
    safe_filename,
    sanitize,
)


def test_sanitize_strips_backslash():
    # 旧实现的字符类误写导致反斜杠被保留，此处锁定修复
    assert "\\" not in sanitize("back\\slash name")
    assert sanitize("back\\slash name") == "backslash_name"


def test_sanitize_keeps_safe_ascii_and_unicode_fallback():
    assert sanitize("Eternal Core") == "Eternal_Core"
    assert sanitize("  spaced  ") == "spaced"
    assert sanitize("a.b-c_d") == "a.b-c_d"
    assert sanitize("中文包名") == "unknown"  # 非 ASCII 全部剔除后回退 unknown
    assert sanitize("") == "unknown"


def test_safe_filename_keeps_unicode_strips_illegal():
    assert safe_filename("永動機 High Power") == "永動機_High_Power"
    assert safe_filename('bad:*/?"<>|name') == "badname"
    assert safe_filename(".dot.") == "dot"


def test_canonical_set_merges_append():
    assert canonical_set("alice_append_1") == "alice"
    assert canonical_set("alice_append_12") == "alice"
    assert canonical_set("alice") == "alice"
    # 仅末尾的 _append_N 生效
    assert canonical_set("append_1_x") == "append_1_x"


def test_localized_name_prefers_en_then_first():
    assert localized_name({"en": "Core", "ja": "コア"}) == "Core"
    assert localized_name({"ja": "コア"}) == "コア"
    assert localized_name({"en": "", "ja": "コア"}) == "コア"
    assert localized_name({}) is None
    assert localized_name(None) is None


def test_resolve_title_priority():
    assert resolve_title({"en": "T"}, None, "folder") == "T"
    assert resolve_title(None, {"ja": ["日本語"], "ko": ["한국어"]}, "folder") == "日本語"
    assert resolve_title(None, {"ko": ["한국어"]}, "folder") == "한국어"
    assert resolve_title({}, {}, "folder") == "folder"


def test_level_identifier_mangles_name():
    assert level_identifier("qings", "my_song") == "qings.mysong"
    assert level_identifier("pub", "My Song") == "pub.MySong"
