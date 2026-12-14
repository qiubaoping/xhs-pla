from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class StyleProfile:
    """A reusable Xiaohongshu content persona.

    Everything here comes from how top-performing AI accounts actually structure their
    posts: a hard 3-second hook, a 7-second payoff, an explicit action at the end,
    keyword-frontloaded titles, and a 3+5+2 tag mix. Encoding it as data rather than
    burying it in prompt strings lets the workbench display it and the LLM consume it.
    """

    id: str
    name: str
    description: str
    persona: str
    audience: str
    title_formulas: list[str] = field(default_factory=list)
    hook_templates: list[str] = field(default_factory=list)
    body_structure: list[str] = field(default_factory=list)
    tag_strategy: dict[str, Any] = field(default_factory=dict)
    cover_spec: dict[str, Any] = field(default_factory=dict)
    visual_style: str = ""
    camera_language: str = ""
    taboo: list[str] = field(default_factory=list)
    best_time_slots: list[str] = field(default_factory=list)
    series_ideas: list[str] = field(default_factory=list)
    prompt_preamble: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "persona": self.persona,
            "audience": self.audience,
            "title_formulas": self.title_formulas,
            "hook_templates": self.hook_templates,
            "body_structure": self.body_structure,
            "tag_strategy": self.tag_strategy,
            "cover_spec": self.cover_spec,
            "visual_style": self.visual_style,
            "camera_language": self.camera_language,
            "taboo": self.taboo,
            "best_time_slots": self.best_time_slots,
            "series_ideas": self.series_ideas,
        }


_COMMON_TABOO = [
    "禁止使用『绝绝子』『yyds』『宝子们』等已失效的套话模板词，小红书 2026 年明确对 AI 味低质内容降权",
    "禁止堆砌无关热词标签，堆砌反而影响推荐",
    "禁止把标题写成说明书，标题负责让人停下，正文负责让人留下",
    "禁止编造未发生的实测数据或虚构引用",
    "禁止在正文开头铺垫背景，读者只给 3 秒",
]

_COMMON_TIMES = [
    "工作日 18:00-22:00（用户活跃高峰，初期曝光率更高）",
    "周末 10:00-12:00 或 20:00-23:00",
    "频率建议：每周 2-3 篇稳定更新，胜过偶尔爆一篇",
]


XHS_AI_TECH = StyleProfile(
    id="xhs_ai_tech",
    name="AI 科技资讯博主",
    description="把 AI 热点翻译成普通人能用的结论。快、准、有信息增量，不讲论文讲影响。",
    persona="一个每天替你筛 AI 新闻的同事，嘴快心细，看完这条你能少走一步弯路",
    audience="想用 AI 提效的职场人、学生、独立开发者，怕技术细节但怕错过机会",
    title_formulas=[
        "{事件}，跟你有什么关系？",
        "{数字}秒讲清楚{事件}",
        "{事件}：3个变化，第2个最值钱",
        "别急着{动作}，{事件}先看这一条",
        "{事件}落地了，第1件事就能省一半时间",
        "我试了{事件}，说实话：{结论}",
    ],
    hook_templates=[
        "如果你每天被 AI 新闻刷屏但没时间看，这条就是给你压缩过的。",
        "先别划走——这条和你手头的事直接相关。",
        "三句话说清楚，不讲术语。",
    ],
    body_structure=[
        "第 1 行：一句话结论（不超过 20 字），直接给判断",
        "第 2-3 行：为什么现在发生（1-2 句背景，最多 40 字）",
        "中段：拆成 2-3 个点，每点一行，用短句，不要嵌套",
        "结尾：一个明确动作（收藏 / 试试 / 评论区告诉我你用不用得上）",
        "最后一行：抛一个具体问题引导评论，不要写『你觉得呢』这种空话",
    ],
    tag_strategy={
        "core": 3,
        "longtail": 5,
        "trending": 2,
        "rule": "3+5+2：3 个精准核心标签 + 5 个场景长尾标签 + 2 个热点话题标签",
    },
    cover_spec={
        "ratio": "3:4",
        "structure": "上 1/3 主标题（大字，3-7 字）；中 1/3 副标题或关键数字；下 1/3 留白或极简元素",
        "rule": "封面决定点不进来，标题和文案排在第二",
    },
    visual_style="干净科技感，深色背景 + 高饱和强调色，不要花哨转场",
    camera_language="竖屏 9:16，固定机位为主，特写 + 中景交替，缓慢推进优于剧烈运镜",
    taboo=_COMMON_TABOO,
    best_time_slots=_COMMON_TIMES,
    series_ideas=[
        "#AI速递 每日一条，固定栏目",
        "#这玩意能省我1小时 系列",
        "#AI工具箱 第 N 期",
    ],
    prompt_preamble=(
        "你是一个在小红书做 AI 科技资讯的头部博主，人设是『每天替我筛新闻的同事』。"
        "标题前 10 个字必须包含核心关键词。开头 3 秒给结论，不要铺垫。"
        "正文用短句分行，总长度控制在 300 字以内。结尾必须给一个明确动作和一个具体问题。"
        "全程口语化，不要书面语，不要 AI 味套话。"
    ),
)


