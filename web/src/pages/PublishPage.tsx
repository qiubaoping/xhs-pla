import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';

import { createPackage, downloadPackage, listPackages, listScripts } from '../api';
import { IconCopy, IconDownload, IconPackage } from '../components/icons';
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
import { copyText } from '../lib/clipboard';
import { formatRelative, resolveMediaUrl } from '../lib/format';

export default function PublishPage() {
  const queryClient = useQueryClient();
  const [scriptId, setScriptId] = useState<number | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [copied, setCopied] = useState<'tags' | 'body' | null>(null);
  const [videoBroken, setVideoBroken] = useState(false);
  const [coverBroken, setCoverBroken] = useState(false);

  const scriptsQuery = useQuery({
    queryKey: ['scripts'],
    queryFn: () => listScripts(),
  });
  const scripts = scriptsQuery.data?.items ?? [];

  const packagesQuery = useQuery({
    queryKey: ['packages'],
    queryFn: () => listPackages(),
  });
  const packages = packagesQuery.data?.items ?? [];

  useEffect(() => {
    if (scriptId === null && scripts.length > 0) setScriptId(scripts[0].id);
  }, [scripts, scriptId]);

  useEffect(() => {
    if (selectedId === null && packages.length > 0) setSelectedId(packages[0].id);
  }, [packages, selectedId]);

  const createMutation = useMutation({
    mutationFn: () => createPackage({ script_id: scriptId as number }),
    onSuccess: (created) => {
      setSelectedId(created.id);
      void queryClient.invalidateQueries({ queryKey: ['packages'] });
    },
  });

  const exportMutation = useMutation({
    mutationFn: () => downloadPackage(selectedId as number),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['packages'] });
    },
  });

  // 契约里没有单个出片包的详情接口，列表数据已经够用（PackageRead 字段齐全）。
  const detail = packages.find((item) => item.id === selectedId) ?? null;
  const videoUrl = resolveMediaUrl(detail?.video_path);
  const coverUrl = resolveMediaUrl(detail?.cover_path);
  const tagText = (detail?.tags ?? []).map((tag) => '#' + tag).join(' ');

  const handleCopy = async (kind: 'tags' | 'body', text: string) => {
    const ok = await copyText(text);
    setCopied(ok ? kind : null);
    if (ok) {
      window.setTimeout(() => setCopied(null), 2000);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
      <Panel className="lg:max-h-[calc(100vh-220px)] lg:overflow-y-auto">
        <PanelHeader
          title="出片包"
          description="打包好的成片素材，人工上传小红书。"
          actions={
            <Button size="sm" onClick={() => void packagesQuery.refetch()}>
              刷新
            </Button>
          }
        />

        <div className="border-b border-ink-700/70 p-3">
          <Field label="从脚本生成">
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
          <Button
            className="mt-2 w-full"
            variant="primary"
            size="sm"
            loading={createMutation.isPending}
            disabled={scriptId === null}
            onClick={() => createMutation.mutate()}
          >
            <IconPackage className="h-3.5 w-3.5" />
            生成出片包
          </Button>
          {createMutation.isError ? (
            <p className="mt-2 text-[11px] text-rose-300">
              生成失败：{(createMutation.error as Error).message}
            </p>
          ) : null}
        </div>

        {packagesQuery.isPending ? (
          <LoadingBlock label="正在加载出片包…" />
        ) : packagesQuery.isError ? (
          <div className="p-3">
            <ErrorState
              title="出片包加载失败"
              message={(packagesQuery.error as Error).message}
              onRetry={() => void packagesQuery.refetch()}
            />
          </div>
        ) : packages.length === 0 ? (
          <div className="p-3">
            <EmptyState
              title="还没有出片包"
              description="选一个已经渲染完成的脚本，生成可导出的成片包。"
            />
          </div>
        ) : (
          <ul className="p-2">
            {packages.map((pkg) => (
              <li key={pkg.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(pkg.id)}
                  className={cx(
                    'mb-1 w-full rounded-lg border p-2.5 text-left transition-colors',
                    selectedId === pkg.id
                      ? 'border-accent-400/60 bg-accent-500/10'
                      : 'border-ink-700 bg-ink-900/50 hover:border-ink-600',
                  )}
                >
                  <p className="truncate text-xs font-medium text-slate-100">
                    {pkg.title || '（无标题）'}
                  </p>
                  <p className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                    <Badge tone="neutral">#{pkg.id}</Badge>
                    <Badge tone="info">脚本 #{pkg.script_id}</Badge>
                    <Badge tone={pkg.status === 'ready' ? 'success' : 'neutral'}>{pkg.status}</Badge>
                  </p>
                  <p className="mt-1 text-[11px] text-slate-500">
                    {formatRelative(pkg.created_at)}
                  </p>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Panel>

      <Panel>
        <PanelHeader
          title="出片包详情"
          description={detail ? '来自脚本 #' + detail.script_id : '选择左侧的一个出片包'}
          actions={
            detail ? (
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant="primary"
                  loading={exportMutation.isPending}
                  onClick={() => exportMutation.mutate()}
                >
                  <IconDownload className="h-3.5 w-3.5" />
                  导出 zip
                </Button>
              </div>
            ) : null
          }
        />

        <div className="p-4">
          {selectedId === null ? (
            <EmptyState
              title="还没有选中出片包"
              description="从左边选一个出片包，或者用上方的「生成出片包」新建一个。"
            />
          ) : detail ? (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)]">
              <div className="space-y-3">
                <div className="rounded-xl border border-ink-700/70 bg-ink-850/50 p-3">
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    视频
                  </p>
                  {videoUrl && !videoBroken ? (
                    <video
                      controls
                      preload="none"
                      className="w-full rounded-lg border border-ink-700 bg-black"
                      src={videoUrl}
                      onError={() => setVideoBroken(true)}
                    />
                  ) : (
                    <p className="break-all text-[11px] text-slate-500">
                      {detail.video_path || '（没有视频文件）'}
                      {videoBroken ? '（文件无法加载）' : ''}
                    </p>
                  )}
                </div>
                <div className="rounded-xl border border-ink-700/70 bg-ink-850/50 p-3">
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    封面
                  </p>
                  {coverUrl && !coverBroken ? (
                    <img
                      src={coverUrl}
                      alt="封面"
                      className="w-full rounded-lg border border-ink-700 bg-black"
                      onError={() => setCoverBroken(true)}
                    />
                  ) : (
                    <p className="break-all text-[11px] text-slate-500">
                      {detail.cover_path || '（没有封面）'}
                      {coverBroken ? '（文件无法加载）' : ''}
                    </p>
                  )}
                </div>
              </div>

              <div className="space-y-3">
                <div>
                  <p className="label-dark">标题</p>
                  <div className="paper p-3 text-sm font-medium leading-snug">{detail.title || '（无标题）'}</div>
                </div>

                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <p className="label-dark mb-0">正文</p>
                    <Button
                      size="xs"
                      variant="ghost"
                      onClick={() => void handleCopy('body', detail.body)}
                    >
                      <IconCopy className="h-3.5 w-3.5" />
                      {copied === 'body' ? '已复制' : '复制正文'}
                    </Button>
                  </div>
                  <div className="paper whitespace-pre-wrap p-3 text-sm leading-relaxed">
                    {detail.body || '（空）'}
                  </div>
                </div>

                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <p className="label-dark mb-0">标签</p>
                    <Button
                      size="xs"
                      variant="ghost"
                      onClick={() => void handleCopy('tags', tagText)}
                      disabled={!tagText}
                    >
                      <IconCopy className="h-3.5 w-3.5" />
                      {copied === 'tags' ? '已复制' : '复制标签'}
                    </Button>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {(detail.tags ?? []).map((tag) => (
                      <Badge key={tag} tone="violet">
                        #{tag}
                      </Badge>
                    ))}
                    {(detail.tags ?? []).length === 0 ? (
                      <span className="text-xs text-slate-500">（没有标签）</span>
                    ) : null}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <div>
                    <p className="label-dark">建议发布时间</p>
                    <div className="paper p-2.5 text-xs">{detail.scheduled_at || '（未定）'}</div>
                  </div>
                  <div>
                    <p className="label-dark">状态</p>
                    <div className="paper p-2.5 text-xs">{detail.status || '（未知）'}</div>
                  </div>
                </div>

                <div>
                  <p className="label-dark">建议发布时段</p>
                  <ul className="space-y-1">
                    {(detail.best_time_slots ?? []).map((slot) => (
                      <li key={slot} className="paper p-2 text-xs leading-relaxed">
                        {slot}
                      </li>
                    ))}
                    {(detail.best_time_slots ?? []).length === 0 ? (
                      <li className="text-xs text-slate-500">（没有建议时段）</li>
                    ) : null}
                  </ul>
                </div>

                {exportMutation.isError ? (
                  <p className="text-xs text-rose-300">
                    导出失败：{(exportMutation.error as Error).message}
                  </p>
                ) : null}
                {exportMutation.isSuccess ? (
                  <p className="text-xs text-emerald-300">zip 已开始下载</p>
                ) : null}
              </div>
            </div>
          ) : null}
        </div>
      </Panel>
    </div>
  );
}
