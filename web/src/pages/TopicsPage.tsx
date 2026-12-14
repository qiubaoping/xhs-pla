import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { generateScript, listTopics, updateTopic } from '../api';
import { IconSparkle } from '../components/icons';
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Field,
  LoadingBlock,
  Modal,
  Panel,
  PanelHeader,
  Select,
  TextArea,
  TextInput,
  cx,
} from '../components/ui';
import { formatRelative, formatScore } from '../lib/format';
import { useStyleProfile } from '../state/StyleContext';
import type { Topic } from '../types';

const STATUS_OPTIONS = [
  { value: '', label: '全部状态' },
  { value: 'draft', label: '草稿' },
  { value: 'approved', label: '已通过' },
  { value: 'rejected', label: '已否决' },
  { value: 'scripted', label: '已写稿' },
];

const STATUS_TONE: Record<string, 'neutral' | 'info' | 'success' | 'danger'> = {
  draft: 'neutral',
  approved: 'success',
  rejected: 'danger',
  scripted: 'info',
};

const STATUS_LABEL: Record<string, string> = {
  draft: '草稿',
  approved: '已通过',
  rejected: '已否决',
  scripted: '已写稿',
};

interface DraftState {
  title: string;
  angle: string;
  hook: string;
  why_now: string;
}

