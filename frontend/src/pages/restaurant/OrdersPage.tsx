import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  CheckCircle2,
  Copy,
  CreditCard,
  Download,
  ExternalLink,
  MapPin,
  MessageSquare,
  Navigation,
  RotateCcw,
  Star,
  Truck,
  XCircle,
} from 'lucide-react';
import { api, buildQuery, errorMessage } from '../../lib/api';
import type { OrderNavigation, OrderStatus, PaginatedResponse, PurchaseOrder } from '../../types/api';
import { formatDate, formatDateTime, formatMoney } from '../../lib/format';
import {
  EmptyState,
  ErrorState,
  PageHeader,
  Pagination,
  RatingStars,
  StatusBadge,
  TableSkeleton,
} from '../../components/ui';
import { Modal } from '../../components/Modal';
import { useAuth } from '../../context/AuthContext';
import { useCart } from '../../context/CartContext';
import { useToast } from '../../context/ToastContext';

const ORDER_TABS: Array<{ key: string; label: string }> = [
  { key: '', label: 'All' },
  { key: 'pending', label: 'Pending' },
  { key: 'confirmed', label: 'Confirmed' },
  { key: 'preparing', label: 'Preparing' },
  { key: 'shipped', label: 'Shipped' },
  { key: 'delivered', label: 'Delivered' },
  { key: 'cancelled', label: 'Cancelled' },
];

