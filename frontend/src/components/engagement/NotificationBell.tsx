import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Bell, Check, Settings } from 'lucide-react';
import { api } from '../../api/client';
import { timeAgo, type NotificationItem, type NotificationList } from '../../api/engagement';

const POLL_MS = 60_000;

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<NotificationList | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  const load = useCallback(() => {
    api.get<NotificationList>('/engagement/me/notifications?limit=8')
      .then(setData).catch(() => undefined);
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [load]);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', esc); };
  }, [open]);

  async function openItem(item: NotificationItem) {
    setOpen(false);
    await api.post(`/engagement/me/notifications/${item.id}/click`).catch(() => undefined);
    load();
    if (item.link) navigate(item.link);
  }

  async function markAll() {
    await api.post('/engagement/me/notifications/read-all').catch(() => undefined);
    load();
  }

  const unread = data?.unread ?? 0;
  return (
    <div className="bell" ref={ref}>
      <button type="button" className="bell__btn" aria-haspopup="true" aria-expanded={open}
              aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
              onClick={() => { setOpen((v) => !v); if (!open) load(); }}>
        <Bell size={18} strokeWidth={1.7} />
        {unread > 0 && <span className="bell__count">{unread > 9 ? '9+' : unread}</span>}
      </button>
      {open && (
        <div className="bell__panel" role="dialog" aria-label="Notifications">
          <div className="bell__head">
            <strong>Notifications</strong>
            <div className="bell__head-actions">
              {unread > 0 && (
                <button type="button" className="linkbtn" onClick={() => void markAll()}>
                  <Check size={13} /> Mark all as read
                </button>
              )}
              <Link to="/notifications/preferences" className="icon-btn" aria-label="Notification preferences"
                    onClick={() => setOpen(false)}>
                <Settings size={15} />
              </Link>
            </div>
          </div>
          {!data?.items.length ? (
            <p className="bell__empty">You're all caught up.</p>
          ) : (
            <ul className="bell__list">
              {data.items.map((item) => (
                <li key={item.id}>
                  <button type="button" className={`notif ${item.read ? '' : 'is-unread'}`}
                          onClick={() => void openItem(item)}>
                    <span className={`notif__dot notif__dot--${item.category}`} aria-hidden="true" />
                    <span className="notif__body">
                      <strong>{item.title}</strong>
                      <span>{item.body}</span>
                      <em>{timeAgo(item.created_at)}</em>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <Link to="/notifications" className="bell__all" onClick={() => setOpen(false)}>
            See all notifications
          </Link>
        </div>
      )}
    </div>
  );
}
