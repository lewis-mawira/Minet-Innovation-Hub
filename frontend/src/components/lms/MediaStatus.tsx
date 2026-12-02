import { useState } from 'react';
import { Check, X } from 'lucide-react';
import { formatDate, type ContentBlock, type MediaJob } from '../../api/lms';

const STATUS: Record<string, [string, string]> = {
  pending_approval: ['Awaiting approval', 'amber'], queued: ['Queued', 'sky'],
  processing: ['In progress', 'sky'], completed: ['Done', 'emerald'], failed: ['Failed', 'orange'],
  cancelled: ['Cancelled', 'slate'], rejected: ['Rejected', 'slate'],
};
const KIND: Record<string, string> = {
  assemble_video: 'Narrated slides video', uploaded_video: 'Uploaded video',
  renarrate: 'Voice recording', gemini_image: 'AI picture', uploaded_image: 'Uploaded picture',
};
const VIDEO_NAME: Record<string, string> = {
  ffmpeg: 'Narrated slides video', fal: 'AI clip', upload: 'Uploaded video',
};
const usd = (v: number | null | undefined) => (v === null || v === undefined ? '' : `$${v.toFixed(2)}`);
const WAITING = ['pending_approval', 'queued', 'processing'];
// External video-clip jobs are not offered in this interface.
const HIDDEN_KINDS = ['fal_video'];

interface Props {
  blocks: ContentBlock[];
  jobs: MediaJob[];
  busy: boolean;
  onAct: (jobId: number, action: 'approve' | 'reject' | 'retry') => void;
}

/** What the lesson has now, then anything needing attention; everything else is history. */
export function MediaStatus({ blocks, jobs: allJobs, busy, onAct }: Props) {
  const jobs = allJobs.filter((j) => !HIDDEN_KINDS.includes(j.kind));
  const [showHistory, setShowHistory] = useState(false);

  // From the lesson itself, so a video that was deleted is never listed.
  const have = blocks.filter((b) => b.block_type === 'video'
    || (b.block_type === 'image' && Boolean(b.data?.illustration)));

  // Newest first. A failure matters only while nothing newer of that kind has been tried.
  const attention = jobs.filter((job, index) => WAITING.includes(job.status)
    || (job.status === 'failed' && !jobs.slice(0, index).some((newer) => newer.kind === job.kind)));
  const history = jobs.filter((job) => !attention.includes(job));

  function describe(block: ContentBlock): { name: string; detail: string } {
    const made = jobs.find((j) => j.output_asset_id !== null && j.output_asset_id === block.data?.asset_id);
    const when = made?.finished_at ? `made ${formatDate(made.finished_at)}` : '';
    if (block.block_type === 'image') {
      const source = block.data?.image_source === 'gemini' ? 'AI picture' : 'Picture';
      return { name: source, detail: [String(block.data?.caption ?? ''), when].filter(Boolean).join(' • ') };
    }
    const length = made?.message?.match(/^(\d+)s/)?.[1];
    const narrated = made?.message?.includes('with narration') ? 'narrated'
      : made?.message?.includes('silent') ? 'no narration' : '';
    const minutes = length ? `${Math.floor(Number(length) / 60)}:${String(Number(length) % 60).padStart(2, '0')}` : '';
    return {
      name: VIDEO_NAME[String(block.data?.video_source ?? '')] ?? 'Video',
      detail: [minutes, narrated, when].filter(Boolean).join(' • '),
    };
  }

  function row(job: MediaJob, actions: boolean) {
    const [label, color] = STATUS[job.status] ?? [job.status, 'slate'];
    return (
      <li key={job.id}>
        <span className={`status-pill status-pill--${color}`}>{label}</span>
        <span className="videojobs__body">
          <strong>{KIND[job.kind] ?? job.kind}</strong>
          <span className="small muted">
            {[
              job.status === 'failed' ? null : job.message,
              !actions && job.created_at ? formatDate(job.created_at) : null,
            ].filter(Boolean).join(' • ')}
          </span>
          {job.last_error && job.status === 'failed' && (
            <span className="small videopanel__warn">{job.last_error.slice(0, 220)}</span>
          )}
        </span>
        {actions && (
          <span className="videojobs__tools">
            {job.status === 'pending_approval' && (
              <>
                <button type="button" className="icon-btn" disabled={busy} title={`Approve (${usd(job.estimated_cost_usd)})`}
                        aria-label="Approve this paid request" onClick={() => onAct(job.id, 'approve')}>
                  <Check size={15} />
                </button>
                <button type="button" className="icon-btn" disabled={busy} title="Reject"
                        aria-label="Reject this request" onClick={() => onAct(job.id, 'reject')}>
                  <X size={15} />
                </button>
              </>
            )}
            {job.status === 'failed' && (
              <button type="button" className="cta" disabled={busy} onClick={() => onAct(job.id, 'retry')}>Retry</button>
            )}
          </span>
        )}
      </li>
    );
  }

  return (
    <div className="mediastatus">
      {have.length > 0 && (
        <>
          <span className="mediastatus__label">In this lesson</span>
          <ul className="videojobs">
            {have.map((block) => {
              const { name, detail } = describe(block);
              return (
                <li key={block.id}>
                  <Check size={15} className="mediastatus__tick" />
                  <span className="videojobs__body">
                    <strong>{name}</strong>
                    {detail && <span className="small muted">{detail}</span>}
                  </span>
                </li>
              );
            })}
          </ul>
        </>
      )}
      {attention.length > 0 && (
        <>
          <span className="mediastatus__label">In progress or needs you</span>
          <ul className="videojobs">{attention.map((job) => row(job, true))}</ul>
        </>
      )}
      {history.length > 0 && (
        <>
          <button type="button" className="linkbtn mediastatus__toggle" aria-expanded={showHistory}
                  onClick={() => setShowHistory((v) => !v)}>
            {showHistory ? 'Hide history' : `Show history (${history.length})`}
          </button>
          {showHistory && <ul className="videojobs">{history.map((job) => row(job, false))}</ul>}
        </>
      )}
    </div>
  );
}
