# xhs-pla 架构

## 流水线

```
[热点采集]  -->  [选题]  -->  [脚本 + 分镜]  -->  [逐镜视频]  -->  [合成]  -->  [出片包]
 RSS/API        LLM 打分     LLM + 风格库      MiniMax H3      FFmpeg      ZIP
   |               |             |               |               |            |
 Hotspot        Topic        Script          VideoJob        VideoJob    PublishPackage
```

最后一公里是**人工在小红书 App 手动发布**。这不是偷懒，是现状：小红书开放平台
（open.xiaohongshu.com）目前只开放了 `basic_info` 权限，笔记详情接口明确不开放给个人
开发者，发笔记接口仍在「规划中」。等官方开放资质后，只需新增一个 publisher 模块，
前面的流水线完全不用动。

## 为什么是「分镜」而不是「一条 prompt」

MiniMax-H3 的能力边界直接决定了内容结构：

| 约束 | 数值 | 影响 |
|---|---|---|
| 单镜头时长 | 4-15 秒 | 一条 45 秒的笔记必须拆成 4-6 个镜头 |
| 画幅 | 768P / 2K，9:16 | 竖屏原生适配小红书 |
| 原生音轨 | H3 / H3-Max 自带 | 台词写进 prompt 的 `<d>[Chinese]...</d>` 即可，**不需要额外 TTS** |
| 首尾帧图生视频 | 支持 | 用同一张主角首帧图约束跨镜头角色一致性 |
| 多模态参考 | 仅 H3 支持 | H3-Max 不能传参考图集合，只能用单张首帧图 |
| Prompt 长度 | H3/H3-Max ≤ 7000 字符 | 分镜拆分让每镜 prompt 都很短，反而更可控 |

所以「分镜」不是设计偏好，是模型能力的必然结果。每镜独立提交、失败可单独重试、
成片再拼接，天然适合流水线和人工干预。

## 模块边界

| 模块 | 目录 | 职责 |
|---|---|---|
| ingest | `backend/app/ingest/` | 中英文源抓取、归一化、去重、热度打分 |
| content | `backend/app/content/` | 选题、脚本、标签、分镜、H3 prompt 生成 |
| video | `backend/app/video/` | 逐镜提交、轮询、FFmpeg 合成、字幕、出片包 |
| style | `backend/app/style/` | 小红书 AI 博主风格库（结构化数据，非 prompt 字符串） |
| web | `web/` | React 工作台：热点池 / 选题 / 分镜 / 视频 / 出片包 |

模块之间只通过 `models.py` 的表和 `schemas.py` 的 Pydantic 模型通信，
**`Scene` 是 content 与 video 的唯一交接面**。

## 风格库为什么是数据不是 prompt

风格是产品资产，要能被工作台展示、能被运营调整、能被 A/B 测试。
所以它落在 `style/profiles.py` 里作为结构化数据，由 content 模块在构造 LLM
system prompt 时拼进去，而不是硬编码在某段 prompt 模板里。

内置三套：

- `xhs_ai_tech` —— AI 科技资讯（把热点翻译成结论）
- `xhs_ai_tool` —— AI 工具实操（步骤即信任感）
- `xhs_ai_news` —— AI 热点快评（追时效）

每套都编码了同样一套底层规律：3 秒抓人 / 7 秒给理由 / 结尾给明确动作、
标题前 10 字含核心关键词、3+5+2 标签法则、封面决定点击率、
以及**禁用套话清单**（小红书 2026 年对 AI 味低质内容降权）。

## Provider 抽象

媒体生成走 `MediaProvider` 协议，真实实现 `MatrixMediaProvider` 通过
`mcode-tools` CLI 调用 MiniMax Matrix Connector，测试用 `FakeMediaProvider`。
LLM 同理，走 `LLMClient` 协议，`http`（OpenAI 兼容）/ `mock`（离线确定性）双后端。

这两个抽象保证**整条流水线在没有任何 API key 的情况下也能端到端跑通并测试**，
接上真实 key 只是换一个后端实现。

## 数据流

```
Hotspot(status=new)
  --POST /hotspots/{id}/select-->  Topic(status=draft)
  --POST /topics/generate------->  Topic(status=draft, angle/hook/why_now 已填)
  --POST /scripts/generate------>  Script(status=draft, scenes[] 已填)
  --POST /videos/jobs----------->  VideoJob(status=pending, scene_status[])
  --POST /videos/jobs/{id}/advance->  VideoJob(scene_status[] 逐镜推进)
  --POST /publish/packages------->  PublishPackage(status=ready)
  --GET  /publish/packages/{id}/export -> ZIP
```
