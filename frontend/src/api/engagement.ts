import { api } from './client';

export type GoalType = 'days' | 'minutes' | 'lessons';

export interface StreakDay {
  date: string; weekday: string; learned: boolean; protected: boolean;
  is_today: boolean; is_future: boolean;
}

export interface Streak {
  enabled: boolean;
  current: number;
  longest: number;
  state: 'active_today' | 'at_risk' | 'none';
  total_learning_days: number;
  last_learning_day: string | null;
  days_since_learning: number | null;
  protected_days: string[];
  protection_days_per_week: number;
  next_milestone: number | null;
  headline: string | null;
  prompt: string | null;
  today: string;
  week: StreakDay[];
  goal: { type: GoalType; target: number; progress: number; met: boolean; label: string };
}

export interface ActivityItem { kind: string; title: string | null; link: string | null; occurred_at: string }

export interface EngagementSummary {
  name: string;
  streak: Streak;
  unread_notifications: number;
  recent_activity: ActivityItem[];
}

export interface RecItem {
  id: number; title: string; summary: string | null; category: string | null;
  difficulty: string; estimated_minutes: number; lesson_count: number;
  status: string; progress_percent: number; reason: string; signal: string;
  next_lesson?: { id: number; title: string; estimated_minutes: number } | null;
}

export interface RecSection { key: string; title: string; items: RecItem[] }

export interface Recommendations {
  next_step: {
    course_id: number; course_title: string; lesson_id: number; lesson_title: string;
    estimated_minutes: number; progress_percent: number;
  } | null;
  sections: RecSection[];
  has_activity: boolean;
  interest_options: string[];
}

export interface NotificationItem {
  id: number; category: string; rule: string; title: string; body: string;
  link: string | null; action_label: string | null; created_at: string; read: boolean;
}

export interface NotificationList { unread: number; items: NotificationItem[] }

export interface Preferences {
  timezone: string; reminder_hour: number; quiet_start_hour: number; quiet_end_hour: number;
  email_enabled: boolean; in_app_enabled: boolean;
  categories: Record<'learning' | 'milestones' | 'recommendations' | 'innovation', boolean>;
  goal_type: GoalType; goal_target: number; interests: string[];
  goal_options: { type: GoalType; target: number }[];
  system: { email_channel: boolean; in_app_channel: boolean; categories: Record<string, boolean> };
}

export interface Opportunity {
  id: number; title: string; how_might_we: string; closes_at: string | null;
  days_left: number | null; participated: boolean; is_illustrative: boolean; reason: string;
}

export interface Opportunities {
  challenges: Opportunity[]; ideas_submitted: number; last_idea_at: string | null;
  challenges_participated: number;
}

export type RecEvent = 'impression' | 'click' | 'dismiss';

export function recordRecEvents(events: { item_id: number; section: string; event: RecEvent }[]) {
  if (!events.length) return Promise.resolve();
  return api.post('/engagement/me/recommendations/events', { events }).catch(() => undefined);
}

export function goalText(goal: Streak['goal']): string {
  return `${goal.progress} of ${goal.target} ${goal.label} this week`;
}

export function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  const minutes = Math.round(diff / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? 'yesterday' : `${days} days ago`;
}

export const CATEGORY_LABELS: Record<string, { label: string; hint: string }> = {
  learning: { label: 'Learning reminders', hint: 'Unfinished lessons, missed days, courses waiting for you.' },
  milestones: { label: 'Milestones', hint: 'Streaks and completed courses.' },
  recommendations: { label: 'Recommendations', hint: 'New courses and refreshers picked for you.' },
  innovation: { label: 'Innovation', hint: 'New challenges, deadlines and idea prompts.' },
};
