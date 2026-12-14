import { useQuery } from '@tanstack/react-query';

import { fetchStyleProfiles } from '../api';
import { useStyleProfile } from '../state/StyleContext';
import { Badge, LoadingBlock } from './ui';

interface StyleProfilePanelProps {
  /** 不传时使用顶栏当前选择的风格。 */
  profileId?: string;
  /** 折叠掉人设等长段落，只保留写稿规则。 */
  compact?: boolean;
}

function RuleBlock({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div>
      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-accent-300/80">
        {title}
      </p>
      <ul className="space-y-1">
        {items.map((item) => (
          <li key={item} className="flex gap-1.5 text-xs leading-relaxed text-slate-300">
            <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-accent-400/70" />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** 写稿参考：把后端风格库里的规则原样展示出来，避免运营凭感觉写。 */
export function StyleProfilePanel({ profileId, compact = false }: StyleProfilePanelProps) {
  const { styleProfileId } = useStyleProfile();
  const activeId = profileId ?? styleProfileId;

  const profilesQuery = useQuery({
    queryKey: ['style-profiles'],
    queryFn: fetchStyleProfiles,
    staleTime: 5 * 60_000,
  });

  if (profilesQuery.isPending) return <LoadingBlock label="正在加载风格库…" />;
  if (profilesQuery.isError) {
    return (
      <p className="px-4 py-3 text-xs text-rose-300">
        风格库加载失败：{(profilesQuery.error as Error).message}
      </p>
    );
  }

  const profile = profilesQuery.data.find((item) => item.id === activeId);
  if (!profile) {
    return <p className="px-4 py-3 text-xs text-slate-400">没有找到风格 {activeId}</p>;
  }

  const tagEntries = Object.entries(profile.tag_strategy ?? {});

  return (
    <div className="space-y-4">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold text-slate-100">{profile.name}</h3>
          <Badge tone="info">{profile.id}</Badge>
        </div>
        <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{profile.description}</p>
      </div>

      {!compact ? (
        <div className="space-y-2.5 rounded-lg border border-ink-700/70 bg-ink-850/60 p-3">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">人设</p>
            <p className="mt-1 text-xs leading-relaxed text-slate-300">{profile.persona}</p>
          </div>
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              目标人群
            </p>
            <p className="mt-1 text-xs leading-relaxed text-slate-300">{profile.audience}</p>
          </div>
        </div>
      ) : null}

      <RuleBlock title="标题公式" items={profile.title_formulas} />
      <RuleBlock title="正文结构" items={profile.body_structure} />

      {tagEntries.length > 0 ? (
        <div>
          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-accent-300/80">
            标签策略
          </p>
          <div className="flex flex-wrap gap-1.5">
            {tagEntries
              .filter(([, value]) => typeof value === 'number')
              .map(([key, value]) => (
                <Badge key={key} tone="violet">
                  {key} {String(value)}
                </Badge>
              ))}
          </div>
          {tagEntries
            .filter(([, value]) => typeof value === 'string')
            .map(([key, value]) => (
              <p key={key} className="mt-1.5 text-xs leading-relaxed text-slate-300">
                {String(value)}
              </p>
            ))}
        </div>
      ) : null}

      {!compact ? (
        <>
          {Object.entries(profile.cover_spec ?? {}).length > 0 ? (
            <div>
              <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-accent-300/80">
                封面规范
              </p>
              <div className="space-y-1">
                {Object.entries(profile.cover_spec).map(([key, value]) => (
                  <p key={key} className="text-xs leading-relaxed text-slate-300">
                    <span className="text-slate-500">{key}：</span>
                    {String(value)}
                  </p>
                ))}
              </div>
            </div>
          ) : null}

          <div className="space-y-2">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                视觉风格
              </p>
              <p className="mt-1 text-xs leading-relaxed text-slate-300">{profile.visual_style}</p>
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                镜头语言
              </p>
              <p className="mt-1 text-xs leading-relaxed text-slate-300">{profile.camera_language}</p>
            </div>
          </div>
        </>
      ) : null}

      <RuleBlock title="禁忌词 / 禁忌写法" items={profile.taboo} />
      <RuleBlock title="建议发布时间" items={profile.best_time_slots} />
      <RuleBlock title="系列选题" items={profile.series_ideas} />
    </div>
  );
}
