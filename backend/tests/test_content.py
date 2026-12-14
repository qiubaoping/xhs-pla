"""内容层测试：选题 → 脚本 → 分镜 → MiniMax-H3 prompt → API。

硬性要求：不联网、不消耗真实 LLM，所以全部用 mock 后端和注入的假 LLM。
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import llm_client
from app.content.caption import (
    classify_tags,
    fix_title,
    validate_body,
    validate_title,
)
from app.content.prompt_builder import (
    I2VA_ALIGNMENT_LINE,
    build_h3_prompt,
    build_segment_prompt,
    max_prompt_chars,
    validate_prompt,
)
from app.content.scriptwriter import write_script
from app.content.selector import score_hotspots, select_topics
from app.content.storyboard import allocate_durations, build_storyboard
from app.llm import MockLLMClient
from app.models import Hotspot, Script, Topic
from app.schemas import Scene
from app.style.profiles import get_profile

PROFILE_ID = "xhs_ai_tech"


class FakeHotspot:
    """不落库的热点替身，只带 selector 用得到的字段。"""

    def __init__(
        self,
        id: int,
        title: str,
        heat: float = 80.0,
        keywords: tuple[str, ...] = ("AI",),
        tags: tuple[str, ...] = ("AI",),
        summary: str = "",
        published_at: Any = None,
    ) -> None:
        self.id = id
        self.title = title
        self.heat_score = heat
        self.trend_score = heat
        self.keywords = list(keywords)
        self.tags = list(tags)
        self.summary = summary
        self.published_at = published_at


class FakeTopic:
    """不落库的选题替身。"""

    def __init__(self, **kwargs: Any) -> None:
        self.title = kwargs.get("title", "Claude 4.5 发布，编程助手实测省了一半时间")
        self.hook = kwargs.get("hook", "先别划走，这条和你手头的事直接相关。")
        self.angle = kwargs.get("angle", "不讲参数，讲它把哪一步省掉了。")
        self.why_now = kwargs.get("why_now", "这周刚开源，现在上手的人不多。")
        self.audience = kwargs.get("audience", "想用 AI 提效的职场人")
        self.keywords = kwargs.get("keywords", ["Claude", "编程助手"])
        self.style_profile_id = kwargs.get("style_profile_id", PROFILE_ID)


class RecordingLLM:
    """记录 system/user prompt 的假 LLM，用来断言风格库真的进了 prompt。"""

    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.system = ""
        self.user = ""

    def chat(self, system: str, user: str, **_: Any) -> str:
        self.system = system
        self.user = user
        return json.dumps(self.payload, ensure_ascii=False)

    def chat_json(self, system: str, user: str, **_: Any) -> dict[str, Any]:
        self.system = system
        self.user = user
        return dict(self.payload)


@pytest.fixture()
def llm() -> MockLLMClient:
    """离线 mock 后端：测试永远不联网、不消耗额度。"""
    return MockLLMClient()


@pytest.fixture()
def api_client(client: TestClient) -> TestClient:
    """把 LLM 依赖覆盖成 mock，确保 API 测试也不会打真实模型。"""
    client.app.dependency_overrides[llm_client] = lambda: MockLLMClient()
    yield client
    client.app.dependency_overrides.pop(llm_client, None)


@pytest.fixture()
def hotspot(db) -> Hotspot:
    row = Hotspot(
        external_id="test-hot-1",
        title="Claude 4.5 发布，编程助手实测省了一半时间",
        source="test",
        source_name="测试源",
        lang="zh",
        summary="新版本在代码审查环节表现更好",
        heat_score=91.0,
        trend_score=88.0,
        keywords=["Claude", "编程助手"],
        tags=["AI", "大模型"],
        status="new",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _script_and_board(llm: MockLLMClient, scene_count: int = 5, target_duration: int = 45):
    profile = get_profile(PROFILE_ID)
    draft = write_script(
        FakeTopic(),
        profile,
        scene_count=scene_count,
        target_duration=target_duration,
        llm=llm,
    )
    board = build_storyboard(
        draft,
        profile,
        scene_count=scene_count,
        target_duration=target_duration,
        llm=llm,
        raw_scenes=draft.raw_scenes,
        slots=draft.slots,
    )
    return draft, board


# --- 选题 ---------------------------------------------------------------------


def test_select_topics_returns_drafts_sorted_by_score() -> None:
    hotspots = [
        FakeHotspot(1, "Claude 4.5 发布，编程助手实测省了一半时间", heat=91.0),
        FakeHotspot(2, "旧闻：某公司换了 logo", heat=30.0),
    ]
    drafts = select_topics(hotspots, get_profile(PROFILE_ID), 2, llm=MockLLMClient())
    assert len(drafts) == 2
    assert drafts[0].hotspot_id == 1
    assert drafts[0].score >= drafts[1].score
    for draft in drafts:
        assert draft.title
        assert draft.angle
        assert draft.hook
        assert draft.why_now
        assert draft.audience
        assert "热度" in draft.reason


def test_score_penalises_hotspots_that_already_have_scripts() -> None:
    hotspot = FakeHotspot(7, "Claude 4.5 发布，编程助手实测省了一半时间", heat=90.0)
    profile = get_profile(PROFILE_ID)
    plain = score_hotspots([hotspot], profile)[0]
    penalised = score_hotspots([hotspot], profile, scripted_hotspot_ids=[7])[0]
    assert penalised.score < plain.score
    assert "已有脚本" in penalised.reason


def test_topic_selection_prompt_carries_style_profile() -> None:
    """钩子模板、标题公式、禁用清单必须进 prompt，选题才真的按风格走。"""
    profile = get_profile(PROFILE_ID)
    recorder = RecordingLLM(
        {
            "title": "Claude 4.5，跟你有什么关系？",
            "angle": "角度",
            "hook": "钩子",
            "why_now": "时机",
            "audience": "人群",
            "keywords": ["Claude"],
            "heat_score": 80.0,
        }
    )
    select_topics([FakeHotspot(1, "Claude 4.5 发布")], profile, 1, llm=recorder)
    assert profile.hook_templates[0] in recorder.system
    assert profile.title_formulas[0] in recorder.system
    assert "绝绝子" in recorder.system
    assert "mock_kind=topic" in recorder.user


# --- 标题与正文 --------------------------------------------------------------


def test_title_requires_keyword_in_first_ten_chars() -> None:
    profile = get_profile(PROFILE_ID)
    bad = "这条消息跟你有什么关系？Claude 能省多少时间"
    issues = validate_title(bad, ["Claude"], profile)
    assert any("前 10 字" in issue for issue in issues)

    fixed = fix_title(bad, ["Claude"], profile)
    assert validate_title(fixed, ["Claude"], profile) == []
    assert "Claude" in fixed[:10]


def test_title_uses_profile_formula() -> None:
    profile = get_profile(PROFILE_ID)
    from app.content.caption import build_title

    title = build_title(profile, "Claude 4.5 发布", ["Claude"], index=0)
    assert title
    assert len(title) <= 20
    assert "Claude" in title[:10]
    assert validate_title(title, ["Claude"], profile) == []


def test_body_follows_structure_and_avoids_taboo() -> None:
    draft, _ = _script_and_board(MockLLMClient())
    lines = [line for line in draft.body.splitlines() if line.strip()]
    assert len(lines) >= 5
    assert len(lines[0]) <= 25
    assert lines[-1].endswith(("？", "?"))
    assert any(word in draft.body for word in ("收藏", "试试", "评论"))
    for taboo in ("绝绝子", "yyds", "宝子们"):
        assert taboo not in draft.body
    assert validate_body(draft.body, get_profile(PROFILE_ID)) == []


def test_tags_follow_3_5_2_and_core_contains_tool() -> None:
    draft, _ = _script_and_board(MockLLMClient())
    tags = draft.tags.tags
    assert len(tags) == 10
    buckets = classify_tags(tags)
    assert len(buckets["core"]) == 3
    assert len(buckets["longtail"]) == 5
    assert len(buckets["trending"]) == 2
    assert len(set(tags)) == 10
    # 核心标签必须含模型/工具名
    assert any("Claude" in tag for tag in buckets["core"])


def test_cover_fields_follow_spec() -> None:
    draft, _ = _script_and_board(MockLLMClient())
    assert 3 <= len(draft.cover_title) <= 7
    assert draft.cover_subtitle
    assert "3:4" in draft.cover_prompt
    assert "竖版" in draft.cover_prompt


# --- 分镜 ---------------------------------------------------------------------


def test_allocate_durations_respects_model_bounds() -> None:
    durations = allocate_durations(5, 45)
    assert len(durations) == 5
    assert sum(durations) == 45
    for value in durations:
        assert 4 <= value <= 15


def test_storyboard_timing_and_scene_shape() -> None:
    _, board = _script_and_board(MockLLMClient(), scene_count=5, target_duration=45)
    scenes = board.scenes
    assert len(scenes) == 5
    assert [scene.index for scene in scenes] == [1, 2, 3, 4, 5]
    total = sum(scene.duration for scene in scenes)
    assert abs(total - 45) <= 45 * 0.1
    for scene in scenes:
        assert 4 <= scene.duration <= 15
        assert scene.narration
        assert len(scene.on_screen_text) <= 12
        assert scene.visual_prompt
        assert scene.ambience


def test_storyboard_narration_is_at_most_two_sentences() -> None:
    _, board = _script_and_board(MockLLMClient())
    for scene in board.scenes:
        sentences = [
            part
            for part in re.split(r"(?<=[。！？!?])", scene.narration)
            if part.strip()
        ]
        assert len(sentences) <= 2, scene.narration


def test_storyboard_continuity_anchors_the_protagonist() -> None:
    _, board = _script_and_board(MockLLMClient())
    first = board.scenes[0]
    assert first.continuity.startswith("固定主角")
    for keyword in ("外形", "服装", "道具", "环境"):
        assert keyword in first.continuity
    for scene in board.scenes[1:]:
        assert f"延续第 {scene.index - 1} 镜的" in scene.continuity


def test_storyboard_last_shot_is_an_action_shot() -> None:
    _, board = _script_and_board(MockLLMClient())
    last = board.scenes[-1]
    assert any(word in last.narration for word in ("收藏", "评论", "留言"))
    assert last.on_screen_text
    assert "结尾" in last.b_roll_note


def test_storyboard_visual_prompt_uses_minimax_camera_vocabulary() -> None:
    _, board = _script_and_board(MockLLMClient())
    vocabulary = (
        "Zoom In",
        "Zoom Out",
        "Push In",
        "Pull Out",
        "Pan Left",
        "Pan Right",
        "Tracking Shot",
        "Static Shot",
        "Arc Shot",
        "Tilt Up",
        "Tilt Down",
        "Pedestal Up",
        "Pedestal Down",
        "POV",
        "Roll Clockwise",
    )
    for scene in board.scenes:
        assert any(token in scene.visual_prompt for token in vocabulary), scene.visual_prompt


# --- H3 prompt ----------------------------------------------------------------


def test_h3_prompt_has_exactly_three_fields() -> None:
    _, board = _script_and_board(MockLLMClient())
    prompt = build_h3_prompt(board.scenes[0], board.scenes)
    for field in (
        "integrated_multimodal_description:",
        "overall_soundscape:",
        "non_diegetic_music:",
    ):
        assert field in prompt
    assert validate_prompt(prompt) == []


def test_h3_prompt_starts_with_shot_1_token() -> None:
    _, board = _script_and_board(MockLLMClient())
    prompt = build_h3_prompt(board.scenes[0], board.scenes)
    head = prompt.split("integrated_multimodal_description:", 1)[1].strip()
    assert head.startswith("[Shot 1] ")


def test_h3_prompt_cut_timestamps_increase() -> None:
    _, board = _script_and_board(MockLLMClient())
    prompt = build_segment_prompt(board.scenes)
    cuts = re.findall(r"\[Shot (\d+)\] At (\d{2}):(\d{2})\.(\d{3}),", prompt)
    assert len(cuts) == len(board.scenes) - 1
    previous = -1.0
    for _, minutes, seconds, millis in cuts:
        stamp = int(minutes) * 60 + int(seconds) + int(millis) / 1000
        assert stamp > previous
        previous = stamp
    assert validate_prompt(prompt) == []


def test_h3_prompt_keeps_chinese_dialogue_verbatim() -> None:
    _, board = _script_and_board(MockLLMClient())
    prompt = build_segment_prompt(board.scenes)
    blocks = re.findall(r"<d>\[Chinese\] (.*?)</d>", prompt, flags=re.DOTALL)
    assert blocks
    narrations = {scene.narration for scene in board.scenes}
    for block in blocks:
        assert block in narrations
        assert re.search(r"[\u4e00-\u9fff]", block)


def test_h3_prompt_voiceover_keeps_lips_closed() -> None:
    _, board = _script_and_board(MockLLMClient())
    prompt = build_segment_prompt(board.scenes)
    if "off-screen voiceover" in prompt:
        assert "lips remain closed" in prompt
        assert re.search(
            r"says in an off-screen voiceover: <d>\[Chinese\].*?</d> "
            r"The speaker's lips remain closed",
            prompt,
            flags=re.DOTALL,
        )
    assert validate_prompt(prompt) == []


def test_h3_prompt_quotes_on_screen_text() -> None:
    _, board = _script_and_board(MockLLMClient())
    prompt = build_h3_prompt(board.scenes[0], board.scenes)
    assert f'On-screen text "{board.scenes[0].on_screen_text}"' in prompt


def test_h3_prompt_soundscape_and_music_are_english() -> None:
    _, board = _script_and_board(MockLLMClient())
    prompt = build_h3_prompt(board.scenes[0], board.scenes)
    soundscape = prompt.split("overall_soundscape:", 1)[1].splitlines()[0]
    music = prompt.split("non_diegetic_music:", 1)[1].splitlines()[0]
    assert not re.search(r"[\u4e00-\u9fff]", soundscape)
    assert not re.search(r"[\u4e00-\u9fff]", music)
    assert soundscape.endswith(".")
    assert music.endswith(".")


def test_h3_prompt_i2va_prefix() -> None:
    _, board = _script_and_board(MockLLMClient())
    prompt = build_h3_prompt(board.scenes[0], board.scenes, image_reference=True)
    lines = prompt.splitlines()
    assert lines[0] == "I2VA:"
    assert lines[1] == I2VA_ALIGNMENT_LINE
    assert lines[2] == ""
    assert lines[3].startswith("integrated_multimodal_description:")
    assert validate_prompt(prompt) == []


def test_h3_prompt_has_no_prose_duration_or_ratio() -> None:
    _, board = _script_and_board(MockLLMClient())
    prompt = build_segment_prompt(board.scenes)
    assert not re.search(r"\b\d+\s*[- ]?seconds?\b", prompt, re.IGNORECASE)
    assert not re.search(r"(?<![\d.])(?:9:16|16:9|4:3|3:4|1:1|21:9)(?![\d.])", prompt)


def _long_scene(index: int) -> Scene:
    narration = "这是一句很长的中文口播稿，需要压缩但不能被截断。" * 3
    visual = (
        "Clean tech aesthetic. "
        "A long descriptive clause about the subject, the setting and the light. " * 10
    )
    return Scene(
        index=index,
        duration=6,
        narration=narration,
        on_screen_text="要点",
        visual_prompt=visual,
        ambience="安静的室内环境音，远处轻微键盘敲击声",
        sfx="一声轻提示音",
        continuity="延续第 1 镜的主角外貌、服装、道具与环境",
        b_roll_note="信息密度段，一镜只讲一个点",
    )


def test_h3_prompt_compresses_over_the_model_limit() -> None:
    scenes = [_long_scene(index) for index in range(1, 11)]
    for model, limit in (("MiniMax-H3", 7000), ("MiniMax-Hailuo-2.3", 3000)):
        assert max_prompt_chars(model) == limit
        prompt = build_segment_prompt(scenes, model=model)
        assert len(prompt) <= limit, (model, len(prompt))
        # 压缩不能截断台词：每句台词都还是完整的一句
        for block in re.findall(r"<d>\[Chinese\] (.*?)</d>", prompt, flags=re.DOTALL):
            assert block == scenes[0].narration
            assert block.endswith("。")


def test_validate_prompt_reports_violations() -> None:
    broken = (
        "integrated_multimodal_description: A man walks into the room. "
        "At 00:03.000, the camera cuts to a desk.\n"
        "overall_soundscape: quiet room tone\n"
        "non_diegetic_music: N/A"
    )
    issues = validate_prompt(broken)
    assert issues
    assert any("Shot 1" in issue for issue in issues)


# --- API ----------------------------------------------------------------------


def test_topics_list_and_generate(api_client: TestClient, hotspot: Hotspot) -> None:
    response = api_client.get("/api/topics")
    assert response.status_code == 200
    assert response.json()["total"] == 0

    response = api_client.post(
        "/api/topics/generate",
        json={
            "hotspot_ids": [hotspot.id],
            "style_profile_id": PROFILE_ID,
            "count": 1,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == 1
    topic = payload["items"][0]
    assert topic["hotspot_id"] == hotspot.id
    assert topic["style_profile_id"] == PROFILE_ID
    assert topic["status"] == "draft"
    assert topic["angle"] and topic["hook"] and topic["why_now"]

    response = api_client.get("/api/topics", params={"status": "draft"})
    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_topic_patch(api_client: TestClient, hotspot: Hotspot) -> None:
    created = api_client.post(
        "/api/topics/generate",
        json={"hotspot_ids": [hotspot.id], "style_profile_id": PROFILE_ID, "count": 1},
    ).json()
    topic_id = created["items"][0]["id"]

    response = api_client.patch(
        f"/api/topics/{topic_id}",
        json={"title": "手改过的标题", "status": "approved"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "手改过的标题"
    assert response.json()["status"] == "approved"

    assert api_client.patch("/api/topics/9999", json={"title": "x"}).status_code == 404


def test_scripts_generate_list_get_and_patch(api_client: TestClient, hotspot: Hotspot) -> None:
    created = api_client.post(
        "/api/topics/generate",
        json={"hotspot_ids": [hotspot.id], "style_profile_id": PROFILE_ID, "count": 1},
    ).json()
    topic_id = created["items"][0]["id"]

    response = api_client.post(
        "/api/scripts/generate",
        json={
            "topic_id": topic_id,
            "style_profile_id": PROFILE_ID,
            "scene_count": 5,
            "target_duration": 45,
        },
    )
    assert response.status_code == 200, response.text
    script = response.json()
    assert script["topic_id"] == topic_id
    assert len(script["scenes"]) == 5
    assert sum(scene["duration"] for scene in script["scenes"]) == 45
    assert len(script["tags"]) == 10
    assert script["cover_title"]

    # 选题状态推进到 scripted
    topic = api_client.get("/api/topics", params={"status": "scripted"}).json()
    assert topic["total"] == 1

    response = api_client.get("/api/scripts", params={"topic_id": topic_id})
    assert response.status_code == 200
    assert response.json()["total"] == 1

    response = api_client.get(f"/api/scripts/{script['id']}")
    assert response.status_code == 200
    detail = response.json()
    assert detail["topic"]["id"] == topic_id

    scenes = detail["scenes"]
    scenes[0]["on_screen_text"] = "手改的大字"
    response = api_client.patch(
        f"/api/scripts/{script['id']}",
        json={
            "title": "手改的标题",
            "body": "第一行结论\n第二行要点\n最后一行问题？",
            "tags": ["AI", "Claude"],
            "scenes": scenes,
        },
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["title"] == "手改的标题"
    assert updated["tags"] == ["AI", "Claude"]
    assert updated["scenes"][0]["on_screen_text"] == "手改的大字"

    assert api_client.get("/api/scripts/9999").status_code == 404
    assert (
        api_client.post(
            "/api/scripts/generate", json={"topic_id": 9999, "style_profile_id": PROFILE_ID}
        ).status_code
        == 404
    )


def test_script_scenes_satisfy_scene_contract(api_client: TestClient, hotspot: Hotspot) -> None:
    created = api_client.post(
        "/api/topics/generate",
        json={"hotspot_ids": [hotspot.id], "style_profile_id": PROFILE_ID, "count": 1},
    ).json()
    topic_id = created["items"][0]["id"]
    script = api_client.post(
        "/api/scripts/generate",
        json={
            "topic_id": topic_id,
            "style_profile_id": PROFILE_ID,
            "scene_count": 4,
            "target_duration": 40,
        },
    ).json()

    scenes = [Scene(**scene) for scene in script["scenes"]]
    assert len(scenes) == 4
    for scene in scenes:
        assert 4 <= scene.duration <= 15
        assert scene.index >= 1
    assert abs(sum(scene.duration for scene in scenes) - 40) <= 4

    prompt = build_h3_prompt(scenes[0], scenes)
    assert validate_prompt(prompt) == []
