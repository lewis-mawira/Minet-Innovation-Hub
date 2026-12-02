import { Link } from 'react-router-dom';
import { ArrowRight, Flame, Shield, Target, Trophy } from 'lucide-react';
import { goalText, type Recommendations, type Streak } from '../../api/engagement';

function GoalRing({ progress, target }: { progress: number; target: number }) {
  const pct = Math.min(1, target ? progress / target : 0);
  const r = 26;
  const c = 2 * Math.PI * r;
  return (
    <svg className="goalring" viewBox="0 0 64 64" width="64" height="64" aria-hidden="true">
      <circle cx="32" cy="32" r={r} className="goalring__track" />
      <circle cx="32" cy="32" r={r} className="goalring__fill"
              strokeDasharray={`${c * pct} ${c}`} transform="rotate(-90 32 32)" />
      <text x="32" y="37" textAnchor="middle">{Math.min(progress, 999)}/{target}</text>
    </svg>
  );
}

export function WeekStrip({ streak }: { streak: Streak }) {
  return (
    <ol className="weekstrip" aria-label="This week's learning days">
      {streak.week.map((d) => (
        <li key={d.date}
            className={`weekstrip__day ${d.learned ? 'is-learned' : ''} ${d.protected ? 'is-protected' : ''} ${d.is_today ? 'is-today' : ''} ${d.is_future ? 'is-future' : ''}`}
            title={`${d.date}${d.learned ? ': learned' : d.protected ? ': protected' : ''}`}>
          <span className="weekstrip__dot">
            {d.learned ? <Flame size={13} /> : d.protected ? <Shield size={12} /> : null}
          </span>
          <span className="weekstrip__label">{d.weekday.slice(0, 2)}</span>
        </li>
      ))}
    </ol>
  );
}

/** "Your learning journey": streak, weekly goal and the single next step. */
export function Journey({ name, streak, recs }: {
  name: string; streak: Streak; recs: Recommendations | null;
}) {
  const first = name.split(' ')[0];
  const step = recs?.next_step;
  return (
    <section className="card journey" aria-label="Your learning journey">
      <div className="journey__main">
        <span className="journey__eyebrow">Your learning journey</span>
        <h2>{streak.headline ?? `Welcome back, ${first}.`}</h2>
        {streak.prompt && <p className="muted">{streak.prompt}</p>}
        {step ? (
          <Link to={`/learn/lessons/${step.lesson_id}`} className="journey__next">
            <span>
              <span className="journey__next-label">Your next step &bull; {step.progress_percent}% through {step.course_title}</span>
              <strong>{step.lesson_title}</strong>
              <span className="small muted">About {step.estimated_minutes} min</span>
            </span>
            <span className="btn btn--primary">Continue <ArrowRight size={14} /></span>
          </Link>
        ) : (
          <Link to="/learn#courses" className="btn btn--primary journey__cta">
            Find a course <ArrowRight size={14} />
          </Link>
        )}
      </div>

      {streak.enabled && (
        <div className="journey__stats">
          <div className={`streakbadge streakbadge--${streak.state}`}>
            <Flame size={22} />
            <span className="streakbadge__num">{streak.current}</span>
            <span className="streakbadge__label">day streak</span>
          </div>
          <WeekStrip streak={streak} />
          <dl className="journey__facts">
            <div><dt><Trophy size={13} /> Longest</dt><dd>{streak.longest} day{streak.longest === 1 ? '' : 's'}</dd></div>
            <div><dt>Learning days</dt><dd>{streak.total_learning_days}</dd></div>
            {streak.next_milestone && (
              <div><dt>Next milestone</dt><dd>{streak.next_milestone} days</dd></div>
            )}
          </dl>
        </div>
      )}

      <div className="journey__goal">
        <GoalRing progress={streak.goal.progress} target={streak.goal.target} />
        <div>
          <span className="journey__goal-label"><Target size={13} /> Weekly goal</span>
          <strong>{streak.goal.met ? 'Goal reached this week' : goalText(streak.goal)}</strong>
          <Link to="/notifications/preferences" className="small">Change goal</Link>
        </div>
      </div>
    </section>
  );
}
