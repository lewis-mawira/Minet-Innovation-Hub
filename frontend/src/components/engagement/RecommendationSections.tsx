import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Clock, X } from 'lucide-react';
import { recordRecEvents, type RecItem, type RecSection } from '../../api/engagement';
import { ProgressBar } from '../Bits';

function RecCard({ item, section, onDismiss }: {
  item: RecItem; section: string; onDismiss: (id: number) => void;
}) {
  const link = item.next_lesson ? `/learn/lessons/${item.next_lesson.id}` : `/learn/courses/${item.id}`;
  const cta = item.status === 'in_progress' ? 'Continue' : item.status === 'not_started' && section === 'continue'
    ? 'Start' : 'View course';
  return (
    <article className="reccard">
      {section !== 'continue' && (
        <button type="button" className="reccard__dismiss icon-btn" aria-label={`Not interested in ${item.title}`}
                title="Not interested" onClick={() => onDismiss(item.id)}>
          <X size={14} />
        </button>
      )}
      <span className="reccard__meta">
        {item.category && <span>{item.category}</span>}
        <span>{item.difficulty}</span>
        {item.estimated_minutes > 0 && <span><Clock size={12} /> {item.estimated_minutes} min</span>}
      </span>
      <h3>{item.title}</h3>
      {item.summary && <p className="reccard__summary">{item.summary}</p>}
      <p className="reccard__why">{item.reason}</p>
      {item.status === 'in_progress' && (
        <div className="reccard__progress"><ProgressBar percent={item.progress_percent} /></div>
      )}
      <Link to={link} className="reccard__cta"
            onClick={() => void recordRecEvents([{ item_id: item.id, section, event: 'click' }])}>
        {cta}
      </Link>
    </article>
  );
}

/** Recommendation sections with impression, click and dismiss feedback. */
export function RecommendationSections({ sections, limit, onChanged }: {
  sections: RecSection[]; limit?: number; onChanged?: () => void;
}) {
  const [hidden, setHidden] = useState<Set<number>>(new Set());
  const shown = useRef<Set<string>>(new Set());
  const visible = sections.slice(0, limit ?? sections.length);

  useEffect(() => {
    const events = visible.flatMap((s) => s.items
      .filter((i) => !shown.current.has(`${s.key}:${i.id}`))
      .map((i) => { shown.current.add(`${s.key}:${i.id}`); return { item_id: i.id, section: s.key, event: 'impression' as const }; }));
    void recordRecEvents(events);
  }, [visible]);

  function dismiss(section: string, id: number) {
    setHidden((prev) => new Set(prev).add(id));
    void recordRecEvents([{ item_id: id, section, event: 'dismiss' }]).then(() => onChanged?.());
  }

  return (
    <>
      {visible.map((section) => {
        const items = section.items.filter((i) => !hidden.has(i.id));
        if (!items.length) return null;
        return (
          <section key={section.key} className="recsection" aria-labelledby={`rec-${section.key}`}>
            <h2 className="h2" id={`rec-${section.key}`}>{section.title}</h2>
            <div className="recgrid">
              {items.map((item) => (
                <RecCard key={item.id} item={item} section={section.key}
                         onDismiss={(id) => dismiss(section.key, id)} />
              ))}
            </div>
          </section>
        );
      })}
    </>
  );
}
