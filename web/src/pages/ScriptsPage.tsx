import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { fetchScript, listScripts, updateScript } from '../api';
import {
  IconArrowDown,
  IconArrowUp,
  IconCheck,
  IconPlus,
  IconTrash,
} from '../components/icons';
import { StyleProfilePanel } from '../components/StyleProfilePanel';
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Field,
  LoadingBlock,
  Panel,
  PanelHeader,
  TextArea,
  TextInput,
  cx,
} from '../components/ui';
import { formatRelative, formatSeconds } from '../lib/format';
import type { Scene, ScriptDetail } from '../types';

interface ScriptDraft {
  title: string;
  body: string;
  tags: string[];
  cover_title: string;
  cover_subtitle: string;
  cover_prompt: string;
  scenes: Scene[];
}

const MIN_SCENE_DURATION = 4;
const MAX_SCENE_DURATION = 15;

function toDraft(detail: ScriptDetail): ScriptDraft {
  return {
    title: detail.title,
    body: detail.body,
    tags: [...detail.tags],
    cover_title: detail.cover_title,
    cover_subtitle: detail.cover_subtitle,
    cover_prompt: detail.cover_prompt,
    scenes: detail.scenes.map((scene) => ({ ...scene })),
  };
}

function renumber(scenes: Scene[]): Scene[] {
  return scenes.map((scene, position) => ({ ...scene, index: position + 1 }));
}

function sumDuration(scenes: Scene[]): number {
  return scenes.reduce((acc, scene) => acc + (Number(scene.duration) || 0), 0);
}

function SceneEditor({
  scene,
  position,
  total,
  onChange,
  onMove,
  onRemove,
}: {
  scene: Scene;
  position: number;
  total: number;
  onChange: (next: Scene) => void;
  onMove: (direction: -1 | 1) => void;
  onRemove: () => void;
}) {
  const durationValid = scene.duration >= MIN_SCENE_DURATION && scene.duration <= MAX_SCENE_DURATION;

  const update = (patch: Partial<Scene>) => onChange({ ...scene, ...patch });

  return (
    <article className="rounded-xl border border-ink-700/80 bg-ink-850/60 p-3">
      <header className="flex flex-wrap items-center gap-2">
        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-accent-500/15 text-[11px] font-semibold text-accent-300">
          {position + 1}
        </span>
        <div className="flex items-center gap-1.5">
          <label htmlFor={'duration-' + scene.index} className="text-[11px] text-slate-500">
            时长
          </label>
          <TextInput
            id={'duration-' + scene.index}
            type="number"
            min={MIN_SCENE_DURATION}
            max={MAX_SCENE_DURATION}
            className="w-[68px] px-2 py-1 text-xs"
            value={scene.duration}
            onChange={(event) => {
              const next = Number(event.target.value);
              update({
                duration: Number.isFinite(next)
                  ? Math.min(MAX_SCENE_DURATION, Math.max(MIN_SCENE_DURATION, Math.round(next)))
                  : MIN_SCENE_DURATION,
              });
            }}
          />
          <span className="text-[11px] text-slate-500">秒</span>
        </div>
        {!durationValid ? (
          <Badge tone="danger">
            镜头时长需在 {MIN_SCENE_DURATION} - {MAX_SCENE_DURATION} 秒
          </Badge>
        ) : null}
        <div className="ml-auto flex items-center gap-1">
          <Button
            size="xs"
            variant="ghost"
            disabled={position === 0}
            onClick={() => onMove(-1)}
            title="上移"
          >
            <IconArrowUp className="h-3.5 w-3.5" />
          </Button>
          <Button
            size="xs"
            variant="ghost"
            disabled={position === total - 1}
            onClick={() => onMove(1)}
            title="下移"
          >
            <IconArrowDown className="h-3.5 w-3.5" />
          </Button>
          <Button size="xs" variant="danger" onClick={onRemove} title="删除分镜">
            <IconTrash className="h-3.5 w-3.5" />
          </Button>
        </div>
      </header>

      <div className="mt-2.5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-400">
            旁白 / 口播台词
          </label>
          <TextArea
            paper
            rows={2}
            value={scene.narration}
            placeholder="这一镜要说的话（会写进 H3 的对白段）"
            onChange={(event) => update({ narration: event.target.value })}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-400">
            屏幕文字
          </label>
          <TextArea
            paper
            rows={2}
            value={scene.on_screen_text}
            placeholder="字幕 / 贴纸文字"
            onChange={(event) => update({ on_screen_text: event.target.value })}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-400">
            环境音
          </label>
          <TextArea
            paper
            rows={2}
            value={scene.ambience}
            placeholder="环境音描述"
            onChange={(event) => update({ ambience: event.target.value })}
          />
        </div>
        <div className="sm:col-span-2">
          <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-400">
            画面描述
          </label>
          <TextArea
            paper
            rows={3}
            value={scene.visual_prompt}
            placeholder="主体 + 场景 + 风格 + 构图 + 运镜 + 动作"
            onChange={(event) => update({ visual_prompt: event.target.value })}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-400">
            音效
          </label>
          <TextArea
            paper
            rows={2}
            value={scene.sfx}
            placeholder="音效描述"
            onChange={(event) => update({ sfx: event.target.value })}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-400">
            连续性锚点
          </label>
          <TextArea
            paper
            rows={2}
            value={scene.continuity}
            placeholder="角色 / 服装 / 道具保持一致"
            onChange={(event) => update({ continuity: event.target.value })}
          />
        </div>
        <div className="sm:col-span-2">
          <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-400">
            剪辑备注
          </label>
          <TextArea
            paper
            rows={2}
            value={scene.b_roll_note}
            placeholder="这一镜在成片里的作用"
            onChange={(event) => update({ b_roll_note: event.target.value })}
          />
        </div>
      </div>
    </article>
  );
}

