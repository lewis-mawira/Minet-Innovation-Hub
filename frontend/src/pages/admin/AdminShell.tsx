import { ReactNode } from 'react';
import { NavLink } from 'react-router-dom';
import { PageHeader } from '../../components/PageHeader';

const TABS = [
  { to: '/admin', label: 'Overview', end: true },
  { to: '/admin/users', label: 'Users' },
  { to: '/admin/activity', label: 'Activity' },
  { to: '/admin/ideas', label: 'Ideas' },
];

export function AdminShell({ children, title = 'Admin console', subtitle = 'Monitor what people are doing and manage who can sign in.',
  back }: { children: ReactNode; title?: string; subtitle?: string; back?: { to: string; label: string } }) {
  return (
    <>
      <PageHeader title={title} subtitle={subtitle} back={back} />
      <nav className="admintabs" aria-label="Admin sections">
        {TABS.map((t) => (
          <NavLink key={t.to} to={t.to} end={t.end} className={({ isActive }) => `admintab ${isActive ? 'is-active' : ''}`}>{t.label}</NavLink>
        ))}
      </nav>
      {children}
    </>
  );
}
