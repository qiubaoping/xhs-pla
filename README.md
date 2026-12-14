# xhs-pla

**AI 博主内容流水线 —— 从热点到小红书成片，一站式。**

抓 AI 热点 → 选题打分 → 写脚本拆分镜 → MiniMax H3 逐镜出片 → FFmpeg 合成 →
导出小红书出片包。最后一步由人工在 App 里发布。

---

## 它解决什么

做 AI 赛道的博主，瓶颈从来不是「写不出来」，而是**每天要同时干四件事**：
盯热点、想选题、写文案剪视频。做完全套，一周就过去了。

xhs-pla 把前四件变成一条可编排的流水线，把「凭感觉」变成「有评分、有风格规范、
有格式契约」。最后一步保留人工，是因为小红书目前没有面向个人开发者的发笔记 API，
半自动比账号被封划算得多。

## 特点

- **热点源覆盖中英文**：OpenAI / Anthropic / DeepMind / Hugging Face / arXiv /
  Hacker News / GitHub Trending / Google News，以及机器之心、量子位、InfoQ 中文等。
  源可用性实测探活，不通的自动降级跳过。
- **风格库是结构化数据，不是提示词**：内置三套小红书 AI 博主人设，编码了
  3 秒抓人 / 7 秒给理由 / 结尾给动作、标题前 10 字含核心关键词、3+5+2 标签法则、
  以及禁用套话清单。运营在工作台里就能改、能对照。
- **分镜即结构**：H3 单镜头 4-15 秒，一条 45 秒笔记拆成 4-6 镜。每镜独立提交、
  失败单独重试、角色一致性靠 continuity 锚点 + 统一首帧图维持。
- **自带原生音轨**：H3 / H3-Max 的台词直接写在 prompt 的 `<d>[Chinese]...</d>` 里，
  模型生成同步人声，不需要外挂 TTS。
- **零 key 也能跑通**：LLM 和媒体生成都做了 provider 抽象，带 mock / fake 实现，
  `pytest` 全绿不消耗任何额度。

## 快速开始

```bash
# 后端
cd backend
pip install -r requirements.txt
cp ../.env.example ../.env      # 填 LLM_API_KEY 等；不填也能用 mock 跑通
python -m uvicorn app.main:app --reload --port 8000

# 前端
cd web
npm install
npm run dev                     # http://localhost:5173，/api 已代理到 :8000
```

打开 http://localhost:5173 ，按顶栏的流水线依次走：
**热点池 → 选题 → 脚本&分镜 → 视频 → 出片包**。

生产模式下 `npm run build` 的产物在 `web/dist`，后端会直接托管，单端口访问。

## 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `LLM_BACKEND` | `mock` | `http` 走真实 OpenAI 兼容接口（MiniMax / DeepSeek / 智谱都行） |
| `LLM_BASE_URL` | `https://api.minimax.chat/v1` | LLM 接口地址 |
| `LLM_API_KEY` | 空 | 你的 key，**只放 `.env`，别提交** |
| `LLM_MODEL` | `MiniMax-M2` | 模型名 |
| `VIDEO_MODEL` | `MiniMax-H3` | `MiniMax-H3` / `MiniMax-H3-Max` / `MiniMax-Hailuo-2.3` |
| `VIDEO_RESOLUTION` | `768P` | H3-Max 不支持 2K |
| `VIDEO_RATIO` | `9:16` | 小红书竖屏 |
| `MATRIX_CLI` | `mcode-tools` | 媒体生成 CLI 路径 |
| `DATABASE_URL` | `sqlite:///./data/xhs_pla.db` | SQLite |

## 目录结构

```
backend/app/
  ingest/      热点采集：源注册表、抓取、归一化、去重、热度打分
  content/     选题、脚本、分镜、H3 prompt 生成
  video/       逐镜提交、轮询、FFmpeg 合成、字幕、出片包
  style/       小红书风格库（结构化数据）
  api/         FastAPI 路由
web/           React + TS 工作台
docs/          架构说明
```

## 出片包里有什么

导出 ZIP，内含：

- `video.mp4` —— 竖屏成片（含烧录字幕）
- `cover.jpg` —— 封面
- `title.txt` / `caption.txt` / `tags.txt` —— 标题、正文、标签，复制即用
- `发布说明.md` —— 建议发布时间段、发布 checklist、注意事项

## 内容合规提醒

- 小红书对 AI 生成的低质内容有降权机制。**别把「绝绝子」「yyds」那套模板词直接发出去**，
  风格库里已把这类词写进禁用清单，务必在正文里注入真实细节。
- 建议发布时段：工作日 18:00-22:00、周末 10:00-12:00 / 20:00-23:00；
  频率每周 2-3 篇稳定更新，胜过偶尔爆一篇。
- 热点内容的保质期约 48 小时，别屯稿。
- 视频生成是**付费**的（M Plan 周额度或账户余额），批量跑之前先用 1 条试水。

## 当前状态（2026-12-14 验证）

- 后端 `pytest` **98 项全绿**；前端 `tsc --noEmit && vite build` 通过（94 modules）。
- GitHub Actions 已启用并跑通（`.github/workflows/ci.yml`，后端 job 在 runner 上装 ffmpeg）。
- 端到端跑通：热点 → 选题 → 脚本分镜 → 逐镜渲染 → 合成 → 导出 zip（含 video.mp4 /
  cover.jpg / caption.txt / tags.txt / title.txt / 发布说明.md）。
- 实时探测 **10 个可用源**：OpenAI News、Google DeepMind、Google AI Blog、TechCrunch AI、
  The Verge、arXiv cs.AI/cs.LG、Berkeley AI Research、Hacker News（Algolia）、
  GitHub Trending、量子位、InfoQ 中文、IT之家、少数派。
  探活不通过的（Anthropic 无 RSS、Hugging Face、MarkTechPost 403、机器之心/36氪 返回 HTML）已保留在
  `ingest/sources.py` 里并标注原因，未删除。
- 单轮采集约 35 秒，落库 180-220 条（14 天时间窗 + AI 相关性过滤后）。

### CI

GitHub Actions 工作流在 **`.github/workflows/ci.yml`**：push 到 `main` 或提 PR 时自动跑
后端 `pytest` 与前端 `tsc --noEmit && vite build`。
后端测试会用 ffmpeg 生成占位视频，workflow 里已安装 ffmpeg。

## 后续路线

- [ ] 小红书开放平台资质通过后，接入官方发笔记 API（publisher 模块，前面的流水线不用动）
- [ ] 竞品笔记拆解：把爆款笔记喂进风格库，生成可复用的「爆款公式」
- [ ] 数据回流：发布后把播放/点赞/收藏灌回热度模型，形成闭环
- [ ] 多账号矩阵：同一批热点，按不同风格 profile 分发
