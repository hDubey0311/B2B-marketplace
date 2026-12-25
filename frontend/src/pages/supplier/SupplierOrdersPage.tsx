import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Navigation, Truck } from 'lucide-react';
import { api, buildQuery, errorMessage } from '../../lib/api';
import type { OrderNavigation, OrderStatus, PaginatedResponse, PurchaseOrder } from '../../types/api';
import { formatDate, formatMoney } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, Pagination, StatusBadge, TableSkeleton } from '../../components/ui';
import { Modal } from '../../components/Modal';
import { useToast } from '../../context/ToastContext';

const QUEUE_TABS = ['', 'pending', 'confirmed', 'preparing', 'shipped', 'delivered', 'cancelled'];

export function SupplierOrdersPage() {
  const toast = useToast();
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);
  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState<number | null>(null);
  const [navBusyId, setNavBusyId] = useState<number | null>(null);

  const [shipOrder, setShipOrder] = useState<PurchaseOrder | null>(null);
  const [trackingNote, setTrackingNote] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const qs = buildQuery({ status: statusFilter || undefined, page, page_size: 15 });
      const res = await api.get<PaginatedResponse<PurchaseOrder>>(`/orders${qs}`);
      setOrders(res.items ?? []);
      setTotal(res.total ?? 0);
      setTotalPages(res.total_pages ?? 1);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [statusFilter, page]);

  useEffect(() => {
    void load();
  }, [load]);

  const openGoogleMaps = async (po: PurchaseOrder) => {
    setNavBusyId(po.id);
    try {
      const nav = await api.get<OrderNavigation>(`/orders/${po.id}/navigation`);
      window.open(nav.google_maps_directions_url, '_blank', 'noopener,noreferrer');
    } catch (err) {
      toast.error('Navigation unavailable', errorMessage(err));
    } finally {
      setNavBusyId(null);
    }
  };

  const advance = async (po: PurchaseOrder, nextStatus: OrderStatus, note = '') => {
    setBusyId(po.id);
    try {
      const payload: { status: OrderStatus; note: string; tracking_note?: string } = {
        status: nextStatus,
        note,
      };
      if (nextStatus === 'shipped') {
        payload.tracking_note = note;
      }
      await api.post(`/orders/${po.id}/status`, payload);
      toast.success('Order updated', `${po.po_number} → ${nextStatus}`);
      setShipOrder(null);
      setTrackingNote('');
      await load();
    } catch (err) {
      toast.error('Transition failed', errorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Fulfillment Queue"
        title="Incoming Purchase Orders"
        description="Confirm incoming orders, advance kitchen prep & dispatch status, and monitor invoice settlement."
      />

      <div className="no-scrollbar mb-5 flex flex-nowrap gap-2 overflow-x-auto pb-1 sm:flex-wrap">
        {QUEUE_TABS.map((t) => (
          <button
            key={t || 'all'}
            type="button"
            onClick={() => {
              setStatusFilter(t);
              setPage(1);
            }}
            className={`shrink-0 whitespace-nowrap rounded-full border px-3.5 py-1.5 text-xs font-medium capitalize transition ${
              statusFilter === t
                ? 'border-[#1F5C42] bg-[#1F5C42] text-white'
                : 'border-[#E4DFD5] bg-white text-[#5A655D] hover:text-[#1B241E]'
            }`}
          >
            {t || 'All'}
          </button>
        ))}
      </div>

      {loading ? (
        <TableSkeleton rows={6} cols={6} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : orders.length === 0 ? (
        <EmptyState
          title="Fulfillment queue is clear"
          description="No purchase orders match the selected status filter."
        />
      ) : (
        <>
          <div className="editorial-card overflow-x-auto">
            <table className="w-full min-w-[780px] text-left text-sm">
              <thead className="border-b border-[#E4DFD5] bg-[#FAF8F4] text-xs font-semibold text-[#5A655D] uppercase">
                <tr>
                  <th className="px-4 py-3">PO #</th>
                  <th className="px-4 py-3">Restaurant</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Invoice</th>
                  <th className="px-4 py-3">Due Date</th>
                  <th className="px-4 py-3 text-right">Total</th>
                  <th className="px-4 py-3 text-right">Next Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ECE7DC]">
                {orders.map((po) => (
                  <tr key={po.id} className="hover:bg-[#FAF8F4]">
                    <td className="px-4 py-3.5">
                      <Link to={`/orders/${po.id}`} className="tabular-nums font-semibold text-[#1F5C42] hover:underline">
                        {po.po_number}
                      </Link>
                    </td>
                    <td className="px-4 py-3.5 font-medium text-[#1B241E]">{po.restaurant_snapshot_name}</td>
                    <td className="px-4 py-3.5"><StatusBadge status={po.status} /></td>
                    <td className="px-4 py-3.5">{po.invoice_status ? <StatusBadge status={po.invoice_status} /> : '—'}</td>
                    <td className="tabular-nums px-4 py-3.5 text-[#5A655D]">{formatDate(po.requested_delivery_date || po.created_at)}</td>
                    <td className="tabular-nums px-4 py-3.5 text-right font-semibold">{formatMoney(po.total_cents)}</td>
                    <td className="px-4 py-3.5 text-right">
                      <div className="inline-flex items-center justify-end gap-1.5">
                      {['confirmed', 'preparing', 'shipped'].includes(po.status) && (
                        <button
                          type="button"
                          disabled={navBusyId === po.id}
                          onClick={() => void openGoogleMaps(po)}
                          title="Open Google Maps directions to restaurant"
                          className="inline-flex items-center gap-1 rounded-lg border border-[#E4DFD5] bg-[#FAF8F4] px-2.5 py-1.5 text-xs font-medium text-[#1F5C42] hover:border-[#1F5C42] disabled:opacity-50"
                        >
                          <Navigation className="h-3.5 w-3.5" /> Maps
                        </button>
                      )}
                      {po.status === 'pending' && (
                        <button
                          type="button"
                          disabled={busyId === po.id}
                          onClick={() => void advance(po, 'confirmed', 'Confirmed for fulfillment')}
                          className="rounded-lg bg-[#1F5C42] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#174732] disabled:opacity-50"
                        >
                          Confirm
                        </button>
                      )}
                      {po.status === 'confirmed' && (
                        <button
                          type="button"
                          disabled={busyId === po.id}
                          onClick={() => void advance(po, 'preparing', 'Packing started')}
                          className="rounded-lg bg-[#C45A2C] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#A64820] disabled:opacity-50"
                        >
                          Start Preparing
                        </button>
                      )}
                      {po.status === 'preparing' && (
                        <button
                          type="button"
                          disabled={busyId === po.id}
                          onClick={() => setShipOrder(po)}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#1F5C42] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#174732]"
                        >
                          <Truck className="h-3.5 w-3.5" /> Mark Shipped
                        </button>
                      )}
                      {po.status === 'shipped' && (
                        <button
                          type="button"
                          disabled={busyId === po.id}
                          onClick={() => void advance(po, 'delivered', 'Delivered to kitchen')}
                          className="rounded-lg bg-[#1F5C42] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#174732] disabled:opacity-50"
                        >
                          Mark Delivered
                        </button>
                      )}
                      {(po.status === 'delivered' || po.status === 'cancelled') && (
                        <Link to={`/orders/${po.id}`} className="text-xs font-medium text-[#5A655D] hover:text-[#1F5C42]">
                          Details
                        </Link>
                      )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} totalPages={totalPages} total={total} onPageChange={setPage} />
        </>
      )}

      <Modal open={Boolean(shipOrder)} onClose={() => setShipOrder(null)} title={`Dispatch ${shipOrder?.po_number || ''}`}>
        <div className="space-y-4">
          <div className="flex items-center justify-between gap-3 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] px-3.5 py-2.5 text-xs">
            <div className="min-w-0">
              <p className="font-semibold text-[#1B241E]">{shipOrder?.restaurant_snapshot_name}</p>
              <p className="truncate text-[#5A655D]">{shipOrder?.delivery_address || 'Delivery address on order detail'}</p>
            </div>
            {shipOrder && (
              <button
                type="button"
                disabled={navBusyId === shipOrder.id}
                onClick={() => void openGoogleMaps(shipOrder)}
                className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[#1F5C42]/30 bg-white px-2.5 py-1.5 font-semibold text-[#1F5C42] hover:bg-[#EEF5F1]"
              >
                <Navigation className="h-3.5 w-3.5" /> Route
              </button>
            )}
          </div>
          <label htmlFor="queue-track" className="block text-xs font-semibold text-[#1B241E]">Tracking / Dispatch Note</label>
          <input
            id="queue-track"
            value={trackingNote}
            onChange={(e) => setTrackingNote(e.target.value)}
            placeholder="e.g. Van #2 departed dock, ETA 6:45 AM"
            className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm"
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShipOrder(null)} className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm">
              Cancel
            </button>
            <button
              type="button"
              onClick={() => shipOrder && void advance(shipOrder, 'shipped', trackingNote)}
              className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-white"
            >
              Confirm Shipped
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
