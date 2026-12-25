import { useCallback, useEffect, useState } from 'react';
import { FileText, Send } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { PaginatedResponse, Rfq } from '../../types/api';
import { centsToDollarsInput, dollarsInputToCents, formatDate, formatMoney } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, StatusBadge, TableSkeleton } from '../../components/ui';
import { Modal } from '../../components/Modal';
import { useToast } from '../../context/ToastContext';

export function SupplierRfqsPage() {
  const toast = useToast();
  const [rfqs, setRfqs] = useState<Rfq[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [activeRfq, setActiveRfq] = useState<Rfq | null>(null);
  const [itemPrices, setItemPrices] = useState<Record<number, string>>({});
  const [deliveryFee, setDeliveryFee] = useState('0.00');
  const [taxAmount, setTaxAmount] = useState('0.00');
  const [leadDays, setLeadDays] = useState('2');
  const [validUntil, setValidUntil] = useState('');
  const [message, setMessage] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get<Rfq[] | PaginatedResponse<Rfq>>('/rfqs');
      setRfqs(Array.isArray(res) ? res : res.items ?? []);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const openQuoteModal = async (rfq: Rfq) => {
    try {
      const detail = await api.get<Rfq>(`/rfqs/${rfq.id}`);
      setActiveRfq(detail);
      const prices: Record<number, string> = {};
      detail.items.forEach((it) => {
        if (!it.id) return;
        const existingItem = detail.my_quote?.items?.find((qi) => qi.rfq_item_id === it.id);
        prices[it.id] = existingItem
          ? centsToDollarsInput(existingItem.unit_price_cents)
          : it.target_unit_price_cents
            ? centsToDollarsInput(it.target_unit_price_cents)
            : '';
      });
      setItemPrices(prices);
      setDeliveryFee(centsToDollarsInput(detail.my_quote?.delivery_fee_cents ?? 0) || '0.00');
      setTaxAmount(centsToDollarsInput(detail.my_quote?.tax_cents ?? 0) || '0.00');
      setLeadDays(String(detail.my_quote?.lead_time_days ?? 2));
      setValidUntil(detail.my_quote?.valid_until || '');
      setMessage(detail.my_quote?.message || '');
    } catch (err) {
      toast.error('Could not load RFQ details', errorMessage(err));
    }
  };

  const handleSubmitQuote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeRfq) return;
    const payloadItems = activeRfq.items
      .filter((it) => it.id !== undefined)
      .map((it) => ({
        rfq_item_id: it.id!,
        unit_price_cents: dollarsInputToCents(itemPrices[it.id!] || '0'),
        qty: it.qty,
      }));
    if (payloadItems.some((x) => x.unit_price_cents <= 0)) {
      toast.error('Enter a valid unit price for every line item');
      return;
    }
    setSubmitting(true);
    try {
      await api.post(`/rfqs/${activeRfq.id}/quotes`, {
        items: payloadItems,
        delivery_fee_cents: dollarsInputToCents(deliveryFee),
        tax_cents: dollarsInputToCents(taxAmount),
        lead_time_days: Math.max(0, Number.parseInt(leadDays, 10) || 2),
        valid_until: validUntil || null,
        message: message.trim(),
      });
      toast.success('Quote submitted', `Sent proposal for ${activeRfq.rfq_number}.`);
      setActiveRfq(null);
      await load();
    } catch (err) {
      toast.error('Could not submit quote', errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Quote Inbox"
        title="Open & Targeted RFQs"
        description="Respond to restaurant volume quote requests with itemized pricing, delivery terms, and lead time commitments."
      />

      {loading ? (
        <TableSkeleton rows={5} cols={5} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : rfqs.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-6 w-6" />}
          title="No RFQs available"
          description="When restaurants publish open or direct quote requests, they will appear here."
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {rfqs.map((rfq) => {
            const canQuote = rfq.status === 'open' || rfq.status === 'quoted';
            return (
              <article key={rfq.id} className="editorial-card flex flex-col p-5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="tabular-nums text-xs font-semibold text-[#C45A2C]">{rfq.rfq_number}</p>
                    <h2 className="font-display mt-0.5 text-lg font-semibold text-[#1B241E]">{rfq.title}</h2>
                  </div>
                  <StatusBadge status={rfq.status} />
                </div>
                <p className="mt-1 text-xs text-[#5A655D]">
                  {rfq.restaurant_name || 'Restaurant Buyer'} · Needed by {formatDate(rfq.needed_by_date)}
                </p>
                {rfq.description && <p className="mt-2 line-clamp-2 text-xs text-[#2C372F]">{rfq.description}</p>}

                <div className="mt-4 flex items-center justify-between border-t border-[#ECE7DC] pt-3.5 text-xs">
                  <span className="tabular-nums text-[#5A655D]">
                    {rfq.item_count ?? rfq.items?.length ?? 0} line item(s)
                    {rfq.my_quote ? ` · My quote: ${formatMoney(rfq.my_quote.total_cents)}` : ''}
                  </span>
                  {canQuote && (
                    <button
                      type="button"
                      onClick={() => void openQuoteModal(rfq)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#1F5C42] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#174732]"
                    >
                      <Send className="h-3.5 w-3.5" />
                      {rfq.my_quote ? 'Revise Quote' : 'Submit Quote'}
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}

      <Modal
        open={Boolean(activeRfq)}
        onClose={() => setActiveRfq(null)}
        title={`Quote for ${activeRfq?.rfq_number || ''}`}
        subtitle={activeRfq?.title}
        size="lg"
      >
        <form onSubmit={handleSubmitQuote} className="space-y-4">
          <div className="space-y-2.5">
            <p className="text-xs font-semibold uppercase tracking-[0.06em] text-[#5A655D]">Itemized Unit Pricing</p>
            {(activeRfq?.items ?? []).map((it) => (
              <div key={it.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] p-3">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-[#1B241E]">{it.product_name}</p>
                  <p className="tabular-nums text-xs text-[#5A655D]">
                    {it.qty} {it.unit}
                    {it.target_unit_price_cents ? ` · Buyer target ${formatMoney(it.target_unit_price_cents)}` : ''}
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="text-xs text-[#5A655D]">$</span>
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    required
                    value={it.id ? itemPrices[it.id] || '' : ''}
                    onChange={(e) => {
                      if (!it.id) return;
                      setItemPrices((prev) => ({ ...prev, [it.id!]: e.target.value }));
                    }}
                    placeholder="0.00"
                    className="tabular-nums w-24 rounded-lg border border-[#DDD6C7] bg-white px-2.5 py-1.5 text-sm"
                  />
                  <span className="text-xs text-[#5A655D]">/ {it.unit}</span>
                </div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-semibold">Delivery Fee ($)</label>
              <input type="number" step="0.01" min="0" value={deliveryFee} onChange={(e) => setDeliveryFee(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Est. Tax ($)</label>
              <input type="number" step="0.01" min="0" value={taxAmount} onChange={(e) => setTaxAmount(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Lead Days</label>
              <input type="number" min="0" max="60" value={leadDays} onChange={(e) => setLeadDays(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Valid Until</label>
              <input type="date" value={validUntil} onChange={(e) => setValidUntil(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold">Notes / Terms</label>
            <textarea rows={2} value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Harvest freshness window, minimum commitment, substitution options…" className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm" />
          </div>

          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setActiveRfq(null)} className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm">
              Cancel
            </button>
            <button type="submit" disabled={submitting} className="rounded-xl bg-[#1F5C42] px-5 py-2 text-sm font-semibold text-white disabled:opacity-50">
              {submitting ? 'Submitting…' : 'Send Quote'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