export default function ScriptsPage() {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedId = Number(searchParams.get('script')) || null;

  const [draft, setDraft] = useState<ScriptDraft | null>(null);
  const [tagInput, setTagInput] = useState('');

  const scriptsQuery = useQuery({
    queryKey: ['scripts'],
    queryFn: () => listScripts(),
  });

  const scripts = scriptsQuery.data?.items ?? [];
  const activeId = selectedId ?? scripts[0]?.id ?? null;

  const detailQuery = useQuery({
    queryKey: ['script', activeId],
    queryFn: () => fetchScript(activeId as number),
    enabled: activeId !== null,
  });

  const detail = detailQuery.data ?? null;
  const draftKey = detail ? String(detail.id) + ':' + detail.updated_at : null;

  useEffect(() => {
    setDraft(detail ? toDraft(detail) : null);
  }, [draftKey]);

  const saveMutation = useMutation({
    mutationFn: (payload: ScriptDraft) =>
      updateScript(payload === null ? 0 : (detail?.id ?? 0), {
        title: payload.title,
        body: payload.body,
        tags: payload.tags,
        cover_title: payload.cover_title,
        cover_subtitle: payload.cover_subtitle,
        cover_prompt: payload.cover_prompt,
        scenes: payload.scenes,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['script', activeId] });
      void queryClient.invalidateQueries({ queryKey: ['scripts'] });
    },
  });

  const totalDuration = useMemo(
    () => (draft ? sumDuration(draft.scenes) : 0),
    [draft],
  );
  const targetDuration = detail?.target_duration ?? 0;
  const deviation = totalDuration - targetDuration;
  const tolerance = Math.max(5, Math.round(targetDuration * 0.1));
  const durationState: 'ok' | 'short' | 'long' =
    !targetDuration || Math.abs(deviation) <= tolerance
      ? 'ok'
      : deviation < 0
        ? 'short'
        : 'long';

  const dirty = useMemo(() => {
    if (!draft || !detail) return false;
    const original = toDraft(detail);
    return JSON.stringify(original) !== JSON.stringify(draft);
  }, [draft, detail]);

  const updateScene = (index: number, next: Scene) => {
    setDraft((prev) => {
      if (!prev) return prev;
      const scenes = [...prev.scenes];
      scenes[index] = next;
      return { ...prev, scenes };
    });
  };

  const moveScene = (index: number, direction: -1 | 1) => {
    setDraft((prev) => {
      if (!prev) return prev;
      const target = index + direction;
      if (target < 0 || target >= prev.scenes.length) return prev;
      const scenes = [...prev.scenes];
      const [item] = scenes.splice(index, 1);
      scenes.splice(target, 0, item);
      return { ...prev, scenes: renumber(scenes) };
    });
  };

  const removeScene = (index: number) => {
    setDraft((prev) => {
      if (!prev) return prev;
      const scenes = prev.scenes.filter((_, position) => position !== index);
      return { ...prev, scenes: renumber(scenes) };
    });
  };

  const addScene = () => {
    setDraft((prev) => {
      if (!prev) return prev;
      const scenes = [
        ...prev.scenes,
        {
          index: prev.scenes.length + 1,
          duration: 8,
          narration: '',
          on_screen_text: '',
          visual_prompt: '',
          ambience: '',
          sfx: '',
          continuity: '',
          b_roll_note: '',
        },
      ];
      return { ...prev, scenes: renumber(scenes) };
    });
  };

  const addTag = () => {
    const value = tagInput.trim();
    if (!value) return;
    setDraft((prev) => {
      if (!prev) return prev;
      if (prev.tags.includes(value)) return prev;
      return { ...prev, tags: [...prev.tags, value] };
    });
    setTagInput('');
  };

  return (
    <div className="flex flex-col gap-4">
      {/* 脚本列表：横向滚动，窄屏也不会把布局挤乱 */}
      <Panel>
        <PanelHeader
          title="脚本与分镜"
          description="左边写正文，右边排分镜，右侧是当前风格的写作规范。"
          actions={
            <Button size="sm" onClick={() => void scriptsQuery.refetch()}>
              刷新列表
            </Button>
          }
        />
        {scriptsQuery.isPending ? (
          <LoadingBlock label="正在加载脚本…" />
        ) : scriptsQuery.isError ? (
          <div className="p-4">
            <ErrorState
              title="脚本列表加载失败"
              message={(scriptsQuery.error as Error).message}
              onRetry={() => void scriptsQuery.refetch()}
            />
          </div>
        ) : scripts.length === 0 ? (
          <div className="p-4">
            <EmptyState
              title="还没有脚本"
              description="先到「选题」页给一个选题生成脚本，或者直接让后端预置一份。"
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <ul className="flex min-w-max gap-2 p-3">
              {scripts.map((script) => {
                const isActive = script.id === activeId;
                return (
                  <li key={script.id}>
                    <button
                      type="button"
                      onClick={() => setSearchParams({ script: String(script.id) })}
                      className={cx(
                        'w-[260px] rounded-xl border p-3 text-left transition-colors',
                        isActive
                          ? 'border-accent-400/60 bg-accent-500/10'
                          : 'border-ink-700 bg-ink-900/60 hover:border-ink-600',
                      )}
                    >
                      <p className="truncate text-xs font-medium text-slate-100">{script.title}</p>
                      <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                        <Badge tone="neutral">#{script.id}</Badge>
                        <Badge tone="info">{script.status}</Badge>
                        <span>{script.scenes.length} 镜</span>
                        <span>·</span>
                        <span>{sumDuration(script.scenes)}s / {script.target_duration}s</span>
                      </p>
                      <p className="mt-1.5 text-[11px] text-slate-500">
                        更新于 {formatRelative(script.updated_at)}
                      </p>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </Panel>

      {activeId === null ? null : detailQuery.isPending ? (
        <Panel>
          <LoadingBlock label="正在加载脚本详情…" />
        </Panel>
      ) : detailQuery.isError ? (
        <Panel>
          <div className="p-4">
            <ErrorState
              title="脚本详情加载失败"
              message={(detailQuery.error as Error).message}
              onRetry={() => void detailQuery.refetch()}
            />
          </div>
        </Panel>
      ) : draft && detail ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)_320px]">
          {/* 左：正文编辑 */}
          <Panel className="flex flex-col self-start">
            <PanelHeader
              title="正文"
              description={detail.topic ? '关联选题：' + detail.topic.title : '脚本正文与标签'}
              actions={
                <div className="flex items-center gap-2">
                  {dirty ? <Badge tone="warn">未保存</Badge> : null}
                  <Button
                    size="sm"
                    variant="primary"
                    loading={saveMutation.isPending}
                    disabled={!dirty}
                    onClick={() => saveMutation.mutate(draft)}
                  >
                    <IconCheck className="h-3.5 w-3.5" />
                    保存
                  </Button>
                </div>
              }
            />
            <div className="flex flex-1 flex-col gap-3 p-4">
              <Field label="标题" hint="前 10 个字要含核心关键词">
                <TextInput
                  value={draft.title}
                  onChange={(event) => setDraft((prev) => (prev ? { ...prev, title: event.target.value } : prev))}
                />
              </Field>

              <Field
                label="正文"
                hint={
                  draft.body.length > 400
                    ? '当前 ' + draft.body.length + ' 字，偏长了，建议压到 300 字以内'
                    : '当前 ' + draft.body.length + ' 字，建议 150 - 300 字'
                }
              >
                <TextArea
                  paper
                  rows={14}
                  value={draft.body}
                  onChange={(event) => setDraft((prev) => (prev ? { ...prev, body: event.target.value } : prev))}
                />
              </Field>

              <div>
                <p className="label-dark">标签（3+5+2）</p>
                <div className="flex flex-wrap gap-1.5">
                  {draft.tags.map((tag) => (
                    <span
                      key={tag}
                      className="inline-flex items-center gap-1 rounded-full border border-ink-600 bg-ink-800 px-2 py-0.5 text-[11px] text-slate-200"
                    >
                      {tag}
                      <button
                        type="button"
                        aria-label={'删除标签 ' + tag}
                        onClick={() =>
                          setDraft((prev) =>
                            prev ? { ...prev, tags: prev.tags.filter((item) => item !== tag) } : prev,
                          )
                        }
                        className="text-slate-500 transition-colors hover:text-rose-300"
                      >
                        ×
                      </button>
                    </span>
                  ))}
                  {draft.tags.length === 0 ? (
                    <span className="text-xs text-slate-500">还没有标签</span>
                  ) : null}
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <TextInput
                    value={tagInput}
                    placeholder="新增标签后回车"
                    onChange={(event) => setTagInput(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter') {
                        event.preventDefault();
                        addTag();
                      }
                    }}
                  />
                  <Button size="sm" onClick={addTag}>
                    添加
                  </Button>
                </div>
              </div>

              <details className="rounded-lg border border-ink-700/70 bg-ink-850/50 p-3">
                <summary className="cursor-pointer text-xs font-medium text-slate-300">
                  封面设定（cover_title / cover_subtitle / cover_prompt）
                </summary>
                <div className="mt-3 space-y-2.5">
                  <TextInput
                    value={draft.cover_title}
                    placeholder="封面主标题"
                    onChange={(event) =>
                      setDraft((prev) => (prev ? { ...prev, cover_title: event.target.value } : prev))
                    }
                  />
                  <TextInput
                    value={draft.cover_subtitle}
                    placeholder="封面副标题"
                    onChange={(event) =>
                      setDraft((prev) => (prev ? { ...prev, cover_subtitle: event.target.value } : prev))
                    }
                  />
                  <TextArea
                    paper
                    rows={3}
                    value={draft.cover_prompt}
                    placeholder="封面画面提示词"
                    onChange={(event) =>
                      setDraft((prev) => (prev ? { ...prev, cover_prompt: event.target.value } : prev))
                    }
                  />
                </div>
              </details>

              {saveMutation.isError ? (
                <p className="text-xs text-rose-300">
                  保存失败：{(saveMutation.error as Error).message}
                </p>
              ) : null}
              {saveMutation.isSuccess && !dirty ? (
                <p className="text-xs text-emerald-300">已保存</p>
              ) : null}
            </div>
          </Panel>

          {/* 中：分镜时间轴 */}
          <Panel className="flex flex-col">
            <PanelHeader
              title="分镜时间轴"
              description={'镜头按顺序播放，' + draft.scenes.length + ' 个镜头'}
              actions={
                <div className="flex items-center gap-2">
                  <Badge
                    tone={durationState === 'ok' ? 'success' : durationState === 'short' ? 'warn' : 'danger'}
                  >
                    总时长 {formatSeconds(totalDuration)} / 目标 {targetDuration}s
                  </Badge>
                  <Button size="sm" onClick={addScene}>
                    <IconPlus className="h-3.5 w-3.5" />
                    加一镜
                  </Button>
                </div>
              }
            />

            <div className="border-b border-ink-700/70 px-4 py-2.5">
              {durationState === 'ok' ? (
                <p className="text-xs text-emerald-300">
                  时长在目标范围内（偏差 {deviation >= 0 ? '+' : ''}
                  {deviation}s，容差 ±{tolerance}s）。
                </p>
              ) : (
                <p className="text-xs text-amber-300">
                  总时长比目标{durationState === 'short' ? '短' : '长'} {Math.abs(deviation)}s
                  （偏差超过 ±{tolerance}s），{durationState === 'short' ? '可以加长镜头或加一镜' : '建议压缩镜头时长'}
                  。
                </p>
              )}
            </div>

            <div className="flex-1 space-y-3 overflow-y-auto p-4">
              {draft.scenes.length === 0 ? (
                <EmptyState
                  title="还没有分镜"
                  description="点右上角「加一镜」，或者回到选题页重新生成一份带分镜的脚本。"
                />
              ) : (
                draft.scenes.map((scene, position) => (
                  <SceneEditor
                    key={scene.index}
                    scene={scene}
                    position={position}
                    total={draft.scenes.length}
                    onChange={(next) => updateScene(position, next)}
                    onMove={(direction) => moveScene(position, direction)}
                    onRemove={() => removeScene(position)}
                  />
                ))
              )}
            </div>
          </Panel>

          {/* 右：风格参考 */}
          <Panel className="self-start lg:col-span-2 xl:sticky xl:top-[104px] xl:col-span-1 xl:max-h-[calc(100vh-124px)] xl:overflow-y-auto">
            <PanelHeader title="风格参考" description={detail.style_profile_id} />
            <div className="p-4">
              <StyleProfilePanel profileId={detail.style_profile_id} />
            </div>
          </Panel>
        </div>
      ) : null}
    </div>
  );
}
