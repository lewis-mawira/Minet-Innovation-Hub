import { useEffect, useRef, useState } from 'react';
import { Film, ImagePlus, Presentation, Sparkles, Upload } from 'lucide-react';
import { ApiError, api, useApi } from '../../api/client';
import type { ContentBlock, MediaJob, MediaSettings, PictureSuggestion } from '../../api/lms';
import { MediaStatus } from './MediaStatus';
import { ErrorMsg } from '../Bits';

/** A lesson's video and pictures. */
export function LessonVideoPanel({ lessonId, blocks, suggestion, onChanged, onEditSlides }: {
  lessonId: number; blocks: ContentBlock[]; suggestion?: PictureSuggestion | null;
  onChanged: () => void; onEditSlides?: () => void;
}) {
  const [picture, setPicture] = useState<PictureSuggestion | null>(suggestion ?? null);
  const [pictureOpen, setPictureOpen] = useState(false);   // the prompt shows only on request
  const [thinking, setThinking] = useState(false);
  const pictureUpload = useRef<HTMLInputElement>(null);
  const settings = useApi<MediaSettings>('/lms/admin/media/settings');
  const jobs = useApi<{ jobs: MediaJob[] }>(`/lms/admin/lessons/${lessonId}/media-jobs`);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const upload = useRef<HTMLInputElement>(null);

  const active = (jobs.data?.jobs ?? []).some((j) => j.status === 'queued' || j.status === 'processing');
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => { jobs.reload(); }, 4000);
    return () => clearInterval(t);
  }, [active]); // eslint-disable-line react-hooks/exhaustive-deps
  const prevActive = useRef(active);
  useEffect(() => { if (prevActive.current && !active) onChanged(); prevActive.current = active; },
    [active]); // eslint-disable-line react-hooks/exhaustive-deps

  async function run(fn: () => Promise<unknown>) {
    setBusy(true); setError(null);
    try { await fn(); jobs.reload(); }
    catch (e) { setError(e instanceof ApiError ? (Object.values(e.errors)[0] || e.message) : 'Something went wrong.'); }
    finally { setBusy(false); }
  }

  const images = settings.data?.images;
  const canGenerate = Boolean(images?.enabled && images.configured && images.daily_limit > 0);

  async function openGenerator() {
    if (pictureOpen) { setPictureOpen(false); return; }
    setPictureOpen(true);
    if (picture) return;
    setThinking(true);
    await run(async () => setPicture(
      await api.post<PictureSuggestion>(`/lms/admin/lessons/${lessonId}/illustration/suggest`)));
    setThinking(false);
  }

  function sendPicture(file: File) {
    const body = new FormData();
    body.append('file', file);
    body.append('caption', picture?.caption ?? '');
    void run(async () => {
      await api.upload(`/lms/admin/lessons/${lessonId}/illustration/upload`, body);
      setPicture(null); setPictureOpen(false);
      onChanged();
    });
  }

  return (
    <section className="videopanel">
      <h3 className="card-title"><Film size={15} /> Lesson video</h3>
      <div className="videopanel__actions">
        {onEditSlides && (
          <button type="button" className="btn btn--primary btn--compact" onClick={onEditSlides}>
            <Presentation size={14} /> Edit video slides
          </button>
        )}
        <button type="button" className="btn btn--outline btn--compact" disabled={busy || !settings.data?.ffmpeg}
                onClick={() => void run(() => api.post(`/lms/admin/lessons/${lessonId}/video/assemble`))}>
          <Film size={14} /> {blocks.some((b) => b.data?.video_source === 'ffmpeg') ? 'Rebuild narrated video' : 'Create narrated video'} <span className="costtag costtag--free">Free</span>
        </button>
        <button type="button" className="btn btn--outline btn--compact" disabled={busy}
                onClick={() => upload.current?.click()}>
          <Upload size={14} /> Upload video
        </button>
        <input ref={upload} type="file" hidden accept="video/mp4,video/webm,video/quicktime"
               onChange={(e) => {
                 const file = e.target.files?.[0]; e.target.value = '';
                 if (!file) return;
                 const body = new FormData(); body.append('file', file);
                 void run(async () => { await api.upload(`/lms/admin/lessons/${lessonId}/video/upload`, body); onChanged(); });
               }} />
      </div>

      <h3 className="card-title videopanel__sub"><ImagePlus size={15} /> Picture for a hard concept</h3>
      <div className="videopanel__actions">
        <button type="button" className="btn btn--outline btn--compact" aria-expanded={pictureOpen}
                disabled={busy || !settings.data?.review_model} onClick={() => void openGenerator()}>
          <Sparkles size={14} /> {thinking ? 'Reading the lesson...' : 'Generate picture with AI'}
        </button>
        <button type="button" className="btn btn--outline btn--compact" disabled={busy}
                onClick={() => pictureUpload.current?.click()}>
          <Upload size={14} /> Upload picture <span className="costtag costtag--free">Free</span>
        </button>
        <input ref={pictureUpload} type="file" hidden accept="image/png,image/jpeg,image/webp"
               onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) sendPicture(f); }} />
      </div>
      {pictureOpen && picture && !picture.needed && (
        <p className="small videopanel__verdict">This lesson doesn&rsquo;t need a picture. {picture.reason}</p>
      )}
      {pictureOpen && picture && picture.needed && (
        <div className="videopanel__prompt">
          <p className="small videopanel__verdict"><strong>{picture.concept}.</strong> {picture.reason}</p>
          <div className="field">
            <label htmlFor={`img-${lessonId}`}>What to draw</label>
            <textarea id={`img-${lessonId}`} rows={4} value={picture.prompt}
                      onChange={(e) => setPicture({ ...picture, prompt: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor={`cap-${lessonId}`}>Caption</label>
            <input id={`cap-${lessonId}`} value={picture.caption} maxLength={200}
                   onChange={(e) => setPicture({ ...picture, caption: e.target.value })} />
          </div>
          <div className="studioform__actions">
            <button type="button" className="btn btn--primary btn--compact"
                    disabled={busy || !canGenerate || picture.prompt.trim().length < 20}
                    onClick={() => void run(async () => {
                      await api.post(`/lms/admin/lessons/${lessonId}/illustration/gemini`,
                        { prompt: picture.prompt, caption: picture.caption });
                      setPictureOpen(false);
                    })}>
              <ImagePlus size={14} /> Create picture (about ${(images?.price_usd ?? 0).toFixed(2)})
            </button>
          </div>
        </div>
      )}

      {error && <ErrorMsg text={error} />}

      <MediaStatus blocks={blocks} jobs={jobs.data?.jobs ?? []} busy={busy}
                   onAct={(jobId, action) => void run(() => api.post(`/lms/admin/media-jobs/${jobId}/${action}`))} />
    </section>
  );
}
