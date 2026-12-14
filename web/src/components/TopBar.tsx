import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { NavLink } from 'react-router-dom';

import { fetchHealth, fetchStyleProfiles, refreshHotspots } from '../api';
import { usePipelineCounts, type PipelineStepKey } from '../hooks/usePipeline';
import { useStyleProfile } from '../state/StyleContext';
import {
  IconFlame,
  IconPackage,
  IconRefresh,
  IconScript,
  IconTarget,
  IconVideo,
} from './icons';
import { Badge, Button, cx, Select } from './ui';

const STEP_ICONS: Record<PipelineStepKey, ReactNode> = {
  hotspots: <IconFlame className="h-3.5 w-3.5" />,
  topics: <IconTarget className="h-3.5 w-3.5" />,
  scripts: <IconScript className="h-3.5 w-3.5" />,
  videos: <IconVideo className="h-3.5 w-3.5" />,
  publish: <IconPackage className="h-3.5 w-3.5" />,
};

const STEP_PATHS: Record<PipelineStepKey, string> = {
  hotspots: '/hotspots',
  topics: '/topics',
  scripts: '/scripts',
  videos: '/videos',
  publish: '/publish',
};

export function TopBar() {
  const queryClient = useQueryClient();
  const { styleProfileId, setStyleProfileId } = useStyleProfile();
  const [refreshDismissed, setRefreshDismissed] = useState(false);

  const health = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
    retry: false,
    refetchInterval: 30_000,
  });

  const profiles = useQuery({
    queryKey: ['style-profiles'],
    queryFn: fetchStyleProfiles,
    staleTime: 5 * 60_000,
  });

  const pipeline = usePipelineCounts();

  const refresh = useMutation({
    mutationFn: () => refreshHotspots({ lang: 'all' }),
    onSuccess: () => {
      setRefreshDismissed(false);
      void queryClient.invalidateQueries({ queryKey: ['hotspots'] });
    },
  });

  const refreshResult = refresh.data;
  const backendDown = health.isError;

  return (
    <header className="sticky top-0 z-40 border-b border-ink-700/70 bg-ink-950/95 backdrop-blur">
      <div className="mx-auto flex w-full max-w-[1680px] flex-wrap items-center gap-x-5 gap-y-3 px-3 py-3 sm:px-5">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-accent-400/40 bg-accent-500/10 text-accent-300">
            <IconFlame className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold tracking-wide text-slate-100">xhs-pla</p>
            <p className="truncate text-[11px] text-slate-500">小红书流水线工作台</p>
          </div>
        </div>

        <nav
          aria-label="流水线步骤"
          className="order-3 w-full min-w-0 overflow-x-auto pb-1 lg:order-none lg:flex-1 lg:pb-0"
        >
          <ol className="flex min-w-max items-center gap-1.5">
            {pipeline.steps.map((step, index) => (
              <li key={step.key} className="flex items-center gap-1.5">
                <NavLink
                  to={STEP_PATHS[step.key]}
                  className={({ isActive }) =>
                    cx(
                      'flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs transition-colors',
                      isActive
                        ? 'border-accent-400/60 bg-accent-500/10 text-accent-200'
                        : 'border-ink-700 bg-ink-900/60 text-slate-400 hover:border-ink-600 hover:text-slate-200',
                    )
                  }
                >
                  <span className="text-accent-400">{STEP_ICONS[step.key]}</span>
                  <span className="whitespace-nowrap">{step.label}</span>
                  <span
                    className={cx(
                      'rounded-full px-1.5 py-0.5 text-[10px] font-semibold tabular-nums',
                      step.count === null
                        ? 'bg-ink-800 text-slate-500'
                        : step.count > 0
                          ? 'bg-emerald-500/15 text-emerald-300'
                          : 'bg-ink-800 text-slate-500',
                    )}
                  >
                    {step.count === null ? '·' : step.count}
                  </span>
                </NavLink>
                {index < pipeline.steps.length - 1 ? (
                  <span aria-hidden="true" className="text-ink-700">
                    ›
                  </span>
                ) : null}
              </li>
            ))}
          </ol>
        </nav>

        <div className="ml-auto flex shrink-0 items-center gap-2">
          <div className="hidden items-center gap-2 md:flex">
            <label htmlFor="style-profile" className="text-[11px] text-slate-500">
              风格
            </label>
            <Select
              id="style-profile"
              className="w-[150px]"
              value={styleProfileId}
              onChange={(event) => setStyleProfileId(event.target.value)}
            >
              {(profiles.data ?? []).map((profile) => (
                <option key={profile.id} value={profile.id}>
                  {profile.name}
                </option>
              ))}
              {profiles.data && profiles.data.length === 0 ? (
                <option value={styleProfileId}>{styleProfileId}</option>
              ) : null}
            </Select>
          </div>

          <Button
            variant="primary"
            size="sm"
            loading={refresh.isPending}
            onClick={() => refresh.mutate()}
            title="立即从所有来源采集最新热点"
          >
            <IconRefresh className="h-3.5 w-3.5" />
            立即采集
          </Button>

          <Badge tone={backendDown ? 'danger' : 'success'}>
            {backendDown ? '后端未连接' : `后端正常 · ${health.data?.version ?? ''}`}
          </Badge>
        </div>
      </div>

      <div className="flex items-center gap-2 border-t border-ink-800 px-3 py-2 md:hidden">
        <label htmlFor="style-profile-mobile" className="shrink-0 text-[11px] text-slate-500">
          风格
        </label>
        <Select
          id="style-profile-mobile"
          className="flex-1"
          value={styleProfileId}
          onChange={(event) => setStyleProfileId(event.target.value)}
        >
          {(profiles.data ?? []).map((profile) => (
            <option key={profile.id} value={profile.id}>
              {profile.name}
            </option>
          ))}
          {profiles.data && profiles.data.length === 0 ? (
            <option value={styleProfileId}>{styleProfileId}</option>
          ) : null}
        </Select>
      </div>

      {backendDown ? (
        <div className="border-t border-rose-500/30 bg-rose-500/10">
          <div className="mx-auto flex w-full max-w-[1680px] flex-wrap items-center gap-2 px-3 py-2 text-xs text-rose-200 sm:px-5">
            <strong className="font-semibold">后端未连接</strong>
            <span className="text-rose-200/80">
              无法访问 http://127.0.0.1:8000/api，请先启动 FastAPI 服务（uvicorn app.main:app --port 8000）。
            </span>
            <Button size="xs" variant="danger" onClick={() => void health.refetch()}>
              重新检测
            </Button>
          </div>
        </div>
      ) : null}

      {refreshResult && !refreshDismissed ? (
        <div className="border-t border-ink-800 bg-ink-900/70">
          <div className="mx-auto flex w-full max-w-[1680px] flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2 text-xs text-slate-300 sm:px-5">
            <span className="text-emerald-300">采集完成</span>
            <span>
              抓取 <strong className="text-slate-100">{refreshResult.fetched}</strong> 条
            </span>
            <span>
              新增 <strong className="text-slate-100">{refreshResult.created}</strong> 条
            </span>
            <span>
              更新 <strong className="text-slate-100">{refreshResult.updated}</strong> 条
            </span>
            <span>
              耗时 <strong className="text-slate-100">{refreshResult.elapsed_seconds.toFixed(1)}s</strong>
            </span>
            {refreshResult.failed_sources.length > 0 ? (
              <span className="text-amber-300">
                失败来源：{refreshResult.failed_sources.join('、')}
              </span>
            ) : null}
            <button
              type="button"
              onClick={() => setRefreshDismissed(true)}
              className="ml-auto text-slate-500 transition-colors hover:text-slate-200"
            >
              知道了
            </button>
          </div>
        </div>
      ) : null}

      {refresh.isError ? (
        <div className="border-t border-rose-500/30 bg-rose-500/10">
          <div className="mx-auto flex w-full max-w-[1680px] items-center gap-2 px-3 py-2 text-xs text-rose-200 sm:px-5">
            <strong className="font-semibold">采集失败</strong>
            <span className="text-rose-200/80">
              {(refresh.error as Error | null)?.message ?? '未知错误'}
            </span>
          </div>
        </div>
      ) : null}
    </header>
  );
}
