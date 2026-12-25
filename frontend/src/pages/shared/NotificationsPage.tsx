import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bell, CheckCheck, ExternalLink } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { NotificationItem, PaginatedResponse } from '../../types/api';
import { formatRelativeTime, safeInternalPath } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, TableSkeleton } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';

export function NotificationsPage() {
  const { setUnreadNotifications } = useAuth();
  const toast = useToast();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get<NotificationItem[] | PaginatedResponse<NotificationItem>>(
        `/notifications${unreadOnly ? '?unread_only=true' : ''}`,
      );
      const list = Array.isArray(res) ? res : res.items ?? [];
      setItems(list);
      const unreadCount = list.filter((n) => !n.is_read).length;
      if (!unreadOnly) setUnreadNotifications(unreadCount);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [unreadOnly, setUnreadNotifications]);

  useEffect(() => {
    void load();
  }, [load]);

  const markRead = async (id: number) => {
    try {
      await api.post(`/notifications/${id}/read`, {});
      await load();
    } catch (err) {
      toast.error('Could not mark notification read', errorMessage(err));
    }
  };

  const markAllRead = async () => {
    try {
      await api.post('/notifications/read-all', {});
      setUnreadNotifications(0);
      toast.success('All caught up');
      await load();
    } catch (err) {
      toast.error('Could not mark all read', errorMessage(err));
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Activity Feed"
        title="Notifications"
        description="Order status updates, RFQ quotes, payment confirmations, and direct supplier alerts."
        actions={
          <button
            type="button"
            onClick={() => void markAllRead()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#CFC7B8] bg-white px-3.5 py-2 text-xs font-semibold text-[#1B241E] hover:border-[#1F5C42]"
          >
            <CheckCheck className="h-4 w-4 text-[#1F5C42]" /> Mark all read
          </button>
        }
      />

      <div className="mb-4 flex gap-2">
        <button
          type="button"
          onClick={() => setUnreadOnly(false)}
          className={`rounded-full border px-3.5 py-1.5 text-xs font-medium ${
            !unreadOnly ? 'border-[#1F5C42] bg-[#1F5C42] text-white' : 'border-[#E4DFD5] bg-white text-[#5A655D]'
          }`}
        >
          All
        </button>
        <button
          type="button"
          onClick={() => setUnreadOnly(true)}
          className={`rounded-full border px-3.5 py-1.5 text-xs font-medium ${
            unreadOnly ? 'border-[#1F5C42] bg-[#1F5C42] text-white' : 'border-[#E4DFD5] bg-white text-[#5A655D]'
          }`}
        >
          Unread only
        </button>
      </div>

      {loading ? (
        <TableSkeleton rows={5} cols={3} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Bell className="h-6 w-6" />}
          title={unreadOnly ? 'No unread notifications' : 'No notifications yet'}
          description="Updates on your purchase orders, quotes, and invoices will appear here."
        />
      ) : (
        <div className="editorial-card divide-y divide-[#ECE7DC] overflow-hidden">
          {items.map((n) => {
            const unread = !n.is_read;
            return (
              <div
                key={n.id}
                className={`flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5 ${
                  unread ? 'bg-[#F5F9F6]' : 'bg-white'
                }`}
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    {unread && <span className="h-2 w-2 rounded-full bg-[#C45A2C]" aria-label="Unread" />}
                    <p className="text-sm font-semibold text-[#1B241E]">{n.title}</p>
                    <span className="rounded-full bg-[#F2EFE8] px-2 py-0.5 text-[10px] font-medium capitalize text-[#5A655D]">
                      {n.category}
                    </span>
                    <span className="text-xs text-[#869087]">{formatRelativeTime(n.created_at)}</span>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-[#5A655D]">{n.body}</p>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  {n.link_url && (
                    <Link
                      to={safeInternalPath(n.link_url)}
                      onClick={() => unread && void markRead(n.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#E4DFD5] bg-white px-3 py-1.5 text-xs font-medium text-[#1F5C42] hover:border-[#1F5C42]"
                    >
                      Open <ExternalLink className="h-3 w-3" />
                    </Link>
                  )}
                  {unread && (
                    <button
                      type="button"
                      onClick={() => void markRead(n.id)}
                      className="rounded-lg bg-[#E8F1EC] px-3 py-1.5 text-xs font-semibold text-[#1F5C42] hover:bg-[#D5E6DC]"
                    >
                      Mark read
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
