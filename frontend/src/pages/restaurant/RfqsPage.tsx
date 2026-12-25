import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, FileText, Plus, Trash2 } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { PaginatedResponse, Rfq, RfqQuote, SupplierProfile } from '../../types/api';
import { centsToDollarsInput, dollarsInputToCents, formatDate, formatMoney } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, RatingStars, StatusBadge, TableSkeleton } from '../../components/ui';
import { Modal } from '../../components/Modal';
import { useToast } from '../../context/ToastContext';

interface DraftRfqItem {
  product_name: string;
  unit: string;
  qty: number;
  target_dollars: string;
  notes: string;
}

export function RfqsPage() {
  const [searchParams] = useSearchParams();
  const toast = useToast();
  const navigate = useNavigate();

  const [rfqs, setRfqs] = useState<Rfq[]>([]);
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const preselectSupplier = searchParams.get('supplier') || '';
  const [createOpen, setCreateOpen] = useState(Boolean(preselectSupplier));
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [targetSupplierId, setTargetSupplierId] = useState(preselectSupplier);
  const [neededBy, setNeededBy] = useState('');
  const [items, setItems] = useState<DraftRfqItem[]>([
    { product_name: '', unit: 'case', qty: 5, target_dollars: '', notes: '' },
  ]);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [rfqRes, supRes] = await Promise.all([
        api.get<PaginatedResponse<Rfq> | Rfq[]>('/rfqs'),
        api.get<PaginatedResponse<SupplierProfile>>('/suppliers?page_size=50'),
      ]);
      setRfqs(Array.isArray(rfqRes) ? rfqRes : rfqRes.items ?? []);
      setSuppliers(supRes.items ?? []);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const validItems = items.filter((it) => it.product_name.trim() && it.qty >= 1);
    if (!validItems.length) {
      toast.error('Add at least one line item');
      return;
    }
    setSaving(true);
    try {
      const created = await api.post<Rfq>('/rfqs', {
        title: title.trim(),
        description: description.trim(),
        target_supplier_id: targetSupplierId ? Number(targetSupplierId) : null,
        needed_by_date: neededBy || null,
        items: validItems.map((it) => ({
          product_name: it.product_name.trim(),
          unit: it.unit.trim() || 'case',
          qty: Number(it.qty),
          target_unit_price_cents: it.target_dollars ? dollarsInputToCents(it.target_dollars) : null,
          notes: it.notes.trim(),
        })),
      });
      toast.success('RFQ published', created.rfq_number);
      setCreateOpen(false);
      navigate(`/rfqs/${created.id}`);
    } catch (err) {
      toast.error('Could not create RFQ', errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Custom Sourcing"
        title="Requests for Quote (RFQ)"
        description="Post open marketplace or supplier-specific quote requests, compare itemized bids side-by-side, and convert winning quotes directly into POs."
        actions={
          <button
            type="button"
            onClick={() => setCreateOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#1F5C42] px-4 py-2.5 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
          >
            <Plus className="h-4 w-4" /> New RFQ
          </button>
        }
      />

      {loading ? (
        <TableSkeleton rows={5} cols={5} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : rfqs.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-6 w-6" />}
          title="No quote requests yet"
          description="Request custom pricing for seasonal menus, private events, or standing weekly volume."
          action={
            <button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4]"
            >
              Create your first RFQ
            </button>
          }
        />
      ) : (
        <div className="editorial-card overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="border-b border-[#E4DFD5] bg-[#FAF8F4] text-xs font-semibold text-[#5A655D] uppercase">
              <tr>
                <th className="px-4 py-3">RFQ #</th>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Scope</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Quotes</th>
                <th className="px-4 py-3">Needed By</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ECE7DC]">
              {rfqs.map((rfq) => (
                <tr key={rfq.id} className="hover:bg-[#FAF8F4]">
                  <td className="px-4 py-3.5">
                    <Link to={`/rfqs/${rfq.id}`} className="tabular-nums font-semibold text-[#1F5C42] hover:underline">
                      {rfq.rfq_number}
                    </Link>
                  </td>
                  <td className="px-4 py-3.5 font-medium text-[#1B241E]">
                    <Link to={`/rfqs/${rfq.id}`} className="hover:text-[#1F5C42]">{rfq.title}</Link>
                  </td>
                  <td className="px-4 py-3.5 text-xs text-[#5A655D]">
                    {rfq.target_supplier_name || 'Open marketplace'}
                  </td>
                  <td className="px-4 py-3.5"><StatusBadge status={rfq.status} /></td>
                  <td className="tabular-nums px-4 py-3.5 text-right font-semibold">
                    {rfq.quote_count ?? rfq.quotes?.length ?? 0}
                  </td>
                  <td className="tabular-nums px-4 py-3.5 text-[#5A655D]">{formatDate(rfq.needed_by_date)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create Request for Quote" size="lg">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label htmlFor="rfq-title" className="mb-1 block text-xs font-semibold text-[#1B241E]">Title *</label>
            <input
              id="rfq-title"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Spring Tasting Menu Heirloom Produce"
              className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm"
            />
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="rfq-supplier" className="mb-1 block text-xs font-semibold text-[#1B241E]">
                Target Supplier (optional)
              </label>
              <select
                id="rfq-supplier"
                value={targetSupplierId}
                onChange={(e) => setTargetSupplierId(e.target.value)}
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm"
              >
                <option value="">Open to all verified suppliers</option>
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>{s.business_name}</option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="rfq-needed" className="mb-1 block text-xs font-semibold text-[#1B241E]">Needed By</label>
              <input
                id="rfq-needed"
                type="date"
                value={neededBy}
                onChange={(e) => setNeededBy(e.target.value)}
                className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label htmlFor="rfq-desc" className="mb-1 block text-xs font-semibold text-[#1B241E]">Details / Specs</label>
            <textarea
              id="rfq-desc"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Quality grade, organic preference, delivery window…"
              className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm"
            />
          </div>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <p className="text-xs font-semibold text-[#1B241E] uppercase tracking-[0.06em]">Requested Line Items</p>
              <button
                type="button"
                onClick={() => setItems((prev) => [...prev, { product_name: '', unit: 'case', qty: 1, target_dollars: '', notes: '' }])}
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#1F5C42] hover:underline"
              >
                <Plus className="h-3.5 w-3.5" /> Add item
              </button>
            </div>
            <div className="space-y-2.5">
              {items.map((it, idx) => (
                <div key={idx} className="grid grid-cols-12 items-center gap-2 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] p-2.5">
                  <input
                    required
                    value={it.product_name}
                    onChange={(e) => setItems((prev) => prev.map((x, i) => (i === idx ? { ...x, product_name: e.target.value } : x)))}
                    placeholder="Item name"
                    className="col-span-12 rounded-lg border border-[#DDD6C7] bg-white px-2.5 py-1.5 text-xs sm:col-span-5"
                  />
                  <input
                    type="number"
                    min={1}
                    required
                    value={it.qty}
                    onChange={(e) => setItems((prev) => prev.map((x, i) => (i === idx ? { ...x, qty: Number(e.target.value) || 1 } : x)))}
                    placeholder="Qty"
                    className="tabular-nums col-span-4 rounded-lg border border-[#DDD6C7] bg-white px-2.5 py-1.5 text-xs sm:col-span-2"
                  />
                  <input
                    required
                    value={it.unit}
                    onChange={(e) => setItems((prev) => prev.map((x, i) => (i === idx ? { ...x, unit: e.target.value } : x)))}
                    placeholder="Unit"
                    className="col-span-4 rounded-lg border border-[#DDD6C7] bg-white px-2.5 py-1.5 text-xs sm:col-span-2"
                  />
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={it.target_dollars}
                    onChange={(e) => setItems((prev) => prev.map((x, i) => (i === idx ? { ...x, target_dollars: e.target.value } : x)))}
                    placeholder="Target $"
                    className="tabular-nums col-span-3 rounded-lg border border-[#DDD6C7] bg-white px-2 py-1.5 text-xs sm:col-span-2"
                  />
                  <button
                    type="button"
                    disabled={items.length <= 1}
                    onClick={() => setItems((prev) => prev.filter((_, i) => i !== idx))}
                    aria-label="Remove item"
                    className="col-span-1 flex justify-center text-[#8F2D22] disabled:opacity-30"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setCreateOpen(false)} className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm">
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-xl bg-[#1F5C42] px-5 py-2 text-sm font-semibold text-[#FAF8F4] disabled:opacity-50"
            >
              {saving ? 'Publishing…' : 'Publish RFQ'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

export function RfqDetailPage() {
  const { id } = useParams();
  const toast = useToast();
  const navigate = useNavigate();

  const [rfq, setRfq] = useState<Rfq | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError('');
    try {
      const data = await api.get<Rfq>(`/rfqs/${id}`);
      setRfq(data);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleAccept = async (quote: RfqQuote) => {
    if (!rfq) return;
    setBusy(true);
    try {
      const res = await api.post<{ order?: { id: number; po_number?: string }; created_order_id?: number; id?: number }>(
        `/rfqs/${rfq.id}/quotes/${quote.id}/accept`,
        {},
      );
      const orderId = res.order?.id ?? res.created_order_id;
      toast.success('Quote accepted!', `Purchase order created with ${quote.supplier_name || 'supplier'}.`);
      if (orderId) navigate(`/orders/${orderId}`);
      else await load();
    } catch (err) {
      toast.error('Could not accept quote', errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handleCancel = async () => {
    if (!rfq) return;
    setBusy(true);
    try {
      await api.post(`/rfqs/${rfq.id}/cancel`, {});
      toast.info('RFQ cancelled');
      await load();
    } catch (err) {
      toast.error('Could not cancel RFQ', errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  if (loading) return <TableSkeleton rows={5} cols={4} />;
  if (error || !rfq) return <ErrorState message={error || 'RFQ not found.'} onRetry={load} />;

  const quotes = rfq.quotes ?? [];

  return (
    <div>
      <Link to="/rfqs" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-[#5A655D] hover:text-[#1F5C42]">
        <ArrowLeft className="h-4 w-4" /> Back to RFQs
      </Link>

      <PageHeader
        eyebrow={`${rfq.rfq_number} · ${rfq.target_supplier_name || 'Open Marketplace'}`}
        title={rfq.title}
        description={rfq.description || `Needed by ${formatDate(rfq.needed_by_date)}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={rfq.status} />
            {rfq.created_order_id && (
              <Link
                to={`/orders/${rfq.created_order_id}`}
                className="rounded-xl bg-[#1F5C42] px-3.5 py-2 text-xs font-semibold text-[#FAF8F4]"
              >
                View Created PO
              </Link>
            )}
            {(rfq.status === 'open' || rfq.status === 'quoted') && (
              <button
                type="button"
                disabled={busy}
                onClick={handleCancel}
                className="rounded-xl border border-[#E6C0BA] bg-white px-3.5 py-2 text-xs font-medium text-[#8F2D22]"
              >
                Cancel RFQ
              </button>
            )}
          </div>
        }
      />

      {/* Requested Line Items */}
      <section className="editorial-card mb-6 overflow-hidden">
        <div className="border-b border-[#E4DFD5] bg-[#FAF8F4] px-5 py-3">
          <h2 className="font-display text-lg font-semibold text-[#1B241E]">Requested Items</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-left text-sm">
            <thead className="border-b border-[#ECE7DC] text-xs text-[#5A655D]">
              <tr>
                <th className="px-5 py-2.5">Product</th>
                <th className="px-4 py-2.5 text-right">Quantity</th>
                <th className="px-4 py-2.5 text-right">Target Unit Price</th>
                <th className="px-5 py-2.5">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ECE7DC]">
              {rfq.items.map((it, idx) => (
                <tr key={it.id ?? idx}>
                  <td className="px-5 py-3 font-medium text-[#1B241E]">{it.product_name}</td>
                  <td className="tabular-nums px-4 py-3 text-right">{it.qty} {it.unit}</td>
                  <td className="tabular-nums px-4 py-3 text-right text-[#5A655D]">
                    {it.target_unit_price_cents ? formatMoney(it.target_unit_price_cents) : '—'}
                  </td>
                  <td className="px-5 py-3 text-xs text-[#5A655D]">{it.notes || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Quote Comparison Matrix */}
      <section>
        <h2 className="font-display mb-4 text-2xl font-semibold text-[#1B241E]">
          Quote Comparison ({quotes.length})
        </h2>
        {quotes.length === 0 ? (
          <EmptyState
            title="Waiting for supplier bids"
            description="Suppliers can submit itemized quotes against your specifications. They will appear here side-by-side."
          />
        ) : (
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
            {quotes.map((quote) => {
              const isAccepted = quote.status === 'accepted';
              return (
                <div
                  key={quote.id}
                  className={`editorial-card flex flex-col p-5 ${isAccepted ? 'ring-2 ring-[#1F5C42]' : ''}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-display text-lg font-semibold text-[#1B241E]">
                        {quote.supplier_name || `Supplier #${quote.supplier_id}`}
                      </h3>
                      {quote.supplier_avg_rating !== undefined && (
                        <RatingStars rating={quote.supplier_avg_rating} />
                      )}
                    </div>
                    <StatusBadge status={quote.status} />
                  </div>

                  <p className="font-display tabular-nums mt-4 text-3xl font-semibold text-[#1B241E]">
                    {formatMoney(quote.total_cents)}
                  </p>
                  <p className="text-xs text-[#5A655D]">
                    Lead time: <strong className="tabular-nums text-[#1B241E]">{quote.lead_time_days} day(s)</strong>
                    {quote.valid_until ? ` · Valid until ${formatDate(quote.valid_until)}` : ''}
                  </p>

                  <ul className="mt-4 space-y-2 border-y border-[#ECE7DC] py-3 text-xs">
                    {quote.items.map((qi, idx) => (
                      <li key={qi.id ?? idx} className="flex justify-between gap-2">
                        <span className="truncate text-[#5A655D]">
                          {qi.qty} × {qi.product_name || `Item #${qi.rfq_item_id}`}
                        </span>
                        <span className="tabular-nums shrink-0 font-semibold text-[#1B241E]">
                          {formatMoney(qi.unit_price_cents)}/ea
                        </span>
                      </li>
                    ))}
                  </ul>

                  <dl className="mt-3 space-y-1 text-xs text-[#5A655D]">
                    <div className="flex justify-between">
                      <dt>Subtotal</dt>
                      <dd className="tabular-nums">{formatMoney(quote.subtotal_cents)}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Tax</dt>
                      <dd className="tabular-nums">{formatMoney(quote.tax_cents)}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>Delivery</dt>
                      <dd className="tabular-nums">{quote.delivery_fee_cents === 0 ? 'Free' : formatMoney(quote.delivery_fee_cents)}</dd>
                    </div>
                  </dl>

                  {quote.message && (
                    <p className="mt-3 rounded-xl bg-[#FAF8F4] p-2.5 text-xs text-[#2C372F]">{quote.message}</p>
                  )}

                  {quote.status === 'submitted' && (rfq.status === 'open' || rfq.status === 'quoted') && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleAccept(quote)}
                      className="mt-4 inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#1F5C42] px-4 py-2.5 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732] disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-4 w-4" /> Accept Quote → Create PO
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}

// Re-export helper so supplier RFQ page can format dollars smoothly
export { centsToDollarsInput };
