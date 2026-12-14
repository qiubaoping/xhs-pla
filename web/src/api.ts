/**
 * 后端 REST 封装。路径严格对齐 AGENTS.md 的接口契约（后端 router 已自带 /api 前缀）。
 * 这里不引入额外的状态管理，所有请求状态交给 react-query。
 */
import type {
  Health,
  Hotspot,
  HotspotList,
  HotspotStats,
  PackageDetail,
  PackageList,
  RefreshResult,
  SceneStatus,
  Script,
  ScriptDetail,
  ScriptGenerateRequest,
  ScriptList,
  ScriptUpdateRequest,
  StyleProfile,
  Topic,
  TopicGenerateRequest,
  TopicList,
  TopicUpdateRequest,
  VideoJob,
  VideoJobCreateRequest,
  VideoJobDetail,
  VideoJobList,
} from './types';

export const API_BASE = '/api';

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }

  /** 网络层错误（后端没起来）用这个文案。 */
  get isNetworkError(): boolean {
    return this.status === 0;
  }
}

async function readError(res: Response): Promise<string> {
  let text = '';
  try {
    text = await res.text();
  } catch {
    return `请求失败（HTTP ${res.status}）`;
  }
  const offline = `后端服务不可用（HTTP ${res.status}），请确认 FastAPI 服务正在运行`;
  if (!text) return offline;
  try {
    const parsed = JSON.parse(text) as { detail?: unknown; message?: unknown };
    if (typeof parsed.detail === 'string' && parsed.detail) return parsed.detail;
    if (parsed.detail !== undefined && parsed.detail !== null) return JSON.stringify(parsed.detail);
    if (typeof parsed.message === 'string' && parsed.message) return parsed.message;
  } catch {
    // 不是 JSON：多半是 Vite 代理在后端没启动时返回的错误页
    return offline;
  }
  return text;
}

const DEFAULT_TIMEOUT_MS = 60_000;
/** 需要等待 LLM / 媒体生成的接口给更长的超时。 */
const LONG_TIMEOUT_MS = 300_000;

async function request<T>(path: string, init?: RequestInit, timeoutMs = DEFAULT_TIMEOUT_MS): Promise<T> {
  let res: Response;
  const hasBody = init?.body !== undefined && init.body !== null;
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        // 没有请求体时不要带 Content-Type，否则后端会把空 body 当成 JSON 解析并报 422。
        ...(hasBody ? { 'Content-Type': 'application/json' } : {}),
        ...((init?.headers ?? {}) as Record<string, string>),
      },
    });
  } catch (err) {
    if ((err as Error).name === 'AbortError') {
      throw new ApiError(
        0,
        `请求超过 ${Math.round(timeoutMs / 1000)} 秒还没返回，后端可能仍在处理，稍后刷新看看`,
      );
    }
    throw new ApiError(0, `无法连接后端服务：${(err as Error).message || '网络请求失败'}`);
  } finally {
    window.clearTimeout(timer);
  }
  if (!res.ok) {
    throw new ApiError(res.status, await readError(res));
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  if (!text) return undefined as T;
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new ApiError(res.status, '后端返回了无法解析的数据');
  }
}

function json(body: unknown): RequestInit {
  return { method: 'POST', body: JSON.stringify(body) };
}

function patch(body: unknown): RequestInit {
  return { method: 'PATCH', body: JSON.stringify(body) };
}

function query(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue;
    search.set(key, String(value));
  }
  const s = search.toString();
  return s ? `?${s}` : '';
}

export interface HotspotQuery {
  lang?: string;
  status?: string;
  min_score?: number;
  limit?: number;
  offset?: number;
}

export interface TopicQuery {
  status?: string;
  limit?: number;
  offset?: number;
}

export interface ScriptQuery {
  topic_id?: number;
}

export interface VideoJobQuery {
  script_id?: number;
}

export interface PackageQuery {
  script_id?: number;
}

/* ------------------------------ health ------------------------------ */

export function fetchHealth(): Promise<Health> {
  return request<Health>('/health');
}

/* --------------------------- style profiles --------------------------- */

export function fetchStyleProfiles(): Promise<StyleProfile[]> {
  return request<StyleProfile[]>('/style-profiles');
}

/* ----------------------------- hotspots ----------------------------- */

export function listHotspots(params: HotspotQuery): Promise<HotspotList> {
  return request<HotspotList>(
    `/hotspots${query({
      lang: params.lang,
      status: params.status,
      min_score: params.min_score,
      limit: params.limit,
      offset: params.offset,
    })}`,
  );
}

export function fetchHotspotStats(): Promise<HotspotStats> {
  return request<HotspotStats>('/hotspots/stats');
}

/**
 * 立即采集。
 *
 * AGENTS.md 约定 body 是 `{"sources": [...], "lang": "all"}`，但后端早期实现把
 * `sources` 当成整个 body（列表）、`lang` 当成 query 参数。这里先按契约发，
 * 收到 422 再降级为数组 body + query 参数，保证两种后端实现都能跑通。
 */
