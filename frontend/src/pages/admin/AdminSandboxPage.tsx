import { useCallback, useEffect, useState } from 'react';
import { Mail, RefreshCw, Webhook } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { OutboxMessage, WebhookEventLog } from '../../types/api';
import { formatDateTime } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, StatusBadge, TableSkeleton } from '../../components/ui';
import { Modal } from '../../components/Modal';

export function AdminSandboxPage() {
  const [tab, setTab] = useState<'outbox' | 'webhooks'>('outbox');
  const [outbox, setOutbox] = useState<OutboxMessage[]>([]);
  const [webhooks, setWebhooks] = useState<WebhookEventLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [previewMsg, setPreviewMsg] = useState<OutboxMessage | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [outRes, whRes] = await Promise.all([
        api.get<OutboxMessage[] | { items?: OutboxMessage[]; messages?: OutboxMessage[] }>('/admin/sandbox/outbox'),
        api.get<WebhookEventLog[] | { items?: WebhookEventLog[]; events?: WebhookEventLog[] }>('/admin/sandbox/webhooks'),
      ]);
      setOutbox(Array.isArray(outRes) ? outRes : outRes.items ?? outRes.messages ?? []);
      setWebhooks(Array.isArray(whRes) ? whRes : whRes.items ?? whRes.events ?? []);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <PageHeader
        eyebrow="Sandbox Diagnostics"
        title="Email Outbox & Webhook Log"
        description="Inspect captured transactional emails in a strictly sandboxed iframe and verify HMAC-SHA256 payment webhook deliveries."
        actions={
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#CFC7B8] bg-white px-3.5 py-2 text-xs font-semibold text-[#1B241E] hover:border-[#1F5C42]"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        }
      />

      <div className="mb-5 flex gap-2">
        <button
          type="button"
          onClick={() => setTab('outbox')}
          className={`inline-flex items-center gap-1.5 rounded-full border px-4 py-1.5 text-xs font-semibold ${
            tab === 'outbox' ? 'border-[#1F5C42] bg-[#1F5C42] text-white' : 'border-[#E4DFD5] bg-white text-[#5A655D]'
          }`}
        >
          <Mail className="h-3.5 w-3.5" /> Outbox ({outbox.length})
        </button>
        <button
          type="button"
          onClick={() => setTab('webhooks')}
          className={`inline-flex items-center gap-1.5 rounded-full border px-4 py-1.5 text-xs font-semibold ${
            tab === 'webhooks' ? 'border-[#1F5C42] bg-[#1F5C42] text-white' : 'border-[#E4DFD5] bg-white text-[#5A655D]'
          }`}
        >
          <Webhook className="h-3.5 w-3.5" /> Webhooks ({webhooks.length})
        </button>
      </div>

      {loading ? (
        <TableSkeleton rows={5} cols={4} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : tab === 'outbox' ? (
        outbox.length === 0 ? (
          <EmptyState icon={<Mail className="h-6 w-6" />} title="Outbox is empty" description="Order confirmations and RFQ alerts captured by the sandbox email adapter appear here." />
        ) : (
          <div className="editorial-card overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead className="border-b border-[#E4DFD5] bg-[#FAF8F4] text-xs font-semibold text-[#5A655D] uppercase">
                <tr>
                  <th className="px-4 py-3">Recipient</th>
                  <th className="px-4 py-3">Subject</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Sent At</th>
                  <th className="px-4 py-3 text-right">Preview</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ECE7DC]">
                {outbox.map((m, idx) => (
                  <tr key={m.id ?? idx} className="hover:bg-[#FAF8F4]">
                    <td className="px-4 py-3 font-medium text-[#1B241E]">{m.to_email}</td>
                    <td className="px-4 py-3 text-[#2C372F]">{m.subject}</td>
                    <td className="px-4 py-3">
                      <span className="rounded-full bg-[#F2EFE8] px-2 py-0.5 text-[11px] capitalize text-[#5A655D]">
                        {m.category || 'general'}
                      </span>
                    </td>
                    <td className="tabular-nums px-4 py-3 text-xs text-[#5A655D]">
                      {formatDateTime(m.sent_at || m.created_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => setPreviewMsg(m)}
                        className="rounded-lg border border-[#CFC7B8] bg-white px-2.5 py-1 text-xs font-semibold text-[#1F5C42] hover:border-[#1F5C42]"
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      ) : webhooks.length === 0 ? (
        <EmptyState icon={<Webhook className="h-6 w-6" />} title="No webhooks logged yet" description="Paying an invoice in sandbox mode triggers a real HMAC-SHA256 webhook logged here." />
      ) : (
        <div className="editorial-card overflow-x-auto">
          <table className="w-full min-w-[740px] text-left text-sm">
            <thead className="border-b border-[#E4DFD5] bg-[#FAF8F4] text-xs font-semibold text-[#5A655D] uppercase">
              <tr>
                <th className="px-4 py-3">Event ID</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Signature</th>
                <th className="px-4 py-3">Processed</th>
                <th className="px-4 py-3">Received</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ECE7DC]">
              {webhooks.map((w) => (
                <tr key={w.id} className="hover:bg-[#FAF8F4]">
                  <td className="tabular-nums px-4 py-3 font-mono text-xs text-[#1B241E]">{w.event_id}</td>
                  <td className="px-4 py-3 font-medium text-[#1F5C42]">{w.event_type}</td>
                  <td className="px-4 py-3">
                    <StatusBadge
                      status={w.signature_valid ? 'verified' : 'failed'}
                      labelOverride={w.signature_valid ? 'HMAC Valid' : 'Invalid'}
                    />
                  </td>
                  <td className="px-4 py-3"><StatusBadge status={w.processed_status} /></td>
                  <td className="tabular-nums px-4 py-3 text-xs text-[#5A655D]">{formatDateTime(w.received_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Strictly sandboxed preview — NEVER raw dangerouslySetInnerHTML */}
      <Modal
        open={Boolean(previewMsg)}
        onClose={() => setPreviewMsg(null)}
        title={previewMsg?.subject || 'Email Preview'}
        subtitle={`To: ${previewMsg?.to_email || ''} · Rendered in isolated sandbox frame`}
        size="lg"
      >
        {previewMsg?.html_body ? (
          <iframe
            title="Sandboxed email preview"
            sandbox=""
            srcDoc={previewMsg.html_body}
            className="h-96 w-full rounded-xl border border-[#E4DFD5] bg-white"
          />
        ) : (
          <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] p-4 font-sans text-sm text-[#1B241E]">
            {previewMsg?.text_body || '(Empty message body)'}
          </pre>
        )}
      </Modal>
    </div>
  );
}
