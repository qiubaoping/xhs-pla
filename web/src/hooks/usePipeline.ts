import { useQuery } from '@tanstack/react-query';

import {
  fetchHotspotStats,
  listHotspots,
  listPackages,
  listScripts,
  listTopics,
  listVideoJobs,
} from '../api';

export type PipelineStepKey = 'hotspots' | 'topics' | 'scripts' | 'videos' | 'publish';

export interface PipelineStep {
  key: PipelineStepKey;
  label: string;
  /** 该步骤的条目数，后端还没连上时为 null。 */
  count: number | null;
  /** 有产出时状态色变亮，方便一眼看出流水线卡在哪一步。 */
  tone: 'idle' | 'active';
}

export interface PipelineCounts {
  steps: PipelineStep[];
  hotspotTotal: number;
  avgHeatScore: number;
}

export function usePipelineCounts(): PipelineCounts {
  const hotspots = useQuery({
    queryKey: ['hotspots', { stats: true }],
    queryFn: fetchHotspotStats,
    staleTime: 20_000,
  });
  const topics = useQuery({
    queryKey: ['topics', { total: true }],
    queryFn: () => listTopics({ limit: 1 }),
    staleTime: 20_000,
  });
  const scripts = useQuery({
    queryKey: ['scripts', { total: true }],
    queryFn: () => listScripts(),
    staleTime: 20_000,
  });
  const videos = useQuery({
    queryKey: ['video-jobs', { total: true }],
    queryFn: () => listVideoJobs(),
    staleTime: 20_000,
  });
  const packages = useQuery({
    queryKey: ['packages', { total: true }],
    queryFn: () => listPackages(),
    staleTime: 20_000,
  });

  const raw: Array<{ key: PipelineStepKey; label: string; count: number | null }> = [
    { key: 'hotspots', label: '热点池', count: hotspots.data?.total ?? null },
    { key: 'topics', label: '选题', count: topics.data?.total ?? null },
    { key: 'scripts', label: '脚本', count: scripts.data?.total ?? null },
    { key: 'videos', label: '视频', count: videos.data?.total ?? null },
    { key: 'publish', label: '出片包', count: packages.data?.total ?? null },
  ];

  const steps: PipelineStep[] = raw.map((step) => ({
    ...step,
    tone: step.count !== null && step.count > 0 ? 'active' : 'idle',
  }));

  return {
    steps,
    hotspotTotal: hotspots.data?.total ?? 0,
    avgHeatScore: hotspots.data?.avg_heat_score ?? 0,
  };
}

/** 热点列表查询（带筛选条件），分页时保留上一页数据避免闪烁。 */
export function useHotspotList(params: {
  lang: string;
  status: string;
  min_score: number;
  limit: number;
  offset: number;
}) {
  return useQuery({
    queryKey: ['hotspots', params],
    queryFn: () => listHotspots(params),
    placeholderData: (previous) => previous,
  });
}