export async function refreshHotspots(
  body: { sources?: string[]; lang?: string } = {},
): Promise<RefreshResult> {
  const sources = body.sources ?? [];
  const lang = body.lang ?? 'all';

  try {
    return await request<RefreshResult>('/hotspots/refresh', json({ sources, lang }), LONG_TIMEOUT_MS);
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 422) throw err;

    try {
      return await request<RefreshResult>(
        `/hotspots/refresh${query({ lang })}`,
        sources.length > 0 ? json(sources) : { method: 'POST' },
        LONG_TIMEOUT_MS,
      );
    } catch (fallbackErr) {
      if (!(fallbackErr instanceof ApiError) || fallbackErr.status !== 422) throw fallbackErr;
      return request<RefreshResult>(
        `/hotspots/refresh${query({ lang })}`,
        { method: 'POST' },
        LONG_TIMEOUT_MS,
      );
    }
  }
}

export function selectHotspot(id: number): Promise<{ topic_id: number }> {
  return request<{ topic_id: number }>(`/hotspots/${id}/select`, { method: 'POST' });
}

export function updateHotspot(id: number, body: { status: string }): Promise<Hotspot> {
  return request<Hotspot>(`/hotspots/${id}`, patch(body));
}

/* ------------------------------ topics ------------------------------ */

export function listTopics(params: TopicQuery = {}): Promise<TopicList> {
  return request<TopicList>(
    `/topics${query({ status: params.status, limit: params.limit, offset: params.offset })}`,
  );
}

export function generateTopics(body: TopicGenerateRequest): Promise<TopicList> {
  return request<TopicList>('/topics/generate', json(body), LONG_TIMEOUT_MS);
}

export function updateTopic(id: number, body: TopicUpdateRequest): Promise<Topic> {
  return request<Topic>(`/topics/${id}`, patch(body));
}

/* ------------------------------ scripts ----------------------------- */

export function listScripts(params: ScriptQuery = {}): Promise<ScriptList> {
  return request<ScriptList>(`/scripts${query({ topic_id: params.topic_id })}`);
}

export function generateScript(body: ScriptGenerateRequest): Promise<Script> {
  return request<Script>('/scripts/generate', json(body), LONG_TIMEOUT_MS);
}

export function fetchScript(id: number): Promise<ScriptDetail> {
  return request<ScriptDetail>(`/scripts/${id}`);
}

export function updateScript(id: number, body: ScriptUpdateRequest): Promise<ScriptDetail> {
  return request<ScriptDetail>(`/scripts/${id}`, patch(body));
}

/* ------------------------------ videos ------------------------------ */

export function listVideoJobs(params: VideoJobQuery = {}): Promise<VideoJobList> {
  return request<VideoJobList>(`/videos/jobs${query({ script_id: params.script_id })}`);
}

export function createVideoJob(body: VideoJobCreateRequest): Promise<VideoJob> {
  return request<VideoJob>('/videos/jobs', json(body), LONG_TIMEOUT_MS);
}

export function fetchVideoJob(id: number): Promise<VideoJobDetail> {
  return request<VideoJobDetail>(`/videos/jobs/${id}`);
}

export function fetchVideoJobScenes(id: number): Promise<{ items: SceneStatus[] }> {
  return request<{ items: SceneStatus[] }>(`/videos/jobs/${id}/scenes`);
}

/**
 * 推进一次渲染并回传最新状态。
 *
 * AGENTS.md 的契约里没有列这个路由（只有 GET /videos/jobs/{id}），
 * 但运营需要主动推进的入口，所以这里保留：后端未实现时返回 404，
 * 调用方会退回 GET 详情继续刷新。
 */
export function advanceVideoJob(id: number): Promise<VideoJobDetail> {
  return request<VideoJobDetail>(`/videos/jobs/${id}/advance`, { method: 'POST' });
}

/* ------------------------------ publish ----------------------------- */

export function listPackages(params: PackageQuery = {}): Promise<PackageList> {
  return request<PackageList>(`/publish/packages${query({ script_id: params.script_id })}`);
}

export function createPackage(body: { script_id: number }): Promise<PackageDetail> {
  // 生成出片包会把整条视频渲染完再打包，可能跑很久。
  return request<PackageDetail>('/publish/packages', json(body), 600_000);
}

/** 导出 zip：需要触发浏览器下载，因此不走 JSON 解析。 */
export async function downloadPackage(id: number): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/publish/packages/${id}/export`);
  } catch (err) {
    throw new ApiError(0, `无法连接后端服务：${(err as Error).message || '网络请求失败'}`);
  }
  if (!res.ok) throw new ApiError(res.status, await readError(res));
  const blob = await res.blob();
  const disposition = res.headers.get('content-disposition') ?? '';
  const matched = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition);
  const filename = matched?.[1] ? decodeURIComponent(matched[1]) : `publish-package-${id}.zip`;
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 2000);
}
