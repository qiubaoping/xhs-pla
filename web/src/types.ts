/**
 * 与后端 backend/app/schemas.py 一一对应的前端类型。
 * 字段名必须与后端保持一致，不要在此处做重命名或驼峰化。
 */

export interface Hotspot {
  id: number
  external_id: string
  title: string
  url: string
  source: string
  source_name: string
  lang: string
  summary: string
  author: string
  published_at: string | null
  fetched_at: string
  heat_score: number
  trend_score: number
  keywords: string[]
  tags: string[]
  status: string
  topic_id: number | null
}

export interface HotspotList {
  items: Hotspot[]
  total: number
}

export interface HotspotStats {
  total: number
  by_lang: Record<string, number>
  by_status: Record<string, number>
  by_source: Record<string, number>
  avg_heat_score: number
}

export interface RefreshResult {
  fetched: number
  created: number
  updated: number
  failed_sources: string[]
  elapsed_seconds: number
}

export interface Topic {
  id: number
  hotspot_id: number | null
  title: string
  angle: string
  hook: string
  why_now: string
  audience: string
  keywords: string[]
  heat_score: number
  style_profile_id: string
  status: string
  created_at: string
  updated_at: string
}

export interface TopicList {
  items: Topic[]
  total: number
}

/** 分镜：content 与 video 模块的交接面，字段严格对齐后端 Scene。 */
export interface Scene {
  index: number
  duration: number
  narration: string
  on_screen_text: string
  visual_prompt: string
  ambience: string
  sfx: string
  continuity: string
  b_roll_note: string
}

export interface Script {
  id: number
  topic_id: number
  title: string
  body: string
  tags: string[]
  cover_title: string
  cover_subtitle: string
  cover_prompt: string
  scenes: Scene[]
  style_profile_id: string
  target_duration: number
  status: string
  created_at: string
  updated_at: string
}

export interface ScriptDetail extends Script {
  topic: Topic | null
}

export interface ScriptList {
  items: Script[]
  total: number
}

export interface VideoJob {
  id: number
  script_id: number
  model: string
  resolution: string
  ratio: string
  status: string
  output_path: string
  cover_path: string
  error: string
  created_at: string
  updated_at: string
}

export interface SceneStatus {
  index: number
  duration: number
  status: string
  provider_task_id: string
  video_url: string
  local_path: string
  error: string
}

/** 后端 scene_status 是 list[dict]，字段可能缺失，这里按宽松结构接收。 */
export type VideoSceneStatus = Partial<SceneStatus>

export interface VideoJobDetail extends VideoJob {
  scene_status: VideoSceneStatus[]
}

export interface VideoJobList {
  items: VideoJob[]
  total: number
}

export interface PublishPackage {
  id: number
  script_id: number
  video_path: string
  cover_path: string
  title: string
  body: string
  tags: string[]
  scheduled_at: string
  best_time_slots: string[]
  status: string
  export_path: string
  created_at: string
  updated_at: string
}

export interface PackageDetail extends PublishPackage {
  script: Script | null
}

export interface PackageList {
  items: PublishPackage[]
  total: number
}

export interface StyleProfile {
  id: string
  name: string
  description: string
  persona: string
  audience: string
  title_formulas: string[]
  body_structure: string[]
  tag_strategy: Record<string, unknown>
  cover_spec: Record<string, unknown>
  visual_style: string
  camera_language: string
  taboo: string[]
  best_time_slots: string[]
  series_ideas: string[]
}

export interface Health {
  status: string
  version: string
  llm_backend: string
  video_model: string
}

/* ---------- 请求体（与后端 Pydantic 请求模型对齐） ---------- */

export interface HotspotRefreshRequest {
  sources?: string[]
  lang?: string
}

export interface TopicUpdateRequest {
  title?: string
  angle?: string
  hook?: string
  why_now?: string
  status?: string
}

export interface TopicGenerateRequest {
  hotspot_ids: number[]
  style_profile_id: string
  count: number
}

export interface ScriptGenerateRequest {
  topic_id: number
  style_profile_id: string
  scene_count: number
  target_duration: number
}

export interface ScriptUpdateRequest {
  title?: string
  body?: string
  tags?: string[]
  cover_title?: string
  cover_subtitle?: string
  cover_prompt?: string
  scenes?: Scene[]
}

export interface VideoJobCreateRequest {
  script_id: number
  model: string
  resolution: string
  ratio: string
}

export interface PackageCreateRequest {
  script_id: number
}
