import { FormEvent, useState } from 'react';
import { ApiError, api } from '../../api/client';
import type { ContentBlock } from '../../api/lms';
import { Modal } from '../Modal';
import { ErrorMsg } from '../Bits';

export function isScript(block: ContentBlock): boolean {
  return block.block_type === 'notes'
    && (Boolean(block.data?.narration_script) || (block.title ?? '').trim() === 'Narration');
}

/** The script as plain paragraphs separated by blank lines. */
export function scriptText(block: ContentBlock | undefined): string {
  if (!block) return '';
  const html = typeof block.data?.html === 'string' ? block.data.html : '';
  if (html) {
    const doc = new DOMParser().parseFromString(html, 'text/html');
    const paragraphs = Array.from(doc.querySelectorAll('p'))
      .map((p) => (p.textContent ?? '').trim()).filter(Boolean);
    if (paragraphs.length) return paragraphs.join('\n\n');
  }
  return typeof block.data?.text === 'string' ? block.data.text : '';
}

export function NarrationScriptEditor({ lessonId, script, onClose, onSaved }: {
  lessonId: number; script: ContentBlock | undefined; onClose: () => void; onSaved: () => void;
}) {
  const [text, setText] = useState(() => scriptText(script));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError(null);
    try {
      await api.put(`/lms/admin/lessons/${lessonId}/narration`, { text });
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof ApiError
        ? (err.errors.text || err.message) : 'Could not save the narration.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Narration" onClose={onClose} wide>
      <form onSubmit={save} className="studioform">
        <div className="field">
          <label htmlFor="n-script">What the narrator says</label>
          <textarea id="n-script" rows={16} value={text} onChange={(e) => setText(e.target.value)}
                    placeholder="One paragraph for each part. Leave a blank line between parts." />
        </div>
        {error && <ErrorMsg text={error} />}
        <div className="studioform__actions">
          <button type="submit" className="btn btn--primary" disabled={busy || !text.trim()}>
            {busy ? 'Saving...' : 'Save narration'}
          </button>
          <button type="button" className="btn btn--outline" onClick={onClose}>Cancel</button>
        </div>
      </form>
    </Modal>
  );
}
