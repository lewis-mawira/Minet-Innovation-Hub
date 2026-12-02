import { Link } from 'react-router-dom';
import { ArrowRight, CalendarClock, CheckCircle2, Lightbulb } from 'lucide-react';
import type { ActivityItem, Opportunities as OppData } from '../../api/engagement';
import { timeAgo } from '../../api/engagement';

export function Opportunities({ data }: { data: OppData }) {
  return (
    <section className="card opps" aria-labelledby="opps-title">
      <div className="opps__head">
        <h2 id="opps-title">Innovation opportunities</h2>
        <Link to="/ideas/new" className="btn btn--outline btn--compact"><Lightbulb size={14} /> Share an idea</Link>
      </div>
      {data.challenges.length === 0 ? (
        <p className="muted small">No challenges are open right now. You can still share an idea at any time.</p>
      ) : (
        <ul className="opps__list">
          {data.challenges.slice(0, 4).map((c) => (
            <li key={c.id}>
              <Link to={`/explore/${c.id}`} className="opps__item">
                <span>
                  <strong>{c.title}</strong>
                  <span className={`opps__why ${c.days_left !== null && c.days_left <= 7 && !c.participated ? 'is-soon' : ''}`}>
                    {c.participated ? <CheckCircle2 size={12} /> : c.days_left !== null ? <CalendarClock size={12} /> : null}
                    {c.reason}
                  </span>
                </span>
                <ArrowRight size={15} />
              </Link>
            </li>
          ))}
        </ul>
      )}
      <p className="small muted opps__foot">
        {data.ideas_submitted
          ? `You have shared ${data.ideas_submitted} idea${data.ideas_submitted === 1 ? '' : 's'} and taken part in ${data.challenges_participated} challenge${data.challenges_participated === 1 ? '' : 's'}.`
          : 'Noticed something we could improve? Your first idea can be a single sentence.'}
      </p>
    </section>
  );
}

const ACTIVITY_LABEL: Record<string, string> = {
  lesson_completed: 'Completed lesson', course_completed: 'Completed course',
  assessment_passed: 'Passed assessment', idea_submitted: 'Shared idea',
};

export function RecentActivity({ items }: { items: ActivityItem[] }) {
  return (
    <section className="card activity" aria-labelledby="activity-title">
      <h2 id="activity-title" className="card-title">Your activity</h2>
      {items.length === 0 ? (
        <p className="muted small">Your completed lessons, results and ideas will appear here.</p>
      ) : (
        <ul className="activity__list">
          {items.map((a, i) => (
            <li key={i}>
              <span className={`activity__kind activity__kind--${a.kind}`}>{ACTIVITY_LABEL[a.kind] ?? a.kind}</span>
              {a.link ? <Link to={a.link}>{a.title}</Link> : <span>{a.title}</span>}
              <span className="small muted">{timeAgo(a.occurred_at)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