function TopicCard({ topic }: { topic: Topic }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { styleProfileId } = useStyleProfile();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<DraftState>({
    title: topic.title,
    angle: topic.angle,
    hook: topic.hook,
    why_now: topic.why_now,
  });

  useEffect(() => {
    setDraft({
      title: topic.title,
      angle: topic.angle,
      hook: topic.hook,
      why_now: topic.why_now,
    });
    setEditing(false);
  }, [topic.id, topic.updated_at, topic.title, topic.angle, topic.hook, topic.why_now]);

  const patchMutation = useMutation({
    mutationFn: (payload: Partial<DraftState> & { status?: string }) =>
      updateTopic(topic.id, payload),
    onSuccess: () => {
      setEditing(false);
      void queryClient.invalidateQueries({ queryKey: ['topics'] });
    },
  });

  const [scriptModalOpen, setScriptModalOpen] = useState(false);
  const [sceneCount, setSceneCount] = useState(5);
  const [targetDuration, setTargetDuration] = useState(45);

  const scriptMutation = useMutation({
    mutationFn: () =>
      generateScript({
        topic_id: topic.id,
        style_profile_id: styleProfileId,
        scene_count: sceneCount,
        target_duration: targetDuration,
      }),
    onSuccess: (script) => {
      setScriptModalOpen(false);
      void queryClient.invalidateQueries({ queryKey: ['scripts'] });
      navigate('/scripts?script=' + script.id);
    },
  });

  const dirty =
    draft.title !== topic.title ||
    draft.angle !== topic.angle ||
    draft.hook !== topic.hook ||
    draft.why_now !== topic.why_now;

  const saveDraft = () => {
    patchMutation.mutate({
      title: draft.title.trim() || topic.title,
      angle: draft.angle,
      hook: draft.hook,
      why_now: draft.why_now,
    });
  };

  return (
    <article className="rounded-xl border border-ink-700/70 bg-ink-900/60 p-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={STATUS_TONE[topic.status] ?? 'neutral'}>
              {STATUS_LABEL[topic.status] ?? topic.status}
            </Badge>
            <Badge tone="neutral">#{topic.id}</Badge>
            <Badge tone="warn">热度 {formatScore(topic.heat_score)}</Badge>
            <Badge tone="info">{topic.style_profile_id}</Badge>
          </div>
          {editing ? (
            <TextInput
              className="mt-2"
              value={draft.title}
              placeholder="选题标题"
              onChange={(event) => setDraft((prev) => ({ ...prev, title: event.target.value }))}
            />
          ) : (
            <h3 className="mt-2 text-base font-semibold leading-snug text-slate-100">{topic.title}</h3>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Select
            className="w-[104px]"
            value={topic.status}
            onChange={(event) => patchMutation.mutate({ status: event.target.value })}
          >
            {STATUS_OPTIONS.filter((option) => option.value !== '').map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
        </div>
      </header>

      <div className="mt-3 grid grid-cols-1 gap-2.5 md:grid-cols-3">
        {(
          [
            { key: 'angle' as const, label: '切入角度', placeholder: '这条内容打算讲哪个角度' },
            { key: 'hook' as const, label: '开头钩子', placeholder: '前 3 秒抓人的一句话' },
            { key: 'why_now' as const, label: '为什么是现在', placeholder: '时效性判断' },
          ] as const
        ).map((field) => (
          <div key={field.key}>
            <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {field.label}
            </p>
            {editing ? (
              <TextArea
                rows={3}
                value={draft[field.key]}
                placeholder={field.placeholder}
                onChange={(event) =>
                  setDraft((prev) => ({ ...prev, [field.key]: event.target.value }))
                }
              />
            ) : (
              <div className="paper min-h-[76px] p-2.5 text-xs leading-relaxed">
                {draft[field.key] || '（未填写）'}
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-slate-400">
        <span>
          目标人群：<span className="text-slate-300">{topic.audience || '（未填写）'}</span>
        </span>
        {topic.keywords.length > 0 ? (
          <span className="flex flex-wrap items-center gap-1">
            关键词：
            {topic.keywords.map((keyword) => (
              <Badge key={keyword} tone="violet">
                {keyword}
              </Badge>
            ))}
          </span>
        ) : null}
        <span className="ml-auto">更新于 {formatRelative(topic.updated_at)}</span>
      </div>

      {patchMutation.isError ? (
        <p className="mt-2 text-xs text-rose-300">
          保存失败：{(patchMutation.error as Error).message}
        </p>
      ) : null}

      <footer className="mt-3 flex flex-wrap items-center gap-2 border-t border-ink-800 pt-3">
        {editing ? (
          <>
            <Button size="sm" variant="primary" loading={patchMutation.isPending} onClick={saveDraft}>
              保存修改
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setDraft({
                  title: topic.title,
                  angle: topic.angle,
                  hook: topic.hook,
                  why_now: topic.why_now,
                });
                setEditing(false);
              }}
            >
              取消
            </Button>
          </>
        ) : (
          <Button size="sm" onClick={() => setEditing(true)}>
            编辑
          </Button>
        )}
        <Button size="sm" variant="primary" onClick={() => setScriptModalOpen(true)}>
          <IconSparkle className="h-3.5 w-3.5" />
          生成脚本
        </Button>
        {dirty && !editing ? <span className="text-[11px] text-amber-300">有未保存的修改</span> : null}
      </footer>

      <Modal
        open={scriptModalOpen}
        title="生成脚本与分镜"
        description={'基于「' + topic.title + '」生成脚本，可直接进分镜时间轴继续打磨。'}
        onClose={() => setScriptModalOpen(false)}
        footer={
          <>
            <Button size="sm" variant="ghost" onClick={() => setScriptModalOpen(false)}>
              取消
            </Button>
            <Button
              size="sm"
              variant="primary"
              loading={scriptMutation.isPending}
              onClick={() => scriptMutation.mutate()}
            >
              生成
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <Field label="分镜数量" hint="2 - 10 个镜头">
            <TextInput
              type="number"
              min={2}
              max={10}
              value={sceneCount}
              onChange={(event) => setSceneCount(Number(event.target.value) || 2)}
            />
          </Field>
          <Field label="目标时长（秒）" hint="10 - 180 秒">
            <TextInput
              type="number"
              min={10}
              max={180}
              value={targetDuration}
              onChange={(event) => setTargetDuration(Number(event.target.value) || 10)}
            />
          </Field>
          <p className="text-xs leading-relaxed text-slate-400">
            风格使用顶栏当前选择的「{styleProfileId}」，镜头时长会控制在 4 - 15 秒之间。
          </p>
          {scriptMutation.isError ? (
            <p className="text-xs text-rose-300">
              生成失败：{(scriptMutation.error as Error).message}
            </p>
          ) : null}
        </div>
      </Modal>
    </article>
  );
}

export default function TopicsPage() {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState('');

  const topicsQuery = useQuery({
    queryKey: ['topics', { status: status || undefined }],
    queryFn: () => listTopics({ status: status || undefined, limit: 100 }),
  });

  const topics = topicsQuery.data?.items ?? [];

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['topics'] });

  return (
    <div className="flex flex-col gap-4">
      <Panel>
        <PanelHeader
          title="选题"
          description="每个选题就是一个明确的切入角度，定下来之后才能进入脚本。"
          actions={
            <div className="flex items-center gap-2">
              <Select className="w-[120px]" value={status} onChange={(event) => setStatus(event.target.value)}>
                {STATUS_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </Select>
              <Button size="sm" onClick={() => void invalidate()}>
                刷新
              </Button>
            </div>
          }
        />

        {topicsQuery.isPending ? (
          <LoadingBlock label="正在加载选题…" />
        ) : topicsQuery.isError ? (
          <div className="p-4">
            <ErrorState
              title="选题加载失败"
              message={(topicsQuery.error as Error).message}
              onRetry={() => void topicsQuery.refetch()}
            />
          </div>
        ) : topics.length === 0 ? (
          <div className="p-4">
            <EmptyState
              title={status ? '这个状态下没有选题' : '还没有选题'}
              description="先去热点池挑几条热点（单条「选为选题」或批量「生成选题」），再回到这里打磨角度和钩子。"
              action={
                status ? (
                  <Button size="sm" onClick={() => setStatus('')}>
                    查看全部选题
                  </Button>
                ) : null
              }
            />
          </div>
        ) : (
          <div className={cx('flex flex-col gap-3 p-4')}>
            {topics.map((topic) => (
              <TopicCard key={topic.id} topic={topic} />
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
