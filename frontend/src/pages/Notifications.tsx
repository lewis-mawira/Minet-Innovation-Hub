import { useNavigate } from 'react-router-dom';
import { Check, Settings } from 'lucide-react';
import { Link } from 'react-router-dom';
import { api, useApi } from '../api/client';
import { timeAgo, type NotificationItem, type NotificationList } from '../api/engagement';
import { PageHeader } from '../components/PageHeader';
import { ErrorMsg, Loading } from '../components/Bits';

export function Notifications() {
  const { data, error, loading, reload } = useApi<NotificationList>('/engagement/me/notifications?limit=100');
  const navigate = useNavigate();

  async function open(item: NotificationItem) {
    await api.post(`/engagement/me/notifications/${item.id}/click`).catch(() => undefined);
    if (item.link) navigate(item.link); else reload();
  }

  async function markRead(item: NotificationItem) {
    await api.post(`/engagement/me/notifications/${item.id}/read`).catch(() => undefined);
    reload();
  }

  async function markAll() {
    await api.post('/engagement/me/notifications/read-all').catch(() => undefined);
    reload();
  }

  return (
    <>
      <PageHeader title="Notifications" />
      <div className="notifpage__bar">
        <span className="small muted">{data ? `${data.unread} unread` : ''}</span>
        <div className="notifpage__actions">
          {data && data.unread > 0 && (
            <button type="button" className="btn btn--outline btn--compact" onClick={() => void markAll()}>
              <Check size={14} /> Mark all as read
            </button>
          )}
          <Link to="/notifications/preferences" className="btn btn--outline btn--compact">
            <Settings size={14} /> Preferences
          </Link>
        </div>
      </div>
      {error && <ErrorMsg text={error} />}
      {loading && !data && <Loading />}
      {data && data.items.length === 0 && (
        <div className="card empty"><strong>You're all caught up.</strong>
</div>
      )}
      {data && data.items.length > 0 && (
        <ul className="card notifpage">
          {data.items.map((item) => (
            <li key={item.id} className={item.read ? '' : 'is-unread'}>
              <span className={`notif__dot notif__dot--${item.category}`} aria-hidden="true" />
              <div className="notifpage__body">
                <strong>{item.title}</strong>
                <p>{item.body}</p>
                <span className="small muted">{timeAgo(item.created_at)} &bull; {item.category}</span>
              </div>
              <div className="notifpage__item-actions">
                {item.link && (
                  <button type="button" className="btn btn--primary btn--compact" onClick={() => void open(item)}>
                    {item.action_label || 'Open'}
                  </button>
                )}
                {!item.read && (
                  <button type="button" className="linkbtn" onClick={() => void markRead(item)}>Mark as read</button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
