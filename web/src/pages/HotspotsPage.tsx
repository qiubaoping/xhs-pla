import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { fetchHotspotStats, generateTopics, listHotspots, selectHotspot, updateHotspot } from '../api';
import { IconLink, IconSparkle } from '../components/icons';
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
  TextInput,
  cx,
} from '../components/ui';
import { formatRelative, formatScore, truncate } from '../lib/format';
import { useStyleProfile } from '../state/StyleContext';

const PAGE_SIZE = 20;

const LANG_OPTIONS = [
  { value: 'all', label: '全部语言' },
  { value: 'zh', label: '中文' },
  { value: 'en', label: '英文' },
];

const STATUS_OPTIONS = [
  { value: '', label: '全部状态' },
  { value: 'new', label: '待处理' },
  { value: 'selected', label: '已选为选题' },
  { value: 'used', label: '已使用' },
  { value: 'ignored', label: '已忽略' },
];

const STATUS_TONE: Record<string, 'neutral' | 'info' | 'success' | 'violet'> = {
  new: 'info',
  selected: 'violet',
  used: 'success',
  ignored: 'neutral',
};

const STATUS_LABEL: Record<string, string> = {
  new: '待处理',
  selected: '已选题',
  used: '已使用',
  ignored: '已忽略',
};

