import { useEffect, useState } from 'react';
import { ApiError, api, useApi } from '../api/client';
import { CATEGORY_LABELS, type GoalType, type Preferences, type Recommendations } from '../api/engagement';
import { PageHeader } from '../components/PageHeader';
import { ErrorMsg, Loading } from '../components/Bits';

const ZONES = ['Africa/Nairobi', 'Africa/Kampala', 'Africa/Dar_es_Salaam', 'Africa/Kigali',
  'Africa/Lusaka', 'Africa/Johannesburg', 'Africa/Lagos', 'Africa/Cairo', 'Europe/London',
  'Asia/Dubai', 'Asia/Kolkata', 'UTC'];
const HOURS = Array.from({ length: 24 }, (_, h) => h);
const hourLabel = (h: number) => `${String(h).padStart(2, '0')}:00`;
const GOAL_LABEL: Record<GoalType, string> = { days: 'learning days', minutes: 'minutes', lessons: 'lessons' };

function Toggle({ checked, onChange, label, hint, disabled }: {
  checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string; disabled?: boolean;
}) {
  return (
    <label className={`check ${disabled ? 'is-disabled' : ''}`}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span className="check__box" />
      <span><strong>{label}</strong>{hint && <em>{hint}</em>}</span>
    </label>
  );
}

export function NotificationPreferences() {
  const { data, error, loading } = useApi<Preferences>('/engagement/me/preferences');
  const recs = useApi<Recommendations>('/engagement/me/recommendations');
  const [form, setForm] = useState<Preferences | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { if (data) setForm(data); }, [data]);
  if (error) return <><PageHeader title="Notification preferences" /><ErrorMsg text={error} /></>;
  if (loading || !form) return <><PageHeader title="Notification preferences" /><Loading /></>;

  const set = <K extends keyof Preferences>(key: K, value: Preferences[K]) => {
    setForm({ ...form, [key]: value }); setSaved(null);
  };
  const zones = ZONES.includes(form.timezone) ? ZONES : [form.timezone, ...ZONES];
  const interestOptions = Array.from(new Set([...(recs.data?.interest_options ?? []), ...form.interests]));

  async function save() {
    if (!form) return;
    setBusy(true); setErrors({}); setSaved(null);
    try {
      const { goal_options: _g, system: _s, ...body } = form;
      setForm(await api.put<Preferences>('/engagement/me/preferences', body));
      setSaved('Preferences saved.');
    } catch (err) {
      if (err instanceof ApiError) setErrors({ ...err.errors, _: err.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Notification preferences"
                  back={{ to: '/notifications', label: 'Notifications' }} />

      <section className="card prefs">
        <h2 className="card-title">Weekly learning goal</h2>
        <div className="goalpicker">
          {form.goal_options.map((o) => {
            const active = o.type === form.goal_type && o.target === form.goal_target;
            return (
              <button key={`${o.type}-${o.target}`} type="button" aria-pressed={active}
                      className={`goalpicker__opt ${active ? 'is-active' : ''}`}
                      onClick={() => setForm({ ...form, goal_type: o.type, goal_target: o.target })}>
                <strong>{o.target}</strong> {GOAL_LABEL[o.type]} a week
              </button>
            );
          })}
        </div>
        {errors.goal_target && <p className="field__error">{errors.goal_target}</p>}
      </section>

      <section className="card prefs">
        <h2 className="card-title">What would you like to hear about?</h2>
        <div className="prefs__toggles">
          {(Object.keys(CATEGORY_LABELS) as (keyof Preferences['categories'])[]).map((key) => (
            <Toggle key={key} checked={form.categories[key] && form.system.categories[key] !== false}
                    disabled={form.system.categories[key] === false}
                    label={CATEGORY_LABELS[key].label}
                    hint={form.system.categories[key] === false ? 'Turned off by an administrator' : undefined}
                    onChange={(v) => set('categories', { ...form.categories, [key]: v })} />
          ))}
        </div>
      </section>

      <section className="card prefs">
        <h2 className="card-title">Email and timing</h2>
        <Toggle checked={form.email_enabled} onChange={(v) => set('email_enabled', v)}
                disabled={!form.system.email_channel}
                label="Send me reminder emails"
                hint={form.system.email_channel ? undefined : 'Turned off by an administrator'} />
        <div className="field-row prefs__row">
          <div className="field">
            <label htmlFor="p-tz">Time zone</label>
            <select id="p-tz" value={form.timezone} onChange={(e) => set('timezone', e.target.value)}
                    aria-invalid={Boolean(errors.timezone)}>
              {zones.map((z) => <option key={z} value={z}>{z.replace('_', ' ')}</option>)}
            </select>
            {errors.timezone && <p className="field__error">{errors.timezone}</p>}
          </div>
          <div className="field">
            <label htmlFor="p-hour">Preferred reminder time</label>
            <select id="p-hour" value={form.reminder_hour} onChange={(e) => set('reminder_hour', Number(e.target.value))}>
              {HOURS.map((h) => <option key={h} value={h}>{hourLabel(h)}</option>)}
            </select>
          </div>
        </div>
        <div className="field-row prefs__row">
          <div className="field">
            <label htmlFor="p-qs">Quiet hours start</label>
            <select id="p-qs" value={form.quiet_start_hour} onChange={(e) => set('quiet_start_hour', Number(e.target.value))}>
              {HOURS.map((h) => <option key={h} value={h}>{hourLabel(h)}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="p-qe">Quiet hours end</label>
            <select id="p-qe" value={form.quiet_end_hour} onChange={(e) => set('quiet_end_hour', Number(e.target.value))}>
              {HOURS.map((h) => <option key={h} value={h}>{hourLabel(h)}</option>)}
            </select>
          </div>
        </div>
      </section>

      <section className="card prefs">
        <h2 className="card-title">Topics you're interested in</h2>
        {interestOptions.length === 0 ? null : (
          <div className="chips">
            {interestOptions.map((topic) => {
              const on = form.interests.includes(topic);
              return (
                <button key={topic} type="button" aria-pressed={on} className={`chip ${on ? 'is-active' : ''}`}
                        onClick={() => set('interests', on ? form.interests.filter((t) => t !== topic) : [...form.interests, topic])}>
                  {topic}
                </button>
              );
            })}
          </div>
        )}
      </section>

      {errors._ && <ErrorMsg text={errors._} />}
      <div className="prefs__save">
        <button type="button" className="btn btn--primary" disabled={busy} onClick={() => void save()}>
          {busy ? 'Saving...' : 'Save preferences'}
        </button>
        {saved && <span className="small prefs__saved" role="status">{saved}</span>}
      </div>
    </>
  );
}
