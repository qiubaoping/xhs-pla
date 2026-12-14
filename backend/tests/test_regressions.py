"""Regression tests for bugs found during integration.

Each one encodes a failure that actually happened, so it cannot come back.
"""

from __future__ import annotations

from app.content.slots import (
    is_action_line,
    is_question_line,
    split_body_slots,
    split_question_and_action,
)
from app.content.storyboard import (
    MAX_NARRATION_SENTENCES,
    _ensure_cta,
    _slots_from_body,
    allocate_durations,
    build_storyboard,
)
from app.llm import MockLLMClient
from app.style.profiles import get_profile


def test_ensure_cta_survives_the_sentence_trim() -> None:
    """The closing call to action must not be trimmed away.

    It used to be assembled first and then trimmed to two sentences, which
    silently dropped the very line the closing shot exists for.
    """
    base = "三句话说清楚它为什么跟你有关。热度正在爬升，现在入场还有窗口期。"
    result = _ensure_cta(base, "")

    assert "收藏" in result, result
    assert result.rstrip().endswith(("？", "?")), result


def test_ensure_cta_keeps_sentence_budget() -> None:
    result = _ensure_cta("第一句。第二句。第三句。第四句。", "你用哪个？")
    assert len([s for s in result.split("。") if s.strip()]) <= MAX_NARRATION_SENTENCES + 1


def test_ensure_cta_does_not_duplicate_an_existing_cta() -> None:
    text = "先收藏起来，真要用的时候再翻出来。你现在最想拿AI替掉手头哪一步？"
    assert _ensure_cta(text, "你用哪个？") == text


def test_action_line_detection_handles_mixed_lines() -> None:
    """The bug that broke the closing shot.

    "你已经在用哪一类AI工具？评论区说说。" is a question line, so it must not be
    mistaken for the plain-statement call to action — otherwise the real action
    line gets demoted to a bullet point and the closing shot loses its ask.
    """
    assert is_action_line("你已经在用哪一类AI工具？评论区说说。") is True
    assert is_question_line("你已经在用哪一类AI工具？评论区说说。") is True
    assert is_action_line("先收藏起来，真要用的时候再翻出来。") is True
    assert is_question_line("先收藏起来，真要用的时候再翻出来。") is False
    assert is_action_line("你现在最想拿AI替掉手头哪一步？") is False


def test_slots_keep_the_real_action_and_collect_trailing_questions() -> None:
    body = (
        "\n".join(
            [
                "先说结论：值得试。",
                "为什么是现在：热度刚起来。",
                "第一，重复的那一步交给它。",
                "第二，出错要有人负责。",
                "先收藏起来，真要用的时候再翻出来。",
                "你已经在用哪一类AI工具？评论区说说。",
                "你现在最想拿AI替掉手头哪一步？",
            ]
        )
    )
    slots = _slots_from_body(body)

    assert slots["action"] == "先收藏起来，真要用的时候再翻出来。"
    assert slots["conclusion"] == "先说结论：值得试。"
    assert slots["context"] == "为什么是现在：热度刚起来。"
    assert "第二，出错要有人负责。" in slots["points"]
    assert "先收藏起来" not in slots["points"]
    # The mixed line is split: its question closes the body and its invitation
    # is folded into the action slot.
    assert slots["question"] == "你已经在用哪一类AI工具？你现在最想拿AI替掉手头哪一步？"


def test_mixed_question_line_splits_into_question_and_action() -> None:
    """A question and its invitation have to come apart.

    "你已经在用哪一类AI工具？评论区说说。" is a question plus an invitation. The
    body wants the question to close the post, so the invitation has to become
    the action line.
    """
    question, action = split_question_and_action("你已经在用哪一类AI工具？评论区说说。")
    assert question == "你已经在用哪一类AI工具？"
    assert action == "评论区说说。"

    question, action = split_question_and_action("你现在最想拿AI替掉手头哪一步？")
    assert question == "你现在最想拿AI替掉手头哪一步？"
    assert action == ""


def test_split_body_slots_separates_the_mixed_line() -> None:
    slots = split_body_slots(
        "\n".join(
            [
                "先说结论：值得试。",
                "第一，重复的那一步交给它。",
                "先收藏起来，真要用的时候再翻出来。",
                "你已经在用哪一类AI工具？评论区说说。",
            ]
        )
    )
    assert slots["action"] == "先收藏起来，真要用的时候再翻出来。"
    assert slots["question"] == "你已经在用哪一类AI工具？"


def test_allocate_durations_respects_model_bounds() -> None:
    durations = allocate_durations(5, 45)
    assert len(durations) == 5
    assert sum(durations) == 45
    assert all(4 <= d <= 15 for d in durations)


def test_allocate_durations_clamps_an_impossible_target() -> None:
    """Two shots cannot cover 45 seconds without breaking the 15s limit."""
    durations = allocate_durations(2, 45)
    assert all(4 <= d <= 15 for d in durations)
    assert sum(durations) == 30


def test_storyboard_closing_shot_carries_a_call_to_action() -> None:
    profile = get_profile("xhs_ai_tech")
    draft = build_storyboard(
        {
            "title": "国产大模型开源，推理成本降到三分之一",
            "body": (
                "先说结论：值得试。\n\n"
                "为什么是现在：热度刚起来。\n\n"
                "第一，它真的更便宜。\n\n"
                "第二，出错要有人负责。\n\n"
                "先收藏起来，真要用的时候再翻出来。\n\n"
                "你已经在用哪一类AI工具？评论区说说。"
            ),
            "style_profile_id": "xhs_ai_tech",
        },
        profile,
        scene_count=5,
        target_duration=45,
        llm=MockLLMClient(),
    )
    closing = draft.scenes[-1].narration
    assert any(word in closing for word in ("收藏", "评论", "留言")), closing
    assert closing.rstrip().endswith(("？", "?")), closing
    assert not draft.issues, draft.issues