export default function HotspotsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { styleProfileId } = useStyleProfile();

  const [lang, setLang] = useState('all');
  const [status, setStatus] = useState('');
  const [minScore, setMinScore] = useState(0);
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(0);
  const [checked, setChecked] = useState<number[]>([]);

  const params = useMemo(
    () => ({
      lang,
      status: status || undefined,
      min_score: minScore,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [lang, status, minScore, page],
  );

  const hotspotsQuery = useQuery({
    queryKey: ['hotspots', params],
    queryFn: () => listHotspots(params),
    placeholderData: (previous) => previous,
  });

  const statsQuery = useQuery({
    queryKey: ['hotspots', { stats: true }],
    queryFn: fetchHotspotStats,
  });

  const selectMutation = useMutation({
    mutationFn: (id: number) => selectHotspot(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['hotspots'] });
      void queryClient.invalidateQueries({ queryKey: ['topics'] });
    },
  });

  const ignoreMutation = useMutation({
    mutationFn: (id: number) => updateHotspot(id, { status: 'ignored' }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['hotspots'] });
    },
  });

  const generateMutation = useMutation({
    mutationFn: (ids: number[]) =>
      generateTopics({ hotspot_ids: ids, style_profile_id: styleProfileId, count: 3 }),
    onSuccess: () => {
      setChecked([]);
      void queryClient.invalidateQueries({ queryKey: ['topics'] });
      navigate('/topics');
    },
  });

  const rows = hotspotsQuery.data?.items ?? [];
  const keyword = search.trim().toLowerCase();
  const visibleRows = keyword
    ? rows.filter((row) =>
        [row.title, row.summary, row.source_name, row.keywords.join(' ')]
          .join(' ')
          .toLowerCase()
          .includes(keyword),
      )
    : rows;

  const total = hotspotsQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const allChecked = visibleRows.length > 0 && visibleRows.every((row) => checked.includes(row.id));

  const toggleAll = () => {
    if (allChecked) {
      setChecked((prev) => prev.filter((id) => !visibleRows.some((row) => row.id === id)));
    } else {
      setChecked((prev) => Array.from(new Set([...prev, ...visibleRows.map((row) => row.id)])));
    }
  };

  const toggleOne = (id: number) => {
    setChecked((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
  };

  const mutationError = selectMutation.error ?? ignoreMutation.error ?? generateMutation.error;

  return (
    <div className="flex flex-col gap-4">
      <Panel>
        <PanelHeader
          title="热点池"
          description="从各个来源抓回来的 AI 热点，先在这里做人工筛选。"
          actions={
            statsQuery.data ? (
              <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
                <Badge tone="info">共 {statsQuery.data.total} 条</Badge>
                <Badge tone="neutral">平均热度 {formatScore(statsQuery.data.avg_heat_score)}</Badge>
                {Object.entries(statsQuery.data.by_status).map(([key, value]) => (
                  <Badge key={key} tone={STATUS_TONE[key] ?? 'neutral'}>
                    {STATUS_LABEL[key] ?? key} {value}
                  </Badge>
                ))}
              </div>
            ) : null
          }
        />

        <div className="grid grid-cols-1 gap-3 border-b border-ink-700/70 px-4 py-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="语言">
            <Select
              value={lang}
              onChange={(event) => {
                setLang(event.target.value);
                setPage(0);
              }}
            >
              {LANG_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="状态">
            <Select
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                setPage(0);
              }}
            >
              {STATUS_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="最低热度分" hint="0 - 100">
            <TextInput
              type="number"
              min={0}
              max={100}
              value={minScore}
              onChange={(event) => {
                setMinScore(Number(event.target.value) || 0);
                setPage(0);
              }}
            />
          </Field>
          <Field label="搜索" hint="在当前页结果里按标题、摘要、来源匹配">
            <TextInput
              value={search}
              placeholder="输入关键词"
              onChange={(event) => setSearch(event.target.value)}
            />
          </Field>
        </div>

        {checked.length > 0 ? (
          <div className="flex flex-wrap items-center gap-3 border-b border-accent-500/30 bg-accent-500/10 px-4 py-2.5 text-xs">
            <span className="text-accent-200">已选 {checked.length} 条</span>
            <Button
              size="xs"
              variant="primary"
              loading={generateMutation.isPending}
              onClick={() => generateMutation.mutate(checked)}
            >
              <IconSparkle className="h-3.5 w-3.5" />
              生成选题
            </Button>
            <Button size="xs" variant="ghost" onClick={() => setChecked([])}>
              取消选择
            </Button>
            <span className="text-slate-400">按当前风格「{styleProfileId}」生成选题方向</span>
          </div>
        ) : null}

        {mutationError ? (
          <div className="border-b border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">
            操作失败：{(mutationError as Error).message}
          </div>
        ) : null}

        {hotspotsQuery.isPending ? (
          <LoadingBlock label="正在加载热点…" />
        ) : hotspotsQuery.isError ? (
          <div className="p-4">
            <ErrorState
              title="热点加载失败"
              message={(hotspotsQuery.error as Error).message}
              onRetry={() => void hotspotsQuery.refetch()}
            />
          </div>
        ) : visibleRows.length === 0 ? (
          <div className="p-4">
            <EmptyState
              title={total === 0 ? '热点池还是空的' : '没有符合条件的热点'}
              description={
                total === 0
                  ? '点击右上角「立即采集」从各个来源抓一轮热点；如果后端还没启动，先把 FastAPI 服务跑起来。'
                  : '试着放宽热度分阈值、切换语言或状态筛选。'
              }
              action={
                total === 0 ? (
                  <Button size="sm" onClick={() => void hotspotsQuery.refetch()}>
                    重新加载
                  </Button>
                ) : null
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-ink-700/70 text-[11px] uppercase tracking-wide text-slate-500">
                  <th className="w-10 px-3 py-2">
                    <input
                      type="checkbox"
                      aria-label="全选本页"
                      checked={allChecked}
                      onChange={toggleAll}
                      className="h-3.5 w-3.5 accent-accent-500"
                    />
                  </th>
                  <th className="px-3 py-2 font-medium">标题</th>
                  <th className="w-20 px-3 py-2 font-medium">语言</th>
                  <th className="w-24 px-3 py-2 font-medium">热度分</th>
                  <th className="w-28 px-3 py-2 font-medium">时间</th>
                  <th className="w-24 px-3 py-2 font-medium">状态</th>
                  <th className="w-40 px-3 py-2 text-right font-medium">操作</th>
                </tr>
              </thead>
              <tbody>
                {visibleRows.map((row) => (
                  <tr
                    key={row.id}
                    className="border-b border-ink-800/70 align-top transition-colors hover:bg-ink-800/40"
                  >
                    <td className="px-3 py-3">
                      <input
                        type="checkbox"
                        aria-label={'选择 ' + row.title}
                        checked={checked.includes(row.id)}
                        onChange={() => toggleOne(row.id)}
                        className="h-3.5 w-3.5 accent-accent-500"
                      />
                    </td>
                    <td className="max-w-[460px] px-3 py-3">
                      <div className="flex items-start gap-1.5">
                        {row.url ? (
                          <a
                            href={row.url}
                            target="_blank"
                            rel="noreferrer"
                            className="mt-0.5 shrink-0 text-slate-500 transition-colors hover:text-accent-300"
                            title="打开原文"
                          >
                            <IconLink className="h-3.5 w-3.5" />
                          </a>
                        ) : null}
                        <div className="min-w-0">
                          <p className="font-medium leading-snug text-slate-100">{row.title}</p>
                          <p className="mt-1 text-xs leading-relaxed text-slate-400">
                            {truncate(row.summary || '（无摘要）', 120)}
                          </p>
                          <p className="mt-1 text-[11px] text-slate-500">
                            {row.source_name || row.source}
                            {row.author ? ' · ' + row.author : ''}
                            {row.keywords.length > 0 ? ' · ' + row.keywords.join(' / ') : ''}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3">
                      <Badge tone={row.lang === 'zh' ? 'warn' : 'info'}>
                        {row.lang === 'zh' ? '中文' : row.lang === 'en' ? '英文' : row.lang}
                      </Badge>
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex items-center gap-2">
                        <span
                          className={cx(
                            'tabular-nums',
                            row.heat_score >= 80
                              ? 'text-rose-300'
                              : row.heat_score >= 60
                                ? 'text-amber-300'
                                : 'text-slate-300',
                          )}
                        >
                          {formatScore(row.heat_score)}
                        </span>
                        <div className="h-1 w-10 overflow-hidden rounded-full bg-ink-800">
                          <div
                            className="h-full rounded-full bg-accent-500/70"
                            style={{ width: Math.min(100, row.heat_score) + '%' }}
                          />
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3 text-xs text-slate-400">
                      {formatRelative(row.published_at ?? row.fetched_at)}
                    </td>
                    <td className="px-3 py-3">
                      <Badge tone={STATUS_TONE[row.status] ?? 'neutral'}>
                        {STATUS_LABEL[row.status] ?? row.status}
                      </Badge>
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex items-center justify-end gap-1.5">
                        <Button
                          size="xs"
                          variant="primary"
                          disabled={selectMutation.isPending}
                          onClick={() => selectMutation.mutate(row.id)}
                        >
                          选为选题
                        </Button>
                        <Button
                          size="xs"
                          variant="ghost"
                          disabled={ignoreMutation.isPending || row.status === 'ignored'}
                          onClick={() => ignoreMutation.mutate(row.id)}
                        >
                          忽略
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-ink-700/70 px-4 py-2.5 text-xs text-slate-400">
          <span>
            第 {page + 1} / {totalPages} 页 · 命中 {total} 条
            {keyword ? '（搜索仅过滤当前页）' : ''}
          </span>
          <div className="flex items-center gap-2">
            <Button size="xs" disabled={page === 0} onClick={() => setPage((p) => Math.max(0, p - 1))}>
              上一页
            </Button>
            <Button size="xs" disabled={page + 1 >= totalPages} onClick={() => setPage((p) => p + 1)}>
              下一页
            </Button>
          </div>
        </div>
      </Panel>
    </div>
  );
}
