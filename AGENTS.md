# xhs-pla 开发规范（所有 Agent 必读）

## 项目一句话
AI 博主流水线：热点采集 → 选题打分 → 脚本+分镜 → MiniMax H3 逐镜出片 → 合成 → 导出小红书出片包（人工发布）。

## 不可协商的技术决策（已由主控确定，Agent 不要更改）
- 后端：Python 3.11 + FastAPI + SQLAlchemy 2.0 (sync) + SQLite。ORM 用 `backend/app/models.py` 里的现成模型，不要新建表。
- 前端：React 18 + TypeScript + Vite + TailwindCSS + TanStack Query。构建产物 `web/dist`，由 FastAPI 静态托管。
- LLM：`backend/app/llm.py` 提供的 `LLMClient`（http / mock 双后端）。**禁止在业务代码里直接写 HTTP 请求**，一律走 `get_llm()`。
- 视频/图片/语音生成：`backend/app/video/provider.py` 的 `MediaProvider` 协议。**禁止在业务代码里直接 subprocess 调 CLI**，一律走 provider。
- RSS/Atom 解析：**只用 Python 标准库** `xml.etree.ElementTree`，不要引入 feedparser 等第三方解析库。
- HTTP 出站统一用 `httpx`，超时显式设置，失败必须有重试+降级，不能让单个源失败拖垮整轮采集。
- 所有 Pydantic 模型用 v2 语法（`model_config`、`field_validator`），不要用 v1 的 `class Config` 或 `orm_mode`。

## 文件归属（严禁越界修改）
| 目录 | 归属 |
|---|---|
| `backend/app/models.py` `schemas.py` `config.py` `db.py` `llm.py` `style/` `api/deps.py` | 主控（**只读**） |
| `backend/app/ingest/**` `backend/app/api/hotspots.py` | Agent-ingest |
| `backend/app/content/**` `backend/app/prompts/**` `backend/app/api/topics.py` `backend/app/api/scripts.py` | Agent-content |
| `backend/app/video/**` `backend/app/api/videos.py` `backend/app/api/publish.py` | Agent-video |
| `web/**` | Agent-web |
| `backend/app/main.py` `backend/tests/conftest.py` `docs/**` `README.md` | 主控 |

## 共享契约（必须严格遵守，否则集成会炸）
### 数据模型（`backend/app/models.py`）
字段名、类型、可空性都是既定的。新增字段只允许追加到末尾，且必须给默认值。

### API 契约（主控会在 `backend/app/main.py` 里挂载各 router）
每个模块导出模块级 `router = APIRouter()`，并带 `tags=[...]`。路径前缀已含 `/api`，router 内部不要再写 `/api`。

#### Agent-ingest → `backend/app/api/hotspots.py`
```
GET  /hotspots?lang=all|zh|en&status=new|selected|used|ignored&min_score=0&limit=50&offset=0   -> HotspotList
GET  /hotspots/stats                                                                     -> HotspotStats
POST /hotspots/refresh        body {"sources": ["..."], "lang": "all"}                    -> RefreshResult
POST /hotspots/{id}/select                                                                 -> {"topic_id": int}
PATCH /hotspots/{id}          body {"status": "..."}                                      -> Hotspot
```

#### Agent-content → `backend/app/api/topics.py` + `scripts.py`
```
GET   /topics?status=draft|approved|rejected|scripted&limit=&offset=                           -> TopicList
POST  /topics/generate    body {"hotspot_ids":[int], "style_profile_id":"xhs_ai_tech", "count":3} -> TopicList
PATCH /topics/{id}        body {"title":str?,"angle":str?,"hook":str?,"why_now":str?,"status":str?} -> Topic
GET   /scripts?topic_id=int                                                               -> ScriptList
POST  /scripts/generate   body {"topic_id":int,"style_profile_id":"xhs_ai_tech","scene_count":5,"target_duration":45} -> Script
GET   /scripts/{id}                                                                   -> ScriptDetail
PATCH /scripts/{id}         body {"title":str?,"body":str?,"tags":[str]?,"scenes":[Scene]?}  -> ScriptDetail
```

#### Agent-video → `backend/app/api/videos.py` + `publish.py`
```
GET  /videos/jobs?script_id=int                                                          -> VideoJobList
POST /videos/jobs   body {"script_id":int,"model":"MiniMax-H3","resolution":"768P","ratio":"9:16"} -> VideoJob
GET  /videos/jobs/{id}                                                                   -> VideoJobDetail
GET  /videos/jobs/{id}/scenes                                                            -> SceneStatusList
GET  /publish/packages?script_id=int                                                     -> PackageList
POST /publish/packages  body {"script_id":int}                                          -> PackageDetail
GET  /publish/packages/{id}/export                                                       -> zip 文件流
```

### Provider 注入约定（video 模块必须遵守）

video 模块通过 `backend/app/video/provider.py` 里的 `get_provider()` 工厂拿到 `MediaProvider` 实例，
**并且 router 必须用 FastAPI 依赖注入它**，不要在函数体里直接实例化：

```python
# backend/app/video/provider.py
def get_provider() -> MediaProvider:
    return MatrixMediaProvider()

# backend/app/api/videos.py
from ..video.provider import MediaProvider, get_provider

def provider_dep() -> MediaProvider:
    return get_provider()

ProviderDep = Depends(provider_dep)
```

这样测试才能用 `app.dependency_overrides[get_provider] = lambda: FakeMediaProvider()` 覆盖，
**保证测试不联网、不消耗任何额度**。这是硬性要求。

### LLM 注入约定（content 模块必须遵守）

content 模块的 router 用 `backend/app/api/deps.py` 里的 `LLM = Depends(llm_client)` 注入 LLM，
不要在函数体里直接 `get_llm()`。测试覆盖 `app.dependency_overrides[llm_client] = lambda: MockLLMClient()`。

### 分镜（Scene）数据结构 —— content 与 video 模块的交接面，最容易出错的地方
```python
class Scene(BaseModel):
    index: int              # 从 1 开始，顺序即播放顺序
    duration: int           # 秒，4-15（MiniMax-H3 允许 4-15）
    narration: str          # 口播台词，会写进 H3 prompt 的对白段，驱动原生音轨
    on_screen_text: str     # 屏幕字幕/贴纸文字
    visual_prompt: str      # 画面描述：主体+场景+风格+构图+运镜+动作
    ambience: str           # 环境音描述
    sfx: str                # 音效描述
    continuity: str         # 与上一镜的连续性锚点（角色/服装/道具保持一致）
    b_roll_note: str        # 剪辑备注
```
`Script.scenes` 是 `List[Scene]`（JSON 列）。video 模块消费它，**不要在 video 模块重新定义 Scene**。

## 硬性质量要求
1. 每个模块都要有 pytest 测试，`pytest backend/tests -q` 必须全绿。
2. 测试**不依赖网络、不依赖真实 API key**。LLM 用 mock 后端，媒体生成用 provider 的 fake 实现。
3. 所有外部调用必须有超时 + 有限重试 + 明确错误信息；错误信息要能定位到是哪个源/哪个镜头。
4. 不要硬编码任何 key、token、cookie。密钥只从 `backend/app/config.py` 的 Settings 读。
5. 日志用 `logging.getLogger(__name__)`，不要用 `print()`（脚本入口除外）。
6. 中文内容必须用 UTF-8，文件读写显式 `encoding="utf-8"`。
7. 代码注释解释「为什么」，不要复述代码在做什么。

## 交付要求
完成后必须报告：实现了哪些文件、跑了什么测试命令及结果、哪些地方没做或没验证。不要谎报测试通过。