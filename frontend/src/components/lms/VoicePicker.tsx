import { useEffect, useState } from 'react';
import { ApiError, api, useApi } from '../../api/client';
import type { AdminCourse } from '../../api/lms';
import { ErrorMsg } from '../Bits';

const SAMPLES = import.meta.glob('../../assets/voices/*.mp3',
  { eager: true, query: '?url', import: 'default' }) as Record<string, string>;

/** Who narrates the course's videos, with a sample of each voice. */
export function VoicePicker({ course, onSaved }: { course: AdminCourse; onSaved: () => void }) {
  const voices = useApi<{ voices: { id: string; name: string }[] }>('/lms/admin/voices');
  const [voice, setVoice] = useState(course.narrator_voice);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { setVoice(course.narrator_voice); }, [course.narrator_voice]);

  async function save() {
    const lessons = course.modules?.some((m) => m.lessons?.length);
    if (lessons && !window.confirm(
      'Record this course again in the new voice? The videos update one by one, which can take a while.')) return;
    setBusy(true); setError(null); setNote(null);
    try {
      const result = await api.put<{ lessons_queued: number }>(
        `/lms/admin/courses/${course.id}/voice`, { voice });
      const n = result.lessons_queued;
      setNote(n ? `Voice saved. Updating ${n} lesson${n === 1 ? '' : 's'}.` : 'Voice saved.');
      onSaved();
    } catch (err) {
      setError(err instanceof ApiError
        ? (Object.values(err.errors)[0] || err.message) : 'Could not save the voice.');
    } finally {
      setBusy(false);
    }
  }

  const sample = SAMPLES[`../../assets/voices/${voice}.mp3`];
  return (
    <div className="field">
      <label htmlFor={`voice-${course.id}`}>Narrator voice</label>
      <div className="voicepick">
        <select id={`voice-${course.id}`} value={voice}
                onChange={(e) => { setVoice(e.target.value); setNote(null); }}>
          {(voices.data?.voices ?? []).map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
        </select>
        {sample && <audio key={voice} controls preload="none" src={sample} aria-label="Voice sample" />}
        {voice !== course.narrator_voice && (
          <button type="button" className="btn btn--primary btn--compact" disabled={busy}
                  onClick={() => void save()}>
            {busy ? 'Saving...' : 'Use this voice'}
          </button>
        )}
      </div>
      {note && <p className="small muted" role="status">{note}</p>}
      {error && <ErrorMsg text={error} />}
    </div>
  );
}
