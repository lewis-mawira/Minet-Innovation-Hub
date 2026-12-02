import { ChevronDown, ChevronUp, ImagePlus, Plus, Trash2, X } from 'lucide-react';
import minetLogo from '../../assets/minet-logo.png';

export interface SlideData {
  heading: string; points: string[]; table: string[][] | null; narration: string; picture: number | null;
}
export interface SlideDraft {
  key: number; heading: string; points: string; table: string; narration: string; picture: number | null;
}
export interface Photo { asset_id: number; caption: string; src: string }

export const MAX_POINTS = 10;
const PER_SCREEN = 5;
export const bullets = (text: string) => text.split('\n').map((l) => l.trim()).filter(Boolean);
/** A table is edited as one row per line, cells separated by "|". */
export const rows = (text: string) => bullets(text).map((l) => l.split('|').map((c) => c.trim()));

export const toDraft = (slide: SlideData, key: number): SlideDraft => ({
  key, heading: slide.heading, narration: slide.narration, picture: slide.picture,
  points: slide.points.join('\n'), table: (slide.table ?? []).map((r) => r.join(' | ')).join('\n'),
});
export const fromDraft = (s: SlideDraft): SlideData => ({
  heading: s.heading, points: bullets(s.points), narration: s.narration, picture: s.picture,
  table: s.table.trim() ? rows(s.table) : null,
});
export const blankDraft = (key: number): SlideDraft =>
  ({ key, heading: '', points: '', table: '', narration: '', picture: null });

/** One slide as the video shows it: the screens one narration passage is spread over. */
export function SlidePreview({ slide, photo, eyebrow, footer, counter }: {
  slide: SlideDraft; photo?: Photo; eyebrow: string; footer: string; counter: string;
}) {
  const points = bullets(slide.points);
  const table = slide.table.trim() ? rows(slide.table) : null;
  const screens: { title: string; points?: string[]; table?: string[][]; photo?: Photo }[] = [];
  for (let i = 0; i < points.length; i += PER_SCREEN) {
    screens.push({ title: i === 0 ? slide.heading : `${slide.heading} (continued)`,
                   points: points.slice(i, i + PER_SCREEN), photo: i === 0 ? photo : undefined });
  }
  if (table) {
    screens.push({ title: screens.length ? `${slide.heading} (continued)` : slide.heading, table,
                   photo: screens.length ? undefined : photo });
  }
  if (!screens.length) screens.push({ title: slide.heading, points: [], photo });
  return (
    <div className="slideprevs" aria-hidden="true">
      {screens.map((screen, n) => (
        <div key={n} className="vslide">
          <div className="vslide__bar" />
          <span className="vslide__eyebrow">{eyebrow}</span>
          <img className="vslide__logo" src={minetLogo} alt="" />
          <div className="vslide__body">
            <div className="vslide__title">{screen.title || 'Heading'}</div>
            <div className="vslide__main">
              {screen.table ? (
                <table><tbody>
                  {screen.table.map((r, i) => (
                    <tr key={i}>{r.map((c, k) => (i === 0 ? <th key={k}>{c}</th> : <td key={k}>{c}</td>))}</tr>
                  ))}
                </tbody></table>
              ) : (
                <ul>{(screen.points ?? []).map((p, i) => <li key={i}>{p}</li>)}</ul>
              )}
              {screen.photo && <img className="vslide__photo" src={screen.photo.src} alt="" />}
            </div>
          </div>
          <div className="vslide__foot">
            <span>{footer}</span><b>{counter}</b>
          </div>
        </div>
      ))}
    </div>
  );
}

/** Edit one slide: its heading, bullets, table, photo and what the narrator says. */
export function SlideCard({ slide, label, eyebrow, footer, counter, photos, uploading, onChange,
                            onMove, onAdd, onDelete, onAttach, canUp, canDown, canDelete = true }: {
  slide: SlideDraft; label: string; eyebrow: string; footer: string; counter: string;
  photos: Photo[]; uploading: boolean; onChange: (patch: Partial<SlideDraft>) => void;
  onMove: (by: number) => void; onAdd: () => void; onDelete: () => void; onAttach: () => void;
  canUp: boolean; canDown: boolean; canDelete?: boolean;
}) {
  const id = `slide-${slide.key}`;
  const photo = photos.find((p) => p.asset_id === slide.picture);
  return (
    <section className="slideedit" aria-label={label}>
      <div className="slideedit__head">
        <strong>{label}</strong>
        <button type="button" className="icon-btn" aria-label={`Move ${label.toLowerCase()} up`}
                disabled={!canUp} onClick={() => onMove(-1)}><ChevronUp size={16} /></button>
        <button type="button" className="icon-btn" aria-label={`Move ${label.toLowerCase()} down`}
                disabled={!canDown} onClick={() => onMove(1)}><ChevronDown size={16} /></button>
        <button type="button" className="icon-btn" aria-label={`Add a slide after ${label.toLowerCase()}`}
                onClick={onAdd}><Plus size={16} /></button>
        <button type="button" className="icon-btn" aria-label={`Delete ${label.toLowerCase()}`}
                disabled={!canDelete} onClick={onDelete}><Trash2 size={16} /></button>
      </div>
      <div className="slideedit__body">
        <SlidePreview slide={slide} photo={photo} eyebrow={eyebrow} footer={footer} counter={counter} />
        <div>
          <div className="field">
            <label htmlFor={`${id}-h`}>Heading</label>
            <input id={`${id}-h`} value={slide.heading} maxLength={90}
                   onChange={(e) => onChange({ heading: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor={`${id}-p`}>Bullet points, one per line</label>
            <textarea id={`${id}-p`} rows={4} value={slide.points}
                      onChange={(e) => onChange({ points: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor={`${id}-n`}>What the narrator says on this slide</label>
            <textarea id={`${id}-n`} rows={4} value={slide.narration}
                      onChange={(e) => onChange({ narration: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor={`${id}-t`}>Table (optional): one row per line, cells separated by |</label>
            <textarea id={`${id}-t`} rows={slide.table ? 5 : 1} value={slide.table}
                      onChange={(e) => onChange({ table: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor={`${id}-i`}>Photo</label>
            <div className="slideedit__photo">
              <button type="button" className="btn btn--outline btn--compact" disabled={uploading}
                      onClick={onAttach}>
                <ImagePlus size={14} /> {uploading ? 'Attaching...'
                  : slide.picture ? 'Replace photo' : 'Attach photo'}
              </button>
              {photos.length > 0 && (
                <select id={`${id}-i`} value={slide.picture ?? ''}
                        onChange={(e) => onChange({ picture: Number(e.target.value) || null })}>
                  <option value="">No photo</option>
                  {photos.map((p) => <option key={p.asset_id} value={p.asset_id}>{p.caption}</option>)}
                </select>
              )}
              {slide.picture !== null && (
                <button type="button" className="icon-btn" aria-label={`Remove the photo from ${label.toLowerCase()}`}
                        onClick={() => onChange({ picture: null })}><X size={16} /></button>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
