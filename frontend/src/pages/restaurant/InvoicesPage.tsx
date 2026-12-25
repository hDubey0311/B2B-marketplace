import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CreditCard, Download, Receipt } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { Invoice, PaginatedResponse } from '../../types/api';
import { formatDate, formatMoney } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, StatusBadge, TableSkeleton } from '../../components/ui';
import { useToast } from '../../context/ToastContext';

export function InvoicesPage() {
  const toast = useToast();
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [payingId, setPayingId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get<PaginatedResponse<Invoice> | Invoice[]>('/invoices');
      setInvoices(Array.isArray(res) ? res : res.items ?? []);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handlePay = async (inv: Invoice) => {
    setPayingId(inv.id);
    try {
      await api.post(`/invoices/${inv.id}/pay-intent`, {});
      await api.post(`/invoices/${inv.id}/sandbox-confirm`, {});
      toast.success('Invoice settled (Sandbox)', `${inv.invoice_number} marked paid via HMAC webhook.`);
      await load();
    } catch (err) {
      toast.error('Payment failed', errorMessage(err));
    } finally {
      setPayingId(null);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Accounting Ledger"
        title="Invoices & Payments"
        description="Inspect every purchase order invoice, settle balances in sandbox mode via verified HMAC webhooks, and download printable HTML or CSV records."
      />

      {loading ? (
        <TableSkeleton rows={6} cols={6} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : invoices.length === 0 ? (
        <EmptyState
          icon={<Receipt className="h-6 w-6" />}
          title="No invoices yet"
          description="Invoices are generated automatically whenever a purchase order is placed or an RFQ quote is accepted."
        />
      ) : (
        <div className="editorial-card overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="border-b border-[#E4DFD5] bg-[#FAF8F4] text-xs font-semibold text-[#5A655D] uppercase">
              <tr>
                <th className="px-4 py-3">Invoice #</th>
                <th className="px-4 py-3">PO #</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Due</th>
                <th className="px-4 py-3 text-right">Total</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ECE7DC]">
              {invoices.map((inv) => {
                const payable = inv.status === 'unpaid' || inv.status === 'pending' || inv.status === 'failed';
                return (
                  <tr key={inv.id} className="hover:bg-[#FAF8F4]">
                    <td className="tabular-nums px-4 py-3.5 font-semibold text-[#1B241E]">{inv.invoice_number}</td>
                    <td className="px-4 py-3.5">
                      <Link to={`/orders/${inv.order_id}`} className="tabular-nums text-[#1F5C42] hover:underline">
                        {inv.po_number || `PO #${inv.order_id}`}
                      </Link>
                    </td>
                    <td className="px-4 py-3.5 text-[#5A655D]">{inv.supplier_name || `Supplier #${inv.supplier_id}`}</td>
                    <td className="px-4 py-3.5"><StatusBadge status={inv.status} /></td>
                    <td className="tabular-nums px-4 py-3.5 text-[#5A655D]">{formatDate(inv.due_date || inv.created_at)}</td>
                    <td className="tabular-nums px-4 py-3.5 text-right font-semibold">{formatMoney(inv.total_cents)}</td>
                    <td className="px-4 py-3.5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        {payable && (
                          <button
                            type="button"
                            disabled={payingId === inv.id}
                            onClick={() => void handlePay(inv)}
                            className="inline-flex items-center gap-1 rounded-lg bg-[#1F5C42] px-2.5 py-1.5 text-xs font-semibold text-[#FAF8F4] hover:bg-[#174732] disabled:opacity-50"
                          >
                            <CreditCard className="h-3.5 w-3.5" />
                            {payingId === inv.id ? 'Paying…' : 'Pay Now'}
                          </button>
                        )}
                        <a
                          href={`/api/invoices/${inv.id}/download?format=html`}
                          target="_blank"
                          rel="noopener noreferrer"
                          title="Printable HTML"
                          className="inline-flex items-center gap-1 rounded-lg border border-[#E4DFD5] bg-white px-2 py-1.5 text-xs font-medium hover:border-[#1F5C42]"
                        >
                          <Download className="h-3.5 w-3.5" /> HTML
                        </a>
                        <a
                          href={`/api/invoices/${inv.id}/download?format=csv`}
                          title="Download CSV"
                          className="inline-flex items-center gap-1 rounded-lg border border-[#E4DFD5] bg-white px-2 py-1.5 text-xs font-medium hover:border-[#1F5C42]"
                        >
                          CSV
                        </a>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
