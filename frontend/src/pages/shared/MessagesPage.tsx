import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { MessageSquare, Plus, Send } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { MessageThread, PaginatedResponse, SupplierProfile } from '../../types/api';
import { formatDateTime, formatRelativeTime } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, TableSkeleton } from '../../components/ui';
import { Modal } from '../../components/Modal';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';

export function MessagesPage() {
  const { user, setUnreadMessages } = useAuth();
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedParam = Number(searchParams.get('thread')) || null;

  const [threads, setThreads] = useState<MessageThread[]>([]);
  const [activeThread, setActiveThread] = useState<MessageThread | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [replyBody, setReplyBody] = useState('');
  const [sending, setSending] = useState(false);

  const [newOpen, setNewOpen] = useState(false);
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([]);
  const [targetSupplierId, setTargetSupplierId] = useState('');
  const [newSubject, setNewSubject] = useState('');
  const [newBody, setNewBody] = useState('');

  const loadThreads = useCallback(async () => {
    setError('');
    try {
      const res = await api.get<MessageThread[] | PaginatedResponse<MessageThread>>('/messages/threads');
      const items = Array.isArray(res) ? res : res.items ?? [];
      setThreads(items);
      const unread = items.reduce((s, t) => s + (t.unread_count ?? 0), 0);
      setUnreadMessages(unread);
      if (!selectedParam && items.length > 0) {
        setSearchParams({ thread: String(items[0].id) }, { replace: true });
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [selectedParam, setSearchParams, setUnreadMessages]);

  const loadThreadDetail = useCallback(async (threadId: number) => {
    try {
      const detail = await api.get<MessageThread>(`/messages/threads/${threadId}`);
      setActiveThread(detail);
    } catch (err) {
      toast.error('Could not load conversation', errorMessage(err));
    }
  }, [toast]);

  useEffect(() => {
    void loadThreads();
  }, [loadThreads]);

  useEffect(() => {
    if (selectedParam) {
      void loadThreadDetail(selectedParam);
    }
  }, [selectedParam, loadThreadDetail]);

  useEffect(() => {
    if (user?.role === 'restaurant' && newOpen && suppliers.length === 0) {
      api
        .get<PaginatedResponse<SupplierProfile>>('/suppliers?page_size=50')
        .then((res) => setSuppliers(res.items ?? []))
        .catch((err) => {
          console.warn('Failed to load suppliers for new message thread:', err);
        });
    }
  }, [user?.role, newOpen, suppliers.length]);

  const handleSendReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeThread || !replyBody.trim()) return;
    setSending(true);
    try {
      await api.post(`/messages/threads/${activeThread.id}/messages`, { body: replyBody.trim() });
      setReplyBody('');
      await loadThreadDetail(activeThread.id);
      await loadThreads();
    } catch (err) {
      toast.error('Failed to send message', errorMessage(err));
    } finally {
      setSending(false);
    }
  };

  const handleNewThread = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetSupplierId || !newSubject.trim() || !newBody.trim()) return;
    setSending(true);
    try {
      const created = await api.post<MessageThread>('/messages/threads', {
        supplier_id: Number(targetSupplierId),
        subject: newSubject.trim(),
        body: newBody.trim(),
      });
      setNewOpen(false);
      setNewSubject('');
      setNewBody('');
      setSearchParams({ thread: String(created.id) });
      await loadThreads();
      await loadThreadDetail(created.id);
      toast.success('Conversation started');
    } catch (err) {
      toast.error('Could not create thread', errorMessage(err));
    } finally {
      setSending(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Direct Line"
        title="Messages"
        description="Coordinate harvest updates, substitutions, and delivery windows directly inside your threaded inbox."
        actions={
          user?.role === 'restaurant' ? (
            <button
              type="button"
              onClick={() => setNewOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#1F5C42] px-4 py-2.5 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
            >
              <Plus className="h-4 w-4" /> New Thread
            </button>
          ) : undefined
        }
      />

      {loading ? (
        <TableSkeleton rows={5} cols={3} />
      ) : error ? (
        <ErrorState message={error} onRetry={loadThreads} />
      ) : threads.length === 0 ? (
        <EmptyState
          icon={<MessageSquare className="h-6 w-6" />}
          title="Inbox is quiet"
          description="Start a conversation from any supplier storefront, product page, or purchase order."
        />
      ) : (
        <div className="editorial-card grid min-h-[520px] grid-cols-1 overflow-hidden md:grid-cols-12">
          {/* Thread List */}
          <aside className="max-h-[340px] overflow-y-auto border-b border-[#E4DFD5] bg-[#FAF8F4] md:col-span-4 md:max-h-[600px] md:border-r md:border-b-0">
            <ul className="divide-y divide-[#ECE7DC]">
              {threads.map((t) => {
                const isSelected = activeThread?.id === t.id || selectedParam === t.id;
                const counterparty = user?.role === 'supplier' ? t.restaurant_name : t.supplier_name;
                return (
                  <li key={t.id}>
                    <button
                      type="button"
                      onClick={() => setSearchParams({ thread: String(t.id) })}
                      className={`w-full px-4 py-3.5 text-left transition ${
                        isSelected ? 'bg-[#E8F1EC]' : 'hover:bg-[#F2EFE8]'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="truncate text-sm font-semibold text-[#1B241E]">{counterparty || t.subject}</p>
                        <span className="shrink-0 text-[10px] text-[#5A655D]">{formatRelativeTime(t.last_message_at)}</span>
                      </div>
                      <p className="mt-0.5 truncate text-xs font-medium text-[#1F5C42]">{t.subject}</p>
                      {t.last_message_preview && (
                        <p className="mt-1 truncate text-xs text-[#5A655D]">{t.last_message_preview}</p>
                      )}
                      {(t.unread_count ?? 0) > 0 && (
                        <span className="tabular-nums mt-1.5 inline-flex rounded-full bg-[#C45A2C] px-2 py-0.5 text-[10px] font-bold text-white">
                          {t.unread_count} unread
                        </span>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          </aside>

          {/* Active Conversation */}
          <section className="flex flex-col md:col-span-8">
            {activeThread ? (
              <>
                <div className="border-b border-[#E4DFD5] bg-white px-5 py-4">
                  <h2 className="font-display text-lg font-semibold text-[#1B241E]">{activeThread.subject}</h2>
                  <p className="text-xs text-[#5A655D]">
                    {activeThread.restaurant_name} ↔ {activeThread.supplier_name}
                    {activeThread.po_number ? ` · ${activeThread.po_number}` : ''}
                  </p>
                </div>

                <div className="flex-1 space-y-3.5 overflow-y-auto bg-[#FAF8F4]/60 p-5">
                  {(activeThread.messages ?? []).map((m) => {
                    const mine = m.sender_user_id === user?.id;
                    return (
                      <div key={m.id} className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
                        <div
                          className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-xs ${
                            mine
                              ? 'bg-[#1F5C42] text-[#FAF8F4]'
                              : 'border border-[#E4DFD5] bg-white text-[#1B241E]'
                          }`}
                        >
                          <p className={`mb-1 text-[10px] font-semibold uppercase tracking-[0.06em] ${mine ? 'text-[#DCE8E0]' : 'text-[#5A655D]'}`}>
                            {m.sender_name || m.sender_role} · {formatDateTime(m.created_at)}
                          </p>
                          <p className="whitespace-pre-wrap">{m.body}</p>
                        </div>
                      </div>
                    );
                  })}
                </div>

                <form onSubmit={handleSendReply} className="flex items-end gap-2 border-t border-[#E4DFD5] bg-white p-4">
                  <textarea
                    rows={2}
                    required
                    value={replyBody}
                    onChange={(e) => setReplyBody(e.target.value)}
                    placeholder="Write a reply…"
                    aria-label="Reply message"
                    className="flex-1 resize-none rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={sending || !replyBody.trim()}
                    className="inline-flex h-11 items-center gap-1.5 rounded-xl bg-[#1F5C42] px-4 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732] disabled:opacity-45"
                  >
                    <Send className="h-4 w-4" /> Send
                  </button>
                </form>
              </>
            ) : (
              <div className="flex flex-1 items-center justify-center p-8 text-sm text-[#5A655D]">
                Select a conversation thread to view messages.
              </div>
            )}
          </section>
        </div>
      )}

      <Modal open={newOpen} onClose={() => setNewOpen(false)} title="Start New Conversation">
        <form onSubmit={handleNewThread} className="space-y-4">
          <div>
            <label htmlFor="new-msg-sup" className="mb-1 block text-xs font-semibold text-[#1B241E]">Supplier *</label>
            <select
              id="new-msg-sup"
              required
              value={targetSupplierId}
              onChange={(e) => setTargetSupplierId(e.target.value)}
              className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm"
            >
              <option value="">Choose a supplier…</option>
              {suppliers.map((s) => (
                <option key={s.id} value={s.id}>{s.business_name}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="new-msg-subj" className="mb-1 block text-xs font-semibold text-[#1B241E]">Subject *</label>
            <input
              id="new-msg-subj"
              required
              value={newSubject}
              onChange={(e) => setNewSubject(e.target.value)}
              placeholder="e.g. Friday morning dock window"
              className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="new-msg-body" className="mb-1 block text-xs font-semibold text-[#1B241E]">Message *</label>
            <textarea
              id="new-msg-body"
              required
              rows={4}
              value={newBody}
              onChange={(e) => setNewBody(e.target.value)}
              className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setNewOpen(false)} className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm">
              Cancel
            </button>
            <button type="submit" disabled={sending} className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4]">
              Start Thread
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
