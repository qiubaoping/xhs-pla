"""Shared rules for reading a Xiaohongshu caption back into its slots.

The script writer and the storyboard both need to pull the closing question and
the closing call to action out of a body. Keeping the rules in one place stops
the two implementations from drifting apart, which is exactly how the closing
shot ended up without a call to action.
"""

from __future__ import annotations

import re

# Words that ask the reader to do something.
ACTION_WORDS = ("收藏", "试试", "评论", "留言", "保存", "转发")


def is_question_line(line: str) -> bool:
    """Whether a line carries a question.

    A line can mix both: "你已经在用哪一类AI工具？评论区说说。" asks a question
    and invites a comment in the same breath.
    """
    text = line or ""
    return "？" in text or "?" in text


def is_action_line(line: str) -> bool:
    """Whether a line asks the reader to do something.

    The part after the last question mark carries the ask, which is why
    "你已经在用哪一类AI工具？评论区说说。" counts: its tail is the invitation.
    """
    text = (line or "").strip()
    if not text:
        return False
    tail = re.split(r"[？?]", text)[-1].strip()
    if not tail:
        return False
    return any(word in tail for word in ACTION_WORDS)


def split_question_and_action(line: str) -> tuple[str, str]:
    """Split a line that mixes a question with an invitation.

    "你已经在用哪一类AI工具？评论区说说。" asks a question and then invites a
    comment. The body wants the question on its own closing line, so the two
    halves have to come apart.
    """
    text = (line or "").strip()
    if not text:
        return "", ""
    match = re.match(r"^(.*[？?])(.*)$", text, re.DOTALL)
    if not match:
        return "", text
    return match.group(1).strip(), match.group(2).strip()


def has_action(text: str) -> bool:
    """Whether a piece of text already carries a call to action.

    Any action word counts here: "评论区说说" is an invitation whether it sits in
    its own sentence or after a question mark.
    """
    text = (text or "").strip()
    if not text:
        return False
    return any(word in text for word in ACTION_WORDS)


def split_body_slots(body: str) -> dict[str, object]:
    """Read a caption back into conclusion / context / points / action / question.

    Trailing question lines form the closing question, and the action is a plain
    statement asking the reader to do something. A mixed line like
    "你已经在用哪一类AI工具？评论区说说。" is treated as a question, because
    treating it as the action demoted the real action line to a bullet point.
    """
    lines = [line.strip() for line in (body or "").splitlines() if line.strip()]
    if not lines:
        return {"conclusion": "", "context": "", "points": [], "action": "", "question": ""}

    question_lines: list[str] = []
    action = ""
    while lines and is_question_line(lines[-1]):
        line = lines.pop()
        question_part, action_part = split_question_and_action(line)
        if action_part and is_action_line(action_part):
            action = action_part
        question_lines.insert(0, question_part or line)
    question = "".join(question_lines)

    # A plain statement asking the reader to do something beats the invitation
    # fragment pulled out of a mixed question line.
    for position in range(len(lines) - 1, -1, -1):
        if is_action_line(lines[position]) and not is_question_line(lines[position]):
            action = lines.pop(position)
            break
    if not action:
        for position in range(len(lines) - 1, -1, -1):
            if is_action_line(lines[position]):
                action = lines.pop(position)
                break

    return {
        "conclusion": lines[0] if lines else "",
        "context": lines[1] if len(lines) > 1 else "",
        "points": lines[2:],
        "action": action,
        "question": question,
    }
