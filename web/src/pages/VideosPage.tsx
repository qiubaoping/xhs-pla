import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';

import {
  advanceVideoJob,
  createVideoJob,
  fetchVideoJob,
  fetchVideoJobScenes,
  listScripts,
  listVideoJobs,
} from '../api';
import { ApiError } from '../api';
import { IconPlay, IconRefresh } from '../components/icons';
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Field,
  LoadingBlock,
  Panel,
  PanelHeader,
  Select,
  cx,
} from '../components/ui';
import { formatRelative, resolveMediaUrl } from '../lib/format';
import type { VideoJob, VideoJobDetail, VideoSceneStatus } from '../types';

// 与后端 video/provider.py 的能力表保持一致：分辨率/画幅按模型给出，
// 避免运营选到后端不接受的组合（后端会直接 400）。
const RATIO_OPTIONS = ['9:16', '3:4', '1:1', '16:9', '4:3', '21:9', 'adaptive'];

const MODEL_OPTIONS = [
  { value: 'MiniMax-H3', label: 'MiniMax-H3（4-15 秒）', resolutions: ['768P', '2K'], ratios: RATIO_OPTIONS },
  { value: 'MiniMax-H3-Max', label: 'MiniMax-H3-Max（5-15 秒）', resolutions: ['480P', '768P'], ratios: RATIO_OPTIONS },
  {
    value: 'MiniMax-Hailuo-2.3',
    label: 'MiniMax-Hailuo-2.3（6 / 10 秒）',
    resolutions: ['768P', '1080P'],
    ratios: [],
  },
];

function modelSpec(model: string) {
  return MODEL_OPTIONS.find((option) => option.value === model) ?? MODEL_OPTIONS[0];
}

const JOB_TONE: Record<string, 'neutral' | 'info' | 'success' | 'danger'> = {
  pending: 'neutral',
  queued: 'neutral',
  running: 'info',
  processing: 'info',
  succeeded: 'success',
  success: 'success',
  done: 'success',
  completed: 'success',
  failed: 'danger',
  error: 'danger',
};

const JOB_LABEL: Record<string, string> = {
  pending: '等待中',
  queued: '排队中',
  running: '渲染中',
  processing: '渲染中',
  succeeded: '已完成',
  success: '已完成',
  done: '已完成',
  completed: '已完成',
  failed: '失败',
  error: '失败',
};

function toneOf(status: string | undefined): 'neutral' | 'info' | 'success' | 'danger' {
  return JOB_TONE[(status ?? '').toLowerCase()] ?? 'neutral';
}

function labelOf(status: string | undefined): string {
  return JOB_LABEL[(status ?? '').toLowerCase()] ?? status ?? '未知';
}

function SceneStatusRow({ scene }: { scene: VideoSceneStatus }) {
  const videoUrl = resolveMediaUrl(scene.video_url) ?? resolveMediaUrl(scene.local_path);

  return (
    <li className="rounded-lg border border-ink-700/70 bg-ink-850/50 p-2.5">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="flex h-5 w-5 items-center justify-center rounded bg-accent-500/15 text-[10px] font-semibold text-accent-300">
          {scene.index ?? '?'}
        </span>
        <Badge tone={toneOf(scene.status)}>{labelOf(scene.status)}</Badge>
        {scene.duration ? <span className="text-slate-500">{scene.duration}s</span> : null}
        {scene.provider_task_id ? (
          <span className="truncate font-mono text-[11px] text-slate-500">
            task_id: {scene.provider_task_id}
          </span>
        ) : null}
      </div>
      {scene.error ? <p className="mt-1.5 text-[11px] text-rose-300">{scene.error}</p> : null}
      {videoUrl ? (
        <video
          controls
          preload="none"
          className="mt-2 max-h-[320px] w-full rounded-md border border-ink-700 bg-black"
          src={videoUrl}
        />
      ) : null}
    </li>
  );
}