export function OrdersPage() {
  const { user } = useAuth();
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);
  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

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

  return (
    <div>
      <PageHeader
        eyebrow={user?.role === 'admin' ? 'Platform Oversight' : 'Purchase Orders'}
        title={user?.role === 'admin' ? 'All Platform Orders' : 'Purchase Orders'}
        description="Track every wholesale order from submission through delivery, invoice settlement, and reorder."
        actions={
          user?.role === 'admin' ? (
            <a
              href="/api/admin/export/orders.csv"
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#CFC7B8] bg-white px-4 py-2 text-xs font-semibold text-[#1B241E] hover:border-[#1F5C42]"
            >
              <Download className="h-4 w-4" /> Export CSV
            </a>
          ) : undefined
        }
      />

      <div className="no-scrollbar mb-5 flex flex-nowrap gap-2 overflow-x-auto pb-1 sm:flex-wrap">
        {ORDER_TABS.map((t) => (
          <button
            key={t.key || 'all'}
            type="button"
            onClick={() => {
              setStatusFilter(t.key);
              setPage(1);
            }}
            className={`shrink-0 whitespace-nowrap rounded-full border px-3.5 py-1.5 text-xs font-medium transition ${
              statusFilter === t.key
                ? 'border-[#1F5C42] bg-[#1F5C42] text-[#FAF8F4]'
                : 'border-[#E4DFD5] bg-white text-[#5A655D] hover:text-[#1B241E]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <TableSkeleton rows={6} cols={6} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : orders.length === 0 ? (
        <EmptyState
          title="No purchase orders yet"
          description={
            statusFilter
              ? `No orders currently have status "${statusFilter}".`
              : 'Add products to your cart and place your first wholesale order.'
          }
          action={
            user?.role === 'restaurant' ? (
              <Link to="/marketplace" className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4]">
                Browse marketplace
              </Link>
            ) : undefined
          }
        />
      ) : (
        <>
          <div className="editorial-card overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead className="border-b border-[#E4DFD5] bg-[#FAF8F4] text-xs font-semibold tracking-[0.04em] text-[#5A655D] uppercase">
                <tr>
                  <th className="px-4 py-3">PO #</th>
                  <th className="px-4 py-3">{user?.role === 'supplier' ? 'Restaurant' : 'Supplier'}</th>
                  {user?.role === 'admin' && <th className="px-4 py-3">Restaurant</th>}
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Invoice</th>
                  <th className="px-4 py-3">Requested Date</th>
                  <th className="px-4 py-3 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ECE7DC]">
                {orders.map((po) => (
                  <tr key={po.id} className="transition hover:bg-[#FAF8F4]">
                    <td className="px-4 py-3.5">
                      <Link
                        to={`/orders/${po.id}`}
                        className="tabular-nums font-semibold text-[#1F5C42] hover:underline"
                      >
                        {po.po_number}
                      </Link>
                    </td>
                    <td className="px-4 py-3.5 font-medium text-[#1B241E]">
                      {user?.role === 'supplier' ? po.restaurant_snapshot_name : po.supplier_snapshot_name}
                    </td>
                    {user?.role === 'admin' && (
                      <td className="px-4 py-3.5 text-[#5A655D]">{po.restaurant_snapshot_name}</td>
                    )}
                    <td className="px-4 py-3.5">
                      <StatusBadge status={po.status} />
                    </td>
                    <td className="px-4 py-3.5">
                      {po.invoice_status ? <StatusBadge status={po.invoice_status} /> : '—'}
                    </td>
                    <td className="tabular-nums px-4 py-3.5 text-[#5A655D]">
                      {formatDate(po.requested_delivery_date || po.created_at)}
                    </td>
                    <td className="tabular-nums px-4 py-3.5 text-right font-semibold text-[#1B241E]">
                      {formatMoney(po.total_cents)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} totalPages={totalPages} total={total} onPageChange={setPage} />
        </>
      )}
    </div>
  );
}

const TIMELINE_STEPS: OrderStatus[] = ['pending', 'confirmed', 'preparing', 'shipped', 'delivered'];

export function OrderDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const { refreshCart } = useCart();
  const toast = useToast();
  const navigate = useNavigate();

  const [order, setOrder] = useState<PurchaseOrder | null>(null);
  const [navInfo, setNavInfo] = useState<OrderNavigation | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const [shipModalOpen, setShipModalOpen] = useState(false);
  const [trackingNote, setTrackingNote] = useState('');
  const [cancelModalOpen, setCancelModalOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState('');

  const [reviewOpen, setReviewOpen] = useState(false);
  const [rating, setRating] = useState(5);
  const [qualityRating, setQualityRating] = useState(5);
  const [deliveryRating, setDeliveryRating] = useState(5);
  const [valueRating, setValueRating] = useState(5);
  const [comment, setComment] = useState('');

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError('');
    try {
      const data = await api.get<PurchaseOrder>(`/orders/${id}`);
      setOrder(data);
      try {
        const nav = await api.get<OrderNavigation>(`/orders/${id}/navigation`);
        setNavInfo(nav);
      } catch (navErr) {
        console.warn('Order navigation route unavailable:', navErr);
        setNavInfo(null);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [id]);

  const copyRouteLink = async () => {
    if (!navInfo) return;
    try {
      await navigator.clipboard.writeText(navInfo.google_maps_directions_url);
      toast.success('Route link copied', 'Share with your driver to launch Google Maps navigation.');
    } catch {
      toast.error('Copy failed', 'Open the Google Maps link directly and copy from the address bar.');
    }
  };

  useEffect(() => {
    void load();
  }, [load]);

  const transitionStatus = async (status: OrderStatus, note?: string, extra?: Record<string, string>) => {
    if (!order) return;
    setBusy(true);
    try {
      await api.post(`/orders/${order.id}/status`, { status, note: note || '', ...extra });
      toast.success('Status updated', `Order moved to ${status}.`);
      setShipModalOpen(false);
      setCancelModalOpen(false);
      await load();
    } catch (err) {
      toast.error('Transition failed', errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handlePaySandbox = async () => {
    if (!order?.invoice) return;
    setBusy(true);
    try {
      await api.post(`/invoices/${order.invoice.id}/pay-intent`, {});
      await api.post(`/invoices/${order.invoice.id}/sandbox-confirm`, {});
      toast.success('Invoice paid (Sandbox)', 'HMAC-signed payment webhook processed.');
      await load();
    } catch (err) {
      toast.error('Payment failed', errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handleReorder = async () => {
    if (!order) return;
    setBusy(true);
    try {
      await api.post(`/orders/${order.id}/reorder`, {});
      await refreshCart();
      toast.success('Items loaded into cart', `Copied items from ${order.po_number}.`);
      navigate('/cart');
    } catch (err) {
      toast.error('Reorder failed', errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handleReviewSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!order) return;
    setBusy(true);
    try {
      await api.post(`/orders/${order.id}/review`, {
        rating,
        quality_rating: qualityRating,
        delivery_rating: deliveryRating,
        value_rating: valueRating,
        comment: comment.trim(),
      });
      toast.success('Review published', 'Thank you for rating this verified delivery.');
      setReviewOpen(false);
      await load();
    } catch (err) {
      toast.error('Could not submit review', errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handleMessageCounterparty = async () => {
    if (!order) return;
    try {
      const payload =
        user?.role === 'restaurant'
          ? {
              supplier_id: order.supplier_id,
              order_id: order.id,
              subject: `Regarding ${order.po_number}`,
              body: `Hi ${order.supplier_snapshot_name}, checking in on purchase order ${order.po_number}.`,
            }
          : {
              restaurant_id: order.restaurant_id,
              order_id: order.id,
              subject: `Update on ${order.po_number}`,
              body: `Hi ${order.restaurant_snapshot_name}, quick update regarding ${order.po_number}.`,
            };
      const thread = await api.post<{ id: number }>('/messages/threads', payload);
      navigate(user?.role === 'supplier' ? `/supplier/messages?thread=${thread.id}` : `/messages?thread=${thread.id}`);
    } catch (err) {
      toast.error('Could not open thread', errorMessage(err));
    }
  };

  if (loading) return <TableSkeleton rows={6} cols={4} />;
  if (error || !order) return <ErrorState message={error || 'Order not found.'} onRetry={load} />;

  const isRestaurant = user?.role === 'restaurant';
  const isSupplier = user?.role === 'supplier';
  const isAdmin = user?.role === 'admin';
  const canCancel =
    (order.status === 'pending' && (isRestaurant || isSupplier || isAdmin)) ||
    (order.status === 'confirmed' && (isSupplier || isAdmin));

  const currentStepIdx = TIMELINE_STEPS.indexOf(order.status);

  return (
    <div>
      <Link
        to={isSupplier ? '/supplier/orders' : isAdmin ? '/admin/orders' : '/orders'}
        className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-[#5A655D] hover:text-[#1F5C42]"
      >
        <ArrowLeft className="h-4 w-4" /> Back to orders
      </Link>

      <PageHeader
        eyebrow={`Purchase Order · Created ${formatDate(order.created_at)}`}
        title={order.po_number}
        description={`${order.restaurant_snapshot_name} → ${order.supplier_snapshot_name}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={order.status} />
            {isRestaurant && (
              <button
                type="button"
                disabled={busy}
                onClick={handleReorder}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#CFC7B8] bg-white px-3.5 py-2 text-xs font-semibold text-[#1B241E] hover:border-[#1F5C42]"
              >
                <RotateCcw className="h-3.5 w-3.5" /> 1-Click Reorder
              </button>
            )}
            {(isRestaurant || isSupplier) && (
              <button
                type="button"
                onClick={handleMessageCounterparty}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#CFC7B8] bg-white px-3.5 py-2 text-xs font-semibold text-[#1B241E] hover:border-[#1F5C42]"
              >
                <MessageSquare className="h-3.5 w-3.5" /> Message
              </button>
            )}
          </div>
        }
      />

      {/* Visual Status Stepper or Cancelled Banner */}
      {order.status === 'cancelled' ? (
        <div
          role="status"
          className="mb-6 flex items-start gap-3.5 rounded-2xl border border-[#E6C0BA] bg-[#FDF6F5] p-4 sm:p-5"
        >
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#F7E8E6] text-[#B33A2B]">
            <XCircle className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <h2 className="font-display text-lg font-semibold text-[#8F2D22]">Order Cancelled</h2>
            {order.cancel_reason && (
              <p className="mt-1 text-sm font-medium text-[#6B4A45]">{order.cancel_reason}</p>
            )}
            <p className="mt-1 text-xs text-[#6B4A45]">
              Reserved stock restored and any unpaid invoice voided.
            </p>
          </div>
        </div>
      ) : (
        <div className="editorial-card mb-6 p-4 sm:p-5">
          <div className="relative">
            {/* Horizontal connecting track */}
            <div
              className="pointer-events-none absolute top-[14px] right-[10%] left-[10%] h-0.5 rounded-full bg-[#E4DFD5] sm:top-4"
              aria-hidden="true"
            >
              <div
                className="h-full rounded-full bg-[#1F5C42] transition-all duration-500 ease-out"
                style={{
                  width: `${
                    currentStepIdx > 0
                      ? Math.min(100, (currentStepIdx / (TIMELINE_STEPS.length - 1)) * 100)
                      : 0
                  }%`,
                }}
              />
            </div>

            <div className="relative grid grid-cols-5 gap-1 sm:gap-2">
              {TIMELINE_STEPS.map((step, idx) => {
                const isCompleted = idx < currentStepIdx;
                const isActive = idx === currentStepIdx;
                return (
                  <div key={step} className="flex flex-col items-center text-center">
                    <div
                      className={`flex h-7 w-7 items-center justify-center rounded-full border text-[10px] font-bold transition sm:h-8 sm:w-8 sm:text-xs ${
                        isCompleted
                          ? 'border-[#1F5C42] bg-[#1F5C42] text-white'
                          : isActive
                            ? 'border-[#1F5C42] bg-[#1F5C42] text-white ring-4 ring-[#1F5C42]/20'
                            : 'border-[#DDD6C7] bg-[#FAF8F4] text-[#869087]'
                      }`}
                    >
                      {isCompleted || isActive ? (
                        <CheckCircle2 className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
                      ) : (
                        idx + 1
                      )}
                    </div>
                    <span
                      className={`mt-1.5 text-[10px] font-medium capitalize sm:text-[11px] ${
                        isActive
                          ? 'font-semibold text-[#1F5C42]'
                          : isCompleted
                            ? 'text-[#1B241E]'
                            : 'text-[#869087]'
                      }`}
                    >
                      {step}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Action Bar */}
      {(isSupplier || isAdmin || isRestaurant) && order.status !== 'delivered' && order.status !== 'cancelled' && (
        <div className="mb-6 flex flex-wrap items-center gap-2.5">
          {(isSupplier || isAdmin) && order.status === 'pending' && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void transitionStatus('confirmed', 'Order confirmed by supplier')}
              className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732] disabled:opacity-50"
            >
              Confirm Order
            </button>
          )}
          {(isSupplier || isAdmin) && order.status === 'confirmed' && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void transitionStatus('preparing', 'Started picking & packing')}
              className="rounded-xl bg-[#C45A2C] px-4 py-2 text-sm font-semibold text-[#FAF8F4] hover:bg-[#A64820] disabled:opacity-50"
            >
              Start Preparing
            </button>
          )}
          {(isSupplier || isAdmin) && order.status === 'preparing' && (
            <button
              type="button"
              disabled={busy}
              onClick={() => setShipModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
            >
              <Truck className="h-4 w-4" /> Mark Shipped
            </button>
          )}
          {order.status === 'shipped' && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void transitionStatus('delivered', 'Delivery confirmed')}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732] disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" /> Mark Delivered
            </button>
          )}
          {canCancel && (
            <button
              type="button"
              disabled={busy}
              onClick={() => setCancelModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#E6C0BA] bg-white px-4 py-2 text-sm font-medium text-[#8F2D22] hover:bg-[#FDF6F5]"
            >
              <XCircle className="h-4 w-4" /> Cancel Order
            </button>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Line Items + Audit Events */}
        <div className="space-y-6 lg:col-span-8">
          <section className="editorial-card overflow-hidden">
            <div className="border-b border-[#E4DFD5] bg-[#FAF8F4] px-5 py-3.5">
              <h2 className="font-display text-lg font-semibold text-[#1B241E]">Immutable Line Items</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] text-left text-sm">
                <thead className="border-b border-[#ECE7DC] text-xs text-[#5A655D]">
                  <tr>
                    <th className="px-5 py-2.5">Item</th>
                    <th className="px-4 py-2.5 text-right">Qty</th>
                    <th className="px-4 py-2.5 text-right">Unit Price</th>
                    <th className="px-4 py-2.5 text-right">Tax</th>
                    <th className="px-5 py-2.5 text-right">Line Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#ECE7DC]">
                  {(order.items ?? []).map((item) => (
                    <tr key={item.id}>
                      <td className="px-5 py-3">
                        <p className="font-medium text-[#1B241E]">{item.name_snapshot}</p>
                        <p className="tabular-nums text-xs text-[#5A655D]">
                          {item.sku_snapshot} · {item.unit_snapshot}
                          {item.tier_min_qty_applied ? ` · Tier ${item.tier_min_qty_applied}+` : ''}
                        </p>
                      </td>
                      <td className="tabular-nums px-4 py-3 text-right">{item.qty}</td>
                      <td className="tabular-nums px-4 py-3 text-right">{formatMoney(item.unit_price_cents)}</td>
                      <td className="tabular-nums px-4 py-3 text-right text-[#5A655D]">{formatMoney(item.tax_cents)}</td>
                      <td className="tabular-nums px-5 py-3 text-right font-semibold">{formatMoney(item.line_total_cents)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex flex-col items-end gap-1 border-t border-[#E4DFD5] bg-[#FAF8F4] px-5 py-4 text-sm">
              <div className="flex w-56 justify-between text-[#5A655D]">
                <span>Subtotal</span>
                <span className="tabular-nums">{formatMoney(order.subtotal_cents)}</span>
              </div>
              <div className="flex w-56 justify-between text-[#5A655D]">
                <span>Tax</span>
                <span className="tabular-nums">{formatMoney(order.tax_cents)}</span>
              </div>
              <div className="flex w-56 justify-between text-[#5A655D]">
                <span>Delivery</span>
                <span className="tabular-nums">{order.delivery_fee_cents === 0 ? 'Free' : formatMoney(order.delivery_fee_cents)}</span>
              </div>
              <div className="mt-1 flex w-56 justify-between border-t border-[#DDD6C7] pt-2 text-base font-semibold text-[#1B241E]">
                <span>Total</span>
                <span className="font-display tabular-nums">{formatMoney(order.total_cents)}</span>
              </div>
            </div>
          </section>

          {/* Verified Review Panel */}
          {order.status === 'delivered' && (
            <section className="editorial-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="font-display text-lg font-semibold text-[#1B241E]">Verified Delivery Review</h2>
                {isRestaurant && !order.review && (
                  <button
                    type="button"
                    onClick={() => setReviewOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#B8860B] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#9C7109]"
                  >
                    <Star className="h-3.5 w-3.5" /> Leave Verified Review
                  </button>
                )}
              </div>
              {order.review ? (
                <div className="mt-4">
                  <RatingStars rating={order.review.rating} size="md" />
                  <p className="mt-2 text-sm text-[#2C372F]">{order.review.comment || 'Rated without comment.'}</p>
                  {order.review.supplier_reply && (
                    <div className="mt-3 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] p-3 text-xs">
                      <p className="font-semibold text-[#1F5C42]">Supplier reply</p>
                      <p className="mt-1 text-[#5A655D]">{order.review.supplier_reply}</p>
                    </div>
                  )}
                </div>
              ) : (
                <p className="mt-2 text-sm text-[#5A655D]">
                  No review submitted yet for this delivered order.
                </p>
              )}
            </section>
          )}

          {/* Event Timeline */}
          <section className="editorial-card p-5">
            <h2 className="font-display mb-4 text-lg font-semibold text-[#1B241E]">Audit Timeline</h2>
            <ol className="space-y-3 border-l-2 border-[#E4DFD5] pl-4">
              {(order.events ?? []).map((ev) => (
                <li key={ev.id} className="relative">
                  <span className="absolute top-1.5 -left-[21px] h-2.5 w-2.5 rounded-full border-2 border-white bg-[#1F5C42]" />
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={ev.to_status} />
                    <span className="text-xs capitalize text-[#5A655D]">by {ev.actor_role}</span>
                    <span className="tabular-nums text-xs text-[#869087]">{formatDateTime(ev.created_at)}</span>
                  </div>
                  {ev.note && <p className="mt-1 text-xs text-[#2C372F]">{ev.note}</p>}
                </li>
              ))}
            </ol>
          </section>
        </div>

        {/* Right: Invoice & Delivery */}
        <aside className="lg:col-span-4">
          <div className="space-y-5 lg:sticky lg:top-22">
          {order.invoice && (
            <section className="editorial-card p-5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-[11px] font-semibold tracking-[0.1em] text-[#5A655D] uppercase">Linked Invoice</p>
                  <p className="tabular-nums mt-0.5 font-semibold text-[#1B241E]">{order.invoice.invoice_number}</p>
                </div>
                <StatusBadge status={order.invoice.status} />
              </div>

              <dl className="mt-4 space-y-2 text-xs">
                <div className="flex justify-between">
                  <dt className="text-[#5A655D]">Amount due</dt>
                  <dd className="tabular-nums font-semibold text-[#1B241E]">{formatMoney(order.invoice.total_cents)}</dd>
                </div>
                {order.invoice.due_date && (
                  <div className="flex justify-between">
                    <dt className="text-[#5A655D]">Due date</dt>
                    <dd className="tabular-nums text-[#1B241E]">{formatDate(order.invoice.due_date)}</dd>
                  </div>
                )}
                {order.invoice.paid_at && (
                  <div className="flex justify-between">
                    <dt className="text-[#5A655D]">Paid at</dt>
                    <dd className="tabular-nums text-[#1F5C42]">{formatDateTime(order.invoice.paid_at)}</dd>
                  </div>
                )}
              </dl>

              {isRestaurant && (order.invoice.status === 'unpaid' || order.invoice.status === 'pending' || order.invoice.status === 'failed') && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={handlePaySandbox}
                  className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#1F5C42] px-4 py-2.5 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732] disabled:opacity-50"
                >
                  <CreditCard className="h-4 w-4" />
                  {busy ? 'Processing webhook…' : 'Pay Invoice (Sandbox)'}
                </button>
              )}

              <div className="mt-3 grid grid-cols-2 gap-2">
                <a
                  href={`/api/invoices/${order.invoice.id}/download?format=html`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center justify-center gap-1 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] px-3 py-2 text-xs font-medium text-[#1B241E] hover:border-[#1F5C42]"
                >
                  <Download className="h-3.5 w-3.5" /> HTML
                </a>
                <a
                  href={`/api/invoices/${order.invoice.id}/download?format=csv`}
                  className="inline-flex items-center justify-center gap-1 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] px-3 py-2 text-xs font-medium text-[#1B241E] hover:border-[#1F5C42]"
                >
                  <Download className="h-3.5 w-3.5" /> CSV
                </a>
              </div>
            </section>
          )}

          <section className="editorial-card p-5 text-sm">
            <h3 className="text-xs font-semibold tracking-[0.1em] text-[#5A655D] uppercase">Delivery Details</h3>
            <dl className="mt-3 space-y-2.5 text-xs">
              <div>
                <dt className="text-[#5A655D]">Address</dt>
                <dd className="mt-0.5 font-medium text-[#1B241E]">{order.delivery_address || '—'}</dd>
              </div>
              <div>
                <dt className="text-[#5A655D]">Requested Date</dt>
                <dd className="tabular-nums mt-0.5 font-medium text-[#1B241E]">
                  {formatDate(order.requested_delivery_date)}
                </dd>
              </div>
              {order.tracking_note && (
                <div>
                  <dt className="text-[#5A655D]">Tracking / Dispatch Note</dt>
                  <dd className="mt-0.5 font-medium text-[#1F5C42]">{order.tracking_note}</dd>
                </div>
              )}
              {order.notes && (
                <div>
                  <dt className="text-[#5A655D]">Receiving Notes</dt>
                  <dd className="mt-0.5 text-[#2C372F]">{order.notes}</dd>
                </div>
              )}
              {order.cancel_reason && (
                <div>
                  <dt className="text-[#8F2D22]">Cancellation Reason</dt>
                  <dd className="mt-0.5 text-[#8F2D22]">{order.cancel_reason}</dd>
                </div>
              )}
            </dl>
          </section>

          {navInfo && (
            <section className="editorial-card p-5 text-sm">
              <div className="flex items-center justify-between gap-2">
                <h3 className="flex items-center gap-1.5 text-xs font-semibold tracking-[0.1em] text-[#5A655D] uppercase">
                  <Navigation className="h-3.5 w-3.5 text-[#1F5C42]" /> Google Maps Route
                </h3>
                <span className="rounded-full bg-[#E8F1EC] px-2.5 py-0.5 text-[10px] font-semibold text-[#1F5C42]">
                  {navInfo.live_traffic_enabled ? 'Live Traffic' : 'Route Link'}
                </span>
              </div>

              {/* ETA + Distance Pill */}
              <div className="mt-3 inline-flex items-center gap-2 rounded-full border border-[#D4E4DA] bg-[#E8F1EC]/75 px-3 py-1 text-xs font-semibold text-[#1F5C42]">
                <Truck className="h-3.5 w-3.5 shrink-0" />
                <span className="tabular-nums">{navInfo.eta_label}</span>
                {typeof navInfo.distance_miles === 'number' && (
                  <>
                    <span className="text-[#8CA899]" aria-hidden="true">·</span>
                    <span className="tabular-nums">{navInfo.distance_miles.toFixed(1)} mi</span>
                  </>
                )}
              </div>

              {/* Pure-CSS Vertical Route Schematic */}
              <div className="mt-4 flex gap-3 text-xs">
                <div className="flex flex-col items-center pt-1" aria-hidden="true">
                  <span className="h-2.5 w-2.5 shrink-0 rounded-full bg-[#1F5C42] ring-4 ring-[#E8F1EC]" />
                  <span className="my-1 w-0 flex-1 border-l-2 border-dashed border-[#CFC7B8] min-h-[24px]" />
                  <MapPin className="h-4 w-4 shrink-0 text-[#C45A2C]" />
                </div>
                <dl className="min-w-0 flex-1 space-y-3">
                  <div>
                    <dt className="text-[11px] font-medium text-[#5A655D]">From (Supplier)</dt>
                    <dd className="mt-0.5 font-medium text-[#1B241E]">{navInfo.origin.label}</dd>
                  </div>
                  <div>
                    <dt className="text-[11px] font-medium text-[#5A655D]">To (Restaurant)</dt>
                    <dd className="mt-0.5 font-medium text-[#1B241E]">{navInfo.destination.label}</dd>
                  </div>
                </dl>
              </div>

              {navInfo.delivery_instructions && (
                <div className="mt-3.5 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] px-3 py-2 text-xs text-[#2C372F]">
                  <p className="text-[10px] font-semibold tracking-[0.06em] text-[#5A655D] uppercase">
                    Drop-off instructions
                  </p>
                  <p className="mt-0.5 leading-relaxed">{navInfo.delivery_instructions}</p>
                </div>
              )}

              <div className="mt-4 flex flex-col gap-2">
                <a
                  href={navInfo.google_maps_directions_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#1F5C42] px-3.5 py-2.5 text-xs font-semibold text-white transition hover:bg-[#174732] active:scale-[0.98] motion-reduce:active:scale-100 sm:py-2"
                >
                  <Navigation className="h-3.5 w-3.5" /> Open in Google Maps <ExternalLink className="h-3 w-3" />
                </a>
                <div className="grid grid-cols-2 gap-2">
                  <a
                    href={navInfo.google_maps_search_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center justify-center gap-1 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] px-3 py-2.5 text-xs font-medium text-[#1B241E] transition hover:border-[#1F5C42] sm:py-2"
                  >
                    <MapPin className="h-3.5 w-3.5" /> Drop-off Pin
                  </a>
                  <button
                    type="button"
                    onClick={() => void copyRouteLink()}
                    className="inline-flex items-center justify-center gap-1 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] px-3 py-2.5 text-xs font-medium text-[#1B241E] transition hover:border-[#1F5C42] sm:py-2"
                  >
                    <Copy className="h-3.5 w-3.5" /> Copy Link
                  </button>
                </div>
              </div>
            </section>
          )}
          </div>
        </aside>
      </div>

      {/* Ship Modal */}
      <Modal open={shipModalOpen} onClose={() => setShipModalOpen(false)} title="Mark Order Shipped">
        <div className="space-y-4">
          <label htmlFor="ship-note" className="block text-xs font-semibold text-[#1B241E]">
            Tracking / Driver Note (optional)
          </label>
          <input
            id="ship-note"
            value={trackingNote}
            onChange={(e) => setTrackingNote(e.target.value)}
            placeholder="e.g. Reefer van #4, ETA 7:15 AM"
            className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm"
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShipModalOpen(false)} className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm">
              Cancel
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void transitionStatus('shipped', trackingNote, { tracking_note: trackingNote })}
              className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4]"
            >
              Confirm Shipped
            </button>
          </div>
        </div>
      </Modal>

      {/* Cancel Modal */}
      <Modal open={cancelModalOpen} onClose={() => setCancelModalOpen(false)} title="Cancel Purchase Order">
        <div className="space-y-4">
          <p className="text-sm text-[#5A655D]">
            Cancelling will restore reserved product stock and void any unpaid linked invoice.
          </p>
          <textarea
            rows={3}
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
            placeholder="Reason for cancellation…"
            className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm"
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCancelModalOpen(false)} className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm">
              Keep Order
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void transitionStatus('cancelled', cancelReason, { cancel_reason: cancelReason })}
              className="rounded-xl bg-[#B33A2B] px-4 py-2 text-sm font-semibold text-white"
            >
              Cancel Order
            </button>
          </div>
        </div>
      </Modal>

      {/* Review Modal */}
      <Modal open={reviewOpen} onClose={() => setReviewOpen(false)} title="Leave a Verified Review">
        <form onSubmit={handleReviewSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            {[
              { label: 'Overall Rating', val: rating, set: setRating },
              { label: 'Product Quality', val: qualityRating, set: setQualityRating },
              { label: 'Delivery Timeliness', val: deliveryRating, set: setDeliveryRating },
              { label: 'Pricing Value', val: valueRating, set: setValueRating },
            ].map((field) => (
              <div key={field.label}>
                <label className="mb-1 block text-xs font-semibold text-[#1B241E]">{field.label}</label>
                <select
                  value={field.val}
                  onChange={(e) => field.set(Number(e.target.value))}
                  className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm"
                >
                  {[5, 4, 3, 2, 1].map((n) => (
                    <option key={n} value={n}>{n} star{n === 1 ? '' : 's'}</option>
                  ))}
                </select>
              </div>
            ))}
          </div>
          <div>
            <label htmlFor="rev-comment" className="mb-1 block text-xs font-semibold text-[#1B241E]">Comment</label>
            <textarea
              id="rev-comment"
              rows={3}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="How was freshness, pack accuracy, and delivery communication?"
              className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setReviewOpen(false)} className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm">
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4]"
            >
              Publish Review
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
