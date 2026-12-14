"""Seed demo content so the workbench has something to show on first run.

Imported by the ``/api/demo/seed`` endpoint and by ``scripts/seed_demo.py``.

The point is to exercise every stage of the pipeline with realistic shapes:
hotspots in both languages, topics with angles, and a script whose scenes respect the
4-15 second per-shot constraint that MiniMax-H3 imposes.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session  # noqa: E402

from app.db import get_db, init_db  # noqa: E402
from app.models import Hotspot, Script, Topic  # noqa: E402
from app.style.profiles import get_profile  # noqa: E402


def _ago(hours: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=hours)


HOTSPOTS = [
    {
        "external_id": "demo-zh-001",
        "title": "国产大模型开源新一期权重，推理成本降到原来的三分之一",
        "url": "https://example.com/zh/model-release",
        "source": "demo_zh",
        "source_name": "演示源·中文AI媒体",
        "lang": "zh",
        "summary": "新一期权重开放，主流任务推理成本显著下降，中小团队本地部署门槛降低。",
        "content": "发布方称新版本在相同硬件上把单次推理成本压到原来的三分之一。",
        "author": "演示编辑部",
        "published_at": _ago(3),
        "heat_score": 91.0,
        "trend_score": 88.0,
        "keywords": ["开源", "大模型", "推理成本", "本地部署"],
        "tags": ["AI", "大模型", "开源"],
    },
    {
        "external_id": "demo-zh-002",
        "title": "多家办公软件上线AI会议纪要，识别准确率成争议焦点",
        "url": "https://example.com/zh/meeting-notes",
        "source": "demo_zh",
        "source_name": "演示源·中文AI媒体",
        "lang": "zh",
        "summary": "功能上线即被大量使用，但中文语速下的断句错误率被用户集中吐槽。",
        "content": "多位用户反馈在语速较快时断句错误，导致会议结论被记错。",
        "author": "演示编辑部",
        "published_at": _ago(9),
        "heat_score": 84.0,
        "trend_score": 79.0,
        "keywords": ["会议纪要", "语音识别", "办公软件"],
        "tags": ["AI工具", "效率"],
    },
    {
        "external_id": "demo-zh-003",
        "title": "AI编程助手进入企业采购清单，但落地阻力卡在代码审查环节",
        "url": "https://example.com/zh/code-review",
        "source": "demo_zh",
        "source_name": "演示源·中文行业观察",
        "lang": "zh",
        "summary": "采购意愿明确，真正卡住进度的是审查流程与责任归属。",
        "content": "受访团队表示生成速度不是问题，审查与追责机制才是。",
        "author": "演示编辑部",
        "published_at": _ago(20),
        "heat_score": 72.0,
        "trend_score": 65.0,
        "keywords": ["AI编程", "代码审查", "企业落地"],
        "tags": ["AI编程", "职场"],
    },
    {
        "external_id": "demo-en-001",
        "title": "New open-weight model release drops long-context inference cost sharply",
        "url": "https://example.com/en/model-release",
        "source": "demo_en",
        "source_name": "Demo English AI Feed",
        "lang": "en",
        "summary": "The release targets long-context workloads and cheaper self-hosting.",
        "content": "Benchmarks show a substantial drop in cost per million tokens.",
        "author": "Demo Desk",
        "published_at": _ago(5),
        "heat_score": 88.0,
        "trend_score": 85.0,
        "keywords": ["open-weight", "long context", "inference cost"],
        "tags": ["AI", "LLM", "open source"],
    },
    {
        "external_id": "demo-en-002",
        "title": "Agent frameworks converge on a shared tool-calling standard",
        "url": "https://example.com/en/agent-standard",
        "source": "demo_en",
        "source_name": "Demo English AI Feed",
        "lang": "en",
        "summary": "Several frameworks now speak the same tool-call dialect.",
        "content": "Interop reduces the cost of switching providers mid-project.",
        "author": "Demo Desk",
        "published_at": _ago(14),
        "heat_score": 76.0,
        "trend_score": 82.0,
        "keywords": ["agent", "tool calling", "interoperability"],
        "tags": ["AI Agent", "开发工具"],
    },
    {
        "external_id": "demo-en-003",
        "title": "Video generation model adds synchronized narration in multiple languages",
        "url": "https://example.com/en/video-narration",
        "source": "demo_en",
        "source_name": "Demo English AI Feed",
        "lang": "en",
        "summary": "The model renders speech and ambience on the native audio track.",
        "content": "Dialogue stays in the requested language and stays in sync.",
        "author": "Demo Desk",
        "published_at": _ago(26),
        "heat_score": 70.0,
        "trend_score": 68.0,
        "keywords": ["video generation", "synchronized audio", "narration"],
        "tags": ["AI视频", "多模态"],
    },
]


def _scenes() -> list[dict]:
    profile = get_profile("xhs_ai_tech")
    continuity = "固定主角：28岁女性，黑色短发，米白色针织衫，浅色办公桌，暖色台灯"
    return [
        {
            "index": 1,
            "duration": 8,
            "narration": "这条消息，可能和你每天写周报有关。",
            "on_screen_text": "先说结论",
            "visual_prompt": (
                "竖屏 9:16，桌面特写，笔记本电脑亮着文档界面，暖色台灯侧光，浅景深，"
                "Static Shot 之后缓慢 Push In，主角手指停在键盘上方"
            ),
            "ambience": "安静的室内环境音，远处轻微键盘敲击声",
            "sfx": "一声轻提示音",
            "continuity": continuity,
            "b_roll_note": "开场钩子，节奏要快，3 秒内必须给出画面信息",
        },
        {
            "index": 2,
            "duration": 10,
            "narration": "第一件事是它能省下多少时间，第二件事是它稳不稳定。这两个答案差别很大。",
            "on_screen_text": "两点说清楚",
            "visual_prompt": (
                "竖屏 9:16，中景，主角半身入画，屏幕上是两栏对比表格，Tracking Shot 轻微右移，"
                "主角手指向下划动切换两栏"
            ),
            "ambience": "室内环境音，纸张翻动",
            "sfx": "",
            "continuity": "延续第 1 镜的主角外貌、服装与桌面环境",
            "b_roll_note": "信息密度段，两点要分清楚",
        },
        {
            "index": 3,
            "duration": 9,
            "narration": "但真正卡住大部分人的不是效果，是没人敢为它负责。",
            "on_screen_text": "真正的卡点",
            "visual_prompt": (
                "竖屏 9:16，近景，主角皱眉看向屏幕侧边，屏幕光映在脸上，Zoom In 缓慢推进到肩部"
            ),
            "ambience": "室内环境音渐弱",
            "sfx": "",
            "continuity": "延续第 2 镜的主角与服装，光线保持一致",
            "b_roll_note": "转折，情绪落点",
        },
        {
            "index": 4,
            "duration": 10,
            "narration": "所以如果你要试，先拿一件无关紧要的事跑一周，别一上来就压核心流程。",
            "on_screen_text": "所以怎么试",
            "visual_prompt": (
                "竖屏 9:16，俯拍桌面，主角在一张便签上写下清单，Pencil 静止镜头，暖色调"
            ),
            "ambience": "书写声，笔尖划过纸面",
            "sfx": "",
            "continuity": "延续第 1 镜的主角手部与桌面道具",
            "b_roll_note": "给出可执行建议，别只讲道理",
        },
        {
            "index": 5,
            "duration": 8,
            "narration": "你已经在用哪一类 AI 工具？评论区说说你踩过的坑。",
            "on_screen_text": "你用哪个？",
            "visual_prompt": (
                "竖屏 9:16，中近景，主角看向镜头，背景是虚化的暖色房间，Static Shot 轻微呼吸感"
            ),
            "ambience": "室内环境音",
            "sfx": "轻微的结束提示音",
            "continuity": "延续第 3 镜的主角与光线",
            "b_roll_note": "结尾行动镜，必须清晰口播互动问题",
        },
    ]


def seed(db: Session) -> dict[str, int]:
    profile = get_profile("xhs_ai_tech")
    created = {"hotspots": 0, "topics": 0, "scripts": 0}

    hotspot_ids: list[int] = []
    for item in HOTSPOTS:
        existing = db.query(Hotspot).filter(Hotspot.external_id == item["external_id"]).first()
        if existing:
            hotspot_ids.append(existing.id)
            continue
        hotspot = Hotspot(**item, status="new")
        db.add(hotspot)
        db.flush()
        hotspot_ids.append(hotspot.id)
        created["hotspots"] += 1

    topic_specs = [
        (
            hotspot_ids[0],
            "开源模型降到三分之一成本，你会改用本地部署吗？",
            "不讲参数表，只讲这件事会改变谁的日常决策。",
            "先别划走——这条和你手头的事直接相关。",
            "热度正在爬升，现在入场还有窗口期。",
            "想用 AI 提效但不想看技术细节的职场人",
            ["开源", "大模型", "成本", "本地部署"],
            92.0,
        ),
        (
            hotspot_ids[1],
            "会议纪要错了，责任到底算谁的？",
            "从一次断句错误，切进企业里最麻烦的责任归属问题。",
            "这件事只有 3 小时热度，但值得一条视频。",
            "功能刚上线，争议还没定型，是最容易做出观点的时候。",
            "需要开会的职场人",
            ["会议纪要", "语音识别", "责任归属"],
            86.0,
        ),
        (
            hotspot_ids[3],
            "Agent 工具终于说同一种语言了，切换成本大降",
            "把技术收敛翻译成「你不用再重写一遍」这件事。",
            "三句话说清楚，不讲术语。",
            "框架同时收敛，是少见的窗口期。",
            "AI 开发者、独立开发者",
            ["Agent", "工具调用", "互操作"],
            80.0,
        ),
    ]

    topic_ids: list[int] = []
    for hotspot_id, title, angle, hook, why_now, audience, keywords, heat in topic_specs:
        # Seed must be idempotent: the workbench calls it on every empty-state
        # page, so a second call must not pile up duplicate topics.
        existing = (
            db.query(Topic)
            .filter(Topic.hotspot_id == hotspot_id, Topic.title == title)
            .first()
        )
        if existing is not None:
            topic_ids.append(existing.id)
            continue
        topic = Topic(
            hotspot_id=hotspot_id,
            title=title,
            angle=angle,
            hook=hook,
            why_now=why_now,
            audience=audience,
            keywords=keywords,
            heat_score=heat,
            style_profile_id=profile.id,
            status="approved",
        )
        db.add(topic)
        db.flush()
        topic_ids.append(topic.id)
        created["topics"] += 1

    script_title = "开源模型降到三分之一成本，你会改用本地部署吗？"
    existing_script = (
        db.query(Script)
        .filter(Script.topic_id == topic_ids[0], Script.title == script_title)
        .first()
    )
    if existing_script is not None:
        db.commit()
        return created

    script = Script(
        topic_id=topic_ids[0],
        title=script_title,
        body=(
            "先说结论：成本降到三分之一，不代表你该马上换。\n\n"
            "真正值得看的是两件事：一是你每周省下多少调用费，二是一旦供应商调价，你还有没有退路。\n\n"
            "第一件事算得清，第二件事才是大多数团队忽略的。\n\n"
            "所以如果你要试，先拿一件无关紧要的事跑一周，别一上来就压核心流程。\n\n"
            "你已经在用哪一类 AI 工具？评论区说说你踩过的坑。"
        ),
        tags=[
            "AI",
            "大模型",
            "开源模型",
            "本地部署",
            "AI编程",
            "职场效率",
            "AI工具",
            "本地部署教程",
            "大模型应用",
            "AI技术",
        ],
        cover_title="成本降了1/3",
        cover_subtitle="你该换吗？",
        cover_prompt=(
            "竖版 3:4 封面，深色科技感背景，上三分之一是醒目的中文字标题，"
            "中间三分之一是关键数字，下三分之一留白，极简干净不要花哨元素"
        ),
        scenes=_scenes(),
        style_profile_id=profile.id,
        target_duration=45,
        status="ready",
    )
    db.add(script)
    db.flush()
    created["scripts"] += 1

    for topic_id, hotspot_id in zip(topic_ids, [h for h in hotspot_ids[: len(topic_ids)]]):
        db.query(Hotspot).filter(Hotspot.id == hotspot_id).update(
            {"status": "selected", "topic_id": topic_id}
        )

    db.commit()
    return created