function JobCard({ job }: { job: VideoJob }) {
  const jobId = job.id;
  const queryClient = useQueryClient();
  const [expanded, setExpanded] = useState(false);

  const jobQuery = useQuery({
    queryKey: ['video-job', jobId],
    queryFn: () => fetchVideoJob(jobId),
    enabled: expanded,
    refetchInterval: (query) => {
      const status = (query.state.data?.status ?? '').toLowerCase();
      return status === 'running' || status === 'queued' || status === 'pending' || status === 'processing'
        ? 6000
        : false;
    },
  });

  const advanceMutation = useMutation({
    mutationFn: async () => {
      try {
        return await advanceVideoJob(jobId);
      } catch (err) {
        // 后端还没实现 advance 路由时退回 GET 详情，至少能把状态刷新出来。
        if (err instanceof ApiError && err.status === 404) return fetchVideoJob(jobId);
        throw err;
      }
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['video-job', jobId] });
      void queryClient.invalidateQueries({ queryKey: ['video-jobs'] });
    },
  });

  const scenesQuery = useQuery({
    queryKey: ['video-job', jobId, 'scenes'],
    queryFn: () => fetchVideoJobScenes(jobId),
    enabled: expanded,
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      const busy = items.some((item) =>
        ['running', 'queued', 'pending', 'processing'].includes(item.status.toLowerCase()),
      );
      return busy ? 6000 : false;
    },
  });

  const detail: VideoJobDetail | null = jobQuery.data ?? null;
  // 列表接口就带状态，展开镜头之前也能看到进度。
  const status = detail?.status ?? job.status;
  const model = detail?.model ?? job.model;
  const resolution = detail?.resolution ?? job.resolution;
  const ratio = detail?.ratio ?? job.ratio;
  const scriptId = detail?.script_id ?? job.script_id;
  const updatedAt = detail?.updated_at ?? job.updated_at;
  const running = ['running', 'queued', 'pending', 'processing'].includes(status.toLowerCase());
  const outputUrl = resolveMediaUrl(detail?.output_path ?? job.output_path);
  const scenes = scenesQuery.data?.items ?? detail?.scene_status ?? [];

  return (
    <article className="rounded-xl border border-ink-700/70 bg-ink-900/60 p-3">
      <header className="flex flex-wrap items-center gap-2">
        <Badge tone={toneOf(status)}>{labelOf(status)}</Badge>
        <span className="text-xs font-medium text-slate-200">任务 #{job.id}</span>
        <Badge tone="neutral">{model}</Badge>
        <Badge tone="neutral">{resolution}</Badge>
        <Badge tone="neutral">{ratio}</Badge>
        <span className="text-[11px] text-slate-500">
          脚本 #{scriptId} · 更新于 {formatRelative(updatedAt)}
        </span>
        <div className="ml-auto flex items-center gap-1.5">
          <Button
            size="xs"
            onClick={() => setExpanded((prev) => !prev)}
            loading={jobQuery.isFetching}
          >
            {expanded ? '收起' : '看镜头'}
          </Button>
          <Button
            size="xs"
            variant="primary"
            loading={advanceMutation.isPending}
            onClick={() => advanceMutation.mutate()}
          >
            <IconRefresh className="h-3.5 w-3.5" />
            刷新状态
          </Button>
        </div>
      </header>

      {detail?.error || job.error ? (
        <p className="mt-2 rounded-md border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-200">
          {detail?.error || job.error}
        </p>
      ) : null}

      {advanceMutation.isError ? (
        <p className="mt-2 text-[11px] text-rose-300">
          刷新失败：{(advanceMutation.error as Error).message}
        </p>
      ) : null}

      {outputUrl ? (
        <video
          controls
          preload="none"
          className="mt-3 max-h-[420px] w-full rounded-lg border border-ink-700 bg-black"
          src={outputUrl}
        />
      ) : null}

      {expanded ? (
        <div className="mt-3">
          {scenesQuery.isPending ? (
            <LoadingBlock label="正在加载镜头状态…" />
          ) : scenesQuery.isError ? (
            <ErrorState
              title="镜头状态加载失败"
              message={(scenesQuery.error as Error).message}
              onRetry={() => void scenesQuery.refetch()}
            />
          ) : scenes.length === 0 ? (
            <p className="text-xs text-slate-400">这个任务还没有镜头状态记录。</p>
          ) : (
            <ul className="space-y-2">
              {scenes.map((scene, index) => (
                <SceneStatusRow key={scene.index ?? index} scene={scene} />
              ))}
            </ul>
          )}
          {running ? (
            <p className="mt-2 text-[11px] text-accent-300">渲染进行中，每 6 秒自动刷新一次。</p>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}

export default function VideosPage() {
  const queryClient = useQueryClient();
  const [scriptId, setScriptId] = useState<number | null>(null);
  const [model, setModel] = useState('MiniMax-H3');
  const [resolution, setResolution] = useState('768P');
  const [ratio, setRatio] = useState('9:16');

  const scriptsQuery = useQuery({
    queryKey: ['scripts'],
    queryFn: () => listScripts(),
  });

  const scripts = scriptsQuery.data?.items ?? [];

  useEffect(() => {
    if (scriptId === null && scripts.length > 0) setScriptId(scripts[0].id);
  }, [scripts, scriptId]);

  const jobsQuery = useQuery({
    queryKey: ['video-jobs', { script_id: scriptId }],
    queryFn: () => listVideoJobs({ script_id: scriptId ?? undefined }),
    enabled: scriptId !== null,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createVideoJob({
        script_id: scriptId as number,
        model,
        resolution,
        ratio,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['video-jobs'] });
    },
  });

  const jobs = jobsQuery.data?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <Panel>
        <PanelHeader
          title="视频渲染"
          description="逐镜调用 MiniMax H3 出片，这里发起任务并跟踪每个镜头的进度。"
        />
        <div className="grid grid-cols-1 gap-3 p-4 md:grid-cols-2 xl:grid-cols-4">
          <Field label="脚本">
            <Select
              value={scriptId ?? ''}
              onChange={(event) => setScriptId(Number(event.target.value) || null)}
            >
              {scripts.length === 0 ? <option value="">还没有脚本</option> : null}
              {scripts.map((script) => (
                <option key={script.id} value={script.id}>
                  #{script.id} {script.title}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="模型">
            <Select
              value={model}
              onChange={(event) => {
                const next = event.target.value;
                const spec = modelSpec(next);
                setModel(next);
                setResolution(spec.resolutions[0]);
                setRatio(spec.ratios[0] ?? '9:16');
              }}
            >
              {MODEL_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="分辨率">
            <Select value={resolution} onChange={(event) => setResolution(event.target.value)}>
              {modelSpec(model).resolutions.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="画幅">
            <Select
              value={ratio}
              disabled={modelSpec(model).ratios.length === 0}
              onChange={(event) => setRatio(event.target.value)}
            >
              {(modelSpec(model).ratios.length === 0 ? ['9:16'] : modelSpec(model).ratios).map(
                (option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ),
              )}
            </Select>
          </Field>
        </div>
        <div className="flex flex-wrap items-center gap-3 border-t border-ink-700/70 px-4 py-3">
          <Button
            variant="primary"
            loading={createMutation.isPending}
            disabled={scriptId === null}
            onClick={() => createMutation.mutate()}
          >
            <IconPlay className="h-3.5 w-3.5" />
            创建渲染任务
          </Button>
          {createMutation.isError ? (
            <span className="text-xs text-rose-300">
              创建失败：{(createMutation.error as Error).message}
            </span>
          ) : null}
          {createMutation.isSuccess ? (
            <span className="text-xs text-emerald-300">
              任务已创建：#{createMutation.data.id}
            </span>
          ) : null}
          <span className="text-xs text-slate-500">默认 MiniMax-H3 / 768P / 9:16</span>
        </div>
      </Panel>

      <Panel>
        <PanelHeader
          title="渲染任务"
          description={scriptId ? '当前脚本下的所有任务' : '先选一个脚本'}
          actions={
            <Button size="sm" onClick={() => void jobsQuery.refetch()}>
              刷新
            </Button>
          }
        />

        <div className="p-4">
          {scriptId === null ? (
            <EmptyState
              title="还没有可选的脚本"
              description="先去「脚本」页生成一份带分镜的脚本，再回来创建渲染任务。"
            />
          ) : jobsQuery.isPending ? (
            <LoadingBlock label="正在加载任务…" />
          ) : jobsQuery.isError ? (
            <ErrorState
              title="任务加载失败"
              message={(jobsQuery.error as Error).message}
              onRetry={() => void jobsQuery.refetch()}
            />
          ) : jobs.length === 0 ? (
            <EmptyState
              title="这个脚本还没有渲染任务"
              description="用上方的「创建渲染任务」发起一次出片，任务会按镜头逐个推进。"
            />
          ) : (
            <div className={cx('flex flex-col gap-3')}>
              {jobs.map((job) => (
                <JobCard key={job.id} job={job} />
              ))}
            </div>
          )}
        </div>
      </Panel>
    </div>
  );
}
