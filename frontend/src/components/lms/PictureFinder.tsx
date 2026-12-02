import { useEffect, useState } from 'react';
import { Lightbulb } from 'lucide-react';
import { ApiError, api, useApi } from '../../api/client';
import type { MediaJob, PictureSuggestion } from '../../api/lms';

/** Which lessons explain something a picture would make clearer? Spends nothing.
    The suggestions are shown as labels on the lessons themselves. */
export function usePictureSuggestions(courseId: number) {
  const jobs = useApi<{ jobs: MediaJob[] }>(`/lms/admin/courses/${courseId}/media-jobs`);
  const [error, setError] = useState<string | null>(null);
  const plans = jobs.data?.jobs.filter((j) => j.kind === 'plan_illustrations') ?? [];
  const latest = plans[0] ?? null;
  // Keep the previous labels on screen while a new search is running.
  const finished = plans.find((j) => j.status === 'completed') ?? null;
  const active = latest?.status === 'queued' || latest?.status === 'processing';
  const ideas = new Map<number, PictureSuggestion>(
    (finished?.suggestions ?? []).map((s) => [s.lesson_id as number, s]));

  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => jobs.reload(), 5000);
    return () => clearInterval(t);
  }, [active]); // eslint-disable-line react-hooks/exhaustive-deps

  async function start() {
    setError(null);
    try {
      await api.post(`/lms/admin/courses/${courseId}/illustrations/plan`);
      jobs.reload();
    } catch (e) {
      setError(e instanceof ApiError ? (e.errors.image || e.message) : 'Could not start.');
    }
  }

  const status = active ? latest?.message
    : latest?.status === 'failed' ? latest.last_error
    : !finished ? null
    : ideas.size === 0 ? 'No lessons are waiting for a picture.'
    : `${ideas.size} lesson${ideas.size === 1 ? ' has' : 's have'} a picture suggestion.`;

  return { ideas, active, status, error, start, reload: jobs.reload };
}

export function PictureFinderButton({ active, status, onStart }: {
  active: boolean; status: string | null | undefined; onStart: () => void;
}) {
  return (
    <>
      <button type="button" className="btn btn--outline btn--compact" disabled={active} onClick={onStart}>
        <Lightbulb size={14} /> {active ? 'Reading lessons...' : 'Find lessons that need a picture'}
      </button>
      {status && <span className="small" role="status">{status}</span>}
    </>
  );
}