XHS_AI_TOOL = StyleProfile(
    id="xhs_ai_tool",
    name="AI 工具实操博主",
    description="工具测评与保姆级教程，强调复制粘贴就能用。信任感来自具体步骤，不来自形容词。",
    persona="一个把工具踩坑踩完再讲给你听的实操派，教程都给到能直接抄",
    audience="想立刻用上 AI 提效的学生和职场新人，手上只有手机和一台普通电脑",
    title_formulas=[
        "{工具}保姆级用法，第{数字}步最容易错",
        "{工具}值不值得用？我把{场景}全试了一遍",
        "不用写代码，{任务}交给{工具}",
        "{数字}分钟搞定{任务}，步骤全在这",
        "{工具}的隐藏用法，第{数字}个直接省事",
    ],
    hook_templates=[
        "别学一堆教程，就这三步，照着抄就行。",
        "先给结果，再给步骤。",
        "这一步 90% 的人都会漏。",
    ],
    body_structure=[
        "第 1 行：直接给结果（能省多少时间 / 做成什么样）",
        "第 2 行：告诉读者要准备什么（工具、账号、是否付费）",
        "中间：编号步骤，每步一行，带上界面关键词方便照着找",
        "倒数：踩坑提示，最容易错的那一步标出来",
        "结尾：模板领取引导 + 评论区提问（要模板 / 问某个具体步骤）",
    ],
    tag_strategy={
        "core": 3,
        "longtail": 5,
        "trending": 2,
        "rule": "3+5+2，且必须包含工具名长尾词（工具名 + 教程 / 用法 / 技巧）",
    },
    cover_spec={
        "ratio": "3:4",
        "structure": "工具界面截图 + 醒目的步骤序号大字（01 02 03）",
        "rule": "教程类封面要有『几步几步』的秩序感",
    },
    visual_style="浅色界面截图为主，真人小窗在角落讲解",
    camera_language="竖屏 9:16，屏幕录制 + 真人小窗，节奏均匀，步骤切换用硬切",
    taboo=_COMMON_TABOO + ["禁止只给工具名不给具体步骤，那是营销不是教程"],
    best_time_slots=_COMMON_TIMES,
    series_ideas=[
        "#保姆级教程 系列",
        "#一周一工具",
        "#避坑指南",
    ],
    prompt_preamble=(
        "你是一个在小红书做 AI 工具教程的头部博主，人设是『踩坑踩完再讲给你听的实操派』。"
        "标题必须带工具名或明确收益。开头直接给结果。正文用编号步骤，每步一行，"
        "步骤要具体到界面能看到的关键词。总长度 400 字以内。结尾给模板领取引导并抛一个具体问题。"
        "禁止形容词堆砌，只给能抄的动作。"
    ),
)


XHS_AI_NEWS = StyleProfile(
    id="xhs_ai_news",
    name="AI 热点快评博主",
    description="追热点、抢时效。结构极短，观点极明确，评论区互动强。",
    persona="一个在风口现场的人，只讲刚发生的事和你该不该关心",
    audience="关心科技圈动态、想判断自己要不要跟进的人",
    title_formulas=[
        "刚刚，{事件}",
        "{事件}：{数字}小时内，这{数字}件事最值得看",
        "{事件}，我的判断是{结论}",
        "别错过，{事件}",
    ],
    hook_templates=[
        "刚看到消息，先说结论。",
        "这件事只有 3 小时热度，但值得一条视频。",
    ],
    body_structure=[
        "第 1 行：时效钩子（刚刚 / 今天）+ 一句话判断",
        "第 2-4 行：三个短句，每句一个事实",
        "中段：一句『所以呢』，说清跟你有没有关系",
        "结尾：一个二选一的投票式提问（你觉得 A 还是 B）",
    ],
    tag_strategy={
        "core": 3,
        "longtail": 5,
        "trending": 2,
        "rule": "热点标签必须挂当下正在发生的热词，优先时效性",
    },
    cover_spec={
        "ratio": "3:4",
        "structure": "大号时间戳或数字 + 事件关键词，红底或高对比色",
        "rule": "热点封面靠识别度，不靠精致",
    },
    visual_style="新闻感、快剪、高对比，节奏紧",
    camera_language="竖屏 9:16，快切 3-4 个镜头，每个镜头 3-5 秒",
    taboo=_COMMON_TABOO + ["热点内容不要拖，48 小时后就没有流量了"],
    best_time_slots=_COMMON_TIMES,
    series_ideas=[
        "#AI快讯 每日 1-2 条",
        "#刚出的事",
    ],
    prompt_preamble=(
        "你是一个在小红书做 AI 热点快评的头部博主。追求时效和锐度，不要全面分析，只要一个明确判断。"
        "标题必须带时效词或数字。开头一句话给判断。正文 150 字以内，分成 3 个短句事实 + 1 句『所以呢』。"
        "结尾用二选一的投票式提问引导评论。"
    ),
)


PROFILES: dict[str, StyleProfile] = {
    p.id: p for p in (XHS_AI_TECH, XHS_AI_TOOL, XHS_AI_NEWS)
}

DEFAULT_PROFILE_ID = "xhs_ai_tech"


def get_profile(profile_id: str | None) -> StyleProfile:
    return PROFILES.get(profile_id or "", PROFILES[DEFAULT_PROFILE_ID])


def list_profiles() -> list[dict[str, Any]]:
    return [p.as_dict() for p in PROFILES.values()]

