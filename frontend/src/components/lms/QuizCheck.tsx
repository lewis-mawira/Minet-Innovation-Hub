import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, FileSearch } from 'lucide-react';
import { ApiError, api, useApi } from '../../api/client';
import type { MediaJob, SourceCheck } from '../../api/lms';
import { ErrorMsg } from '../Bits';

export const BLOCKING_CHECKS = ['mismatch', 'unsupported'];

/** "Check answers against the documents" bar for the Assessment tab. */
export function QuizCheckBar({ courseId, published, flagged, toLookAt, unchecked, onFinished }: {
  courseId: number; published: boolean; flagged: number; toLookAt: number; unchecked: number; onFinished: () => void;
}) {
  const jobs = useApi<{ jobs: MediaJob[] }>(`/lms/admin/courses/${courseId}/media-jobs`);
  const [error, setError] = useState<string | null>(null);
  const job = jobs.data?.jobs.find((j) => j.kind === 'quiz_check') ?? null;
  const active = job?.status === 'queued' || job?.status === 'processing';

  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => jobs.reload(), 4000);
    return () => clearInterval(t);
  }, [active]); // eslint-disable-line react-hooks/exhaustive-deps
  const was = useRef(active);
  useEffect(() => { if (was.current && !active) onFinished(); was.current = active; },
    [active]); // eslint-disable-line react-hooks/exhaustive-deps

  async function start() {
    setError(null);
    try {
      await api.post(`/lms/admin/courses/${courseId}/quiz-check`);
      jobs.reload();
    } catch (e) {
      setError(e instanceof ApiError ? (e.errors.quiz || e.message) : 'Could not start the check.');
    }
  }

  const tone = flagged ? 'orange' : toLookAt || unchecked ? 'amber' : 'emerald';
  const headline = active ? (job?.message ?? 'Checking...')
    : flagged ? `${flagged} answer${flagged === 1 ? ' does' : 's do'} not match your documents. ${published
      ? 'This course is published, so learners can see them now. Fix them, or withdraw the course.'
      : 'Publishing is blocked.'}`
    : unchecked ? `${unchecked} question${unchecked === 1 ? ' has' : 's have'} not been checked against your documents.`
    : toLookAt ? `No mismatches. ${toLookAt} to check by eye.`
    : 'All answers are backed by your documents.';

  return (
    <div className={`card notice notice--${tone} quizcheck`}>
      {flagged ? <AlertTriangle size={18} /> : tone === 'emerald' ? <CheckCircle2 size={18} /> : <FileSearch size={18} />}
      <div className="quizcheck__text">
        <strong role="status">{headline}</strong>
        {job?.status === 'failed' && <p className="small">The last check failed: {job.last_error}</p>}
        {error && <ErrorMsg text={error} />}
      </div>
      <button type="button" className="btn btn--outline btn--compact" disabled={active} onClick={() => void start()}>
        <FileSearch size={14} /> {active ? 'Checking...' : 'Check answers against documents'}
      </button>
    </div>
  );
}

const TITLES: Record<string, string> = {
  mismatch: 'Does not match your documents', unsupported: 'Not backed by your documents',
  unverified: 'Check this one by eye', supported: 'Backed by your documents',
  confirmed: 'Checked and kept',
};

/** The check result under one question. */
export function QuestionCheck({ questionId, check, changed, onConfirmed }: {
  questionId: number; check: SourceCheck; changed: boolean; onConfirmed: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  if (changed) {
    return <p className="small muted qcheck__changed">You changed this question. Save, then check again.</p>;
  }
  const blocking = BLOCKING_CHECKS.includes(check.status);
  async function keep() {
    setError(null);
    try {
      await api.post(`/lms/admin/questions/${questionId}/confirm`);
      onConfirmed();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not save your confirmation.');
    }
  }
  return (
    <div className={`qcheck qcheck--${blocking ? 'bad' : check.status === 'unverified' ? 'warn' : 'ok'}`}>
      <strong>{TITLES[check.status] ?? check.status}</strong>
      {check.status !== 'supported' && <p>{check.message}</p>}
      {blocking && check.documents_answer && check.documents_answer.length > 0 && (
        <p>The documents support: {check.documents_answer.join('; ')}</p>
      )}
      {blocking && check.note && <p>{check.note}</p>}
      {check.quotes && check.quotes.length > 0 && (
        <details>
          <summary>What the documents say</summary>
          <ul>{check.quotes.map((q, i) => <li key={i}>&ldquo;{q}&rdquo;</li>)}</ul>
        </details>
      )}
      {blocking && (
        <button type="button" className="btn btn--outline btn--compact" onClick={() => void keep()}>
          I checked it: keep this answer
        </button>
      )}
      {error && <ErrorMsg text={error} />}
    </div>
  );
}
