import { useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Minus,
  Plus,
  ShoppingCart,
  Trash2,
  Truck,
} from 'lucide-react';
import { useCart } from '../../context/CartContext';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { api, errorMessage } from '../../lib/api';
import type { CheckoutResponse, PurchaseOrder } from '../../types/api';
import { formatMoney, generateIdempotencyKey } from '../../lib/format';
import { EmptyState, PageHeader, ProgressBar, StatusBadge } from '../../components/ui';

export function CartPage() {
  const { cart, loading, updateItem, removeItem, clearCart, refreshCart } = useCart();
  const { user } = useAuth();
  const toast = useToast();

  const defaultAddr = useMemo(() => {
    const r = user?.restaurant;
    if (!r) return '';
    return [r.address_line, r.city, r.state, r.postal_code].filter(Boolean).join(', ');
  }, [user]);

  const [deliveryAddress, setDeliveryAddress] = useState(defaultAddr);
  const [deliveryDate, setDeliveryDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 2);
    return d.toISOString().slice(0, 10);
  });
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [checkoutError, setCheckoutError] = useState('');
  const [createdOrders, setCreatedOrders] = useState<PurchaseOrder[] | null>(null);
  const idempotencyKeyRef = useRef<string>(generateIdempotencyKey('chk'));

  const groups = cart?.groups ?? [];
  const hasBlocking =
    Boolean(cart?.has_blocking_issues) ||
    (cart?.blocking_issues?.length ?? 0) > 0 ||
    groups.some(
      (g) =>
        (g.blocking_issues?.length ?? 0) > 0 ||
        (g.min_order_cents > 0 && g.subtotal_cents < g.min_order_cents),
    );

  const readyCount = groups.filter(
    (g) =>
      (g.blocking_issues?.length ?? 0) === 0 &&
      (g.min_order_cents <= 0 || g.subtotal_cents >= g.min_order_cents),
  ).length;

  const totalSavingsCents = groups.reduce(
    (sum, g) =>
      sum +
      g.items.reduce((s, item) => {
        if (typeof item.savings_cents === 'number' && item.savings_cents > 0) {
          return s + item.savings_cents;
        }
        if (
          typeof item.base_price_cents === 'number' &&
          item.base_price_cents > item.unit_price_cents
        ) {
          return s + (item.base_price_cents - item.unit_price_cents) * item.qty;
        }
        return s;
      }, 0),
    0,
  );

  const handleQty = async (productId: number, nextQty: number) => {
    try {
      if (nextQty <= 0) {
        await removeItem(productId);
      } else {
        await updateItem(productId, nextQty);
      }
      idempotencyKeyRef.current = generateIdempotencyKey('chk');
    } catch (err) {
      toast.error('Could not update quantity', errorMessage(err));
    }
  };

  const handleCheckout = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting || hasBlocking || groups.length === 0) return;
    setSubmitting(true);
    setCheckoutError('');
    try {
      const res = await api.post<CheckoutResponse>(
        '/orders/checkout',
        {
          delivery_address: (deliveryAddress || defaultAddr).trim(),
          requested_delivery_date: deliveryDate || null,
          notes: notes.trim(),
        },
        {
          headers: { 'Idempotency-Key': idempotencyKeyRef.current },
        },
      );
      const orders = res.orders ?? [];
      setCreatedOrders(orders);
      idempotencyKeyRef.current = generateIdempotencyKey('chk');
      await refreshCart();
      toast.success('Orders submitted', `Created ${orders.length} purchase order${orders.length === 1 ? '' : 's'}.`);
    } catch (err) {
      setCheckoutError(errorMessage(err));
      toast.error('Checkout blocked', errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  if (createdOrders) {
    return (
      <div>
        <PageHeader eyebrow="Checkout Complete" title="Purchase orders created" />
        <div className="editorial-card p-6 sm:p-8">
          <div className="flex items-start gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-[#E3F1E8] text-[#1F5C42]">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <div>
              <h2 className="font-display text-2xl font-semibold text-[#1B241E]">
                Split cleanly into {createdOrders.length} supplier PO{createdOrders.length === 1 ? '' : 's'}
              </h2>
              <p className="mt-1 text-sm text-[#5A655D]">
                Each supplier received their own immutable purchase order and invoice. Follow fulfillment or settle
                invoices from any order page below.
              </p>
            </div>
          </div>

          <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2">
            {createdOrders.map((po) => (
              <Link
                key={po.id}
                to={`/orders/${po.id}`}
                className="flex flex-col justify-between rounded-2xl border border-[#E4DFD5] bg-[#FAF8F4] p-5 transition hover:border-[#1F5C42]"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="tabular-nums text-xs font-semibold text-[#1F5C42]">{po.po_number}</p>
                    <h3 className="font-display mt-0.5 text-lg font-semibold text-[#1B241E]">
                      {po.supplier_snapshot_name || po.supplier_name}
                    </h3>
                  </div>
                  <StatusBadge status={po.status} />
                </div>
                <div className="mt-4 flex items-center justify-between border-t border-[#E4DFD5] pt-3 text-sm">
                  <span className="tabular-nums font-semibold text-[#1B241E]">{formatMoney(po.total_cents)}</span>
                  <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#1F5C42]">
                    View PO <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                </div>
              </Link>
            ))}
          </div>

          <div className="mt-6 flex flex-wrap gap-3">
            <Link
              to="/orders"
              className="rounded-xl bg-[#1F5C42] px-5 py-2.5 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
            >
              View all orders
            </Link>
            <Link
              to="/marketplace"
              className="rounded-xl border border-[#E4DFD5] bg-white px-5 py-2.5 text-sm font-medium text-[#1B241E] hover:bg-[#F2EFE8]"
            >
              Continue shopping
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className={groups.length > 0 ? 'pb-24 lg:pb-0' : ''}>
      <PageHeader
        eyebrow="Smart Cart"
        title="Multi-supplier checkout"
        description="Items are grouped by supplier with live bulk-tier rates, MOQ checks, and free-delivery meters. Checkout atomically splits into separate POs."
        actions={
          groups.length > 0 && (
            <button
              type="button"
              onClick={() => void clearCart().then(() => toast.info('Cart cleared'))}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#E4DFD5] bg-white px-3.5 py-2 text-xs font-semibold text-[#8F2D22] hover:bg-[#FDF6F5]"
            >
              <Trash2 className="h-3.5 w-3.5" /> Clear cart
            </button>
          )
        }
      />

      {loading && !cart ? (
        <div className="h-48 animate-pulse rounded-2xl bg-[#F2EFE8]" />
      ) : groups.length === 0 ? (
        <EmptyState
          icon={<ShoppingCart className="h-6 w-6" />}
          title="Your pantry cart is empty"
          description="Browse wholesale staples with bulk tier discounts or load a recurring par list in one click."
          action={
            <div className="flex flex-wrap justify-center gap-3">
              <Link to="/marketplace" className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4]">
                Browse catalog
              </Link>
              <Link to="/par-lists" className="rounded-xl border border-[#E4DFD5] bg-white px-4 py-2 text-sm font-medium text-[#1B241E]">
                Open Par Lists
              </Link>
            </div>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Supplier Grouped Cards */}
          <div className="space-y-5 lg:col-span-8">
            {groups.map((group) => {
              const moqMet = group.min_order_cents <= 0 || group.subtotal_cents >= group.min_order_cents;
              const moqRemaining = Math.max(0, group.min_order_cents - group.subtotal_cents);
              const freeThresh = group.free_delivery_threshold_cents;
              const freeMet = freeThresh !== null && group.subtotal_cents >= freeThresh;
              const freeRemaining = freeThresh !== null ? Math.max(0, freeThresh - group.subtotal_cents) : 0;
              const appliedFee = group.applied_delivery_fee_cents ?? (freeMet ? 0 : group.delivery_fee_cents);
              const blocking = group.blocking_issues ?? [];

              return (
                <section key={group.supplier_id} className="editorial-card overflow-hidden">
                  <div className="border-b border-[#E4DFD5] bg-[#FAF8F4] p-5">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <Link
                            to={`/suppliers/${group.supplier_id}`}
                            className="font-display text-xl font-semibold text-[#1B241E] hover:text-[#1F5C42]"
                          >
                            {group.supplier_name}
                          </Link>
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                              moqMet
                                ? 'bg-[#E8F1EC] text-[#1F5C42]'
                                : 'bg-[#FAF2DB] text-[#876207]'
                            }`}
                          >
                            {moqMet ? (
                              <>
                                <CheckCircle2 className="h-3 w-3 shrink-0" /> MOQ met
                              </>
                            ) : (
                              `Needs ${formatMoney(moqRemaining)}`
                            )}
                          </span>
                        </div>
                        {group.city && (
                          <p className="text-xs text-[#5A655D]">
                            {group.city}, {group.state}
                          </p>
                        )}
                      </div>
                      <div className="text-right text-xs">
                        <span className="text-[#5A655D]">Supplier PO total</span>
                        <p className="tabular-nums font-display text-lg font-semibold text-[#1B241E]">
                          {formatMoney(group.total_cents)}
                        </p>
                      </div>
                    </div>

                    {/* MOQ & Free Delivery Progress Bars */}
                    <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
                      {group.min_order_cents > 0 && (
                        <div>
                          <div className="mb-1 flex justify-between text-xs">
                            <span className={`inline-flex items-center gap-1 font-semibold ${moqMet ? 'text-[#1F5C42]' : 'text-[#B8860B]'}`}>
                              {moqMet && <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#1F5C42]" />}
                              {moqMet ? 'Minimum order met' : `Add ${formatMoney(moqRemaining)} to meet MOQ`}
                            </span>
                            <span className="tabular-nums text-[#5A655D]">
                              {formatMoney(group.subtotal_cents)} / {formatMoney(group.min_order_cents)}
                            </span>
                          </div>
                          <ProgressBar
                            value={group.subtotal_cents}
                            max={group.min_order_cents}
                            tone={moqMet ? 'herb' : 'saffron'}
                            label={`MOQ progress for ${group.supplier_name}`}
                          />
                          {!moqMet && (
                            <Link
                              to={`/suppliers/${group.supplier_id}`}
                              className="mt-1.5 inline-block text-xs font-semibold text-[#1F5C42] hover:underline"
                            >
                              Browse supplier →
                            </Link>
                          )}
                        </div>
                      )}

                      {freeThresh !== null && freeThresh > 0 && (
                        <div>
                          <div className="mb-1 flex justify-between text-xs">
                            <span className="inline-flex items-center gap-1 font-medium text-[#1B241E]">
                              {freeMet ? (
                                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#1F5C42]" />
                              ) : (
                                <Truck className="h-3.5 w-3.5 shrink-0 text-[#1F5C42]" />
                              )}
                              {freeMet ? 'Free delivery unlocked!' : `${formatMoney(freeRemaining)} to free delivery`}
                            </span>
                            <span className="tabular-nums text-[#5A655D]">{formatMoney(freeThresh, true)}+</span>
                          </div>
                          <ProgressBar
                            value={group.subtotal_cents}
                            max={freeThresh}
                            tone={freeMet ? 'herb' : 'terracotta'}
                            label={`Free delivery progress for ${group.supplier_name}`}
                          />
                        </div>
                      )}
                    </div>

                    {blocking.length > 0 && (
                      <div role="alert" className="mt-4 flex items-start gap-2 rounded-xl border border-[#E6C0BA] bg-[#FDF6F5] p-3 text-xs text-[#8F2D22]">
                        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                        <ul className="space-y-0.5">
                          {blocking.map((msg, i) => (
                            <li key={i}>{msg}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>

                  {/* Line Items */}
                  <ul className="divide-y divide-[#ECE7DC]">
                    {group.items.map((item) => {
                      const title = item.name || item.product_name || `Product #${item.product_id}`;
                      return (
                        <li key={item.product_id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
                          <div className="min-w-0 flex-1">
                            <Link
                              to={`/products/${item.product_id}`}
                              className="text-sm font-semibold text-[#1B241E] hover:text-[#1F5C42]"
                            >
                              {title}
                            </Link>
                            <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-[#5A655D]">
                              {item.sku && <span className="tabular-nums uppercase">{item.sku}</span>}
                              <span className="tabular-nums font-medium text-[#1B241E]">
                                {formatMoney(item.unit_price_cents)} / {item.unit || 'unit'}
                              </span>
                              {item.tier_min_qty_applied && (
                                <span className="rounded-full bg-[#E3F1E8] px-2 py-0.5 text-[10px] font-semibold text-[#174732]">
                                  Tier {item.tier_min_qty_applied}+ applied
                                </span>
                              )}
                            </div>
                            {item.issues && item.issues.length > 0 && (
                              <p className="mt-1 text-xs font-medium text-[#B33A2B]">{item.issues.join(' · ')}</p>
                            )}
                          </div>

                          <div className="flex items-center justify-between gap-4 sm:justify-end">
                            <div className="inline-flex items-center rounded-xl border border-[#DDD6C7] bg-[#FAF8F4]">
                              <button
                                type="button"
                                onClick={() => void handleQty(item.product_id, item.qty - 1)}
                                aria-label={`Decrease quantity of ${title}`}
                                className="p-2 hover:bg-[#ECE7DC] rounded-l-xl"
                              >
                                <Minus className="h-3.5 w-3.5" />
                              </button>
                              <span className="tabular-nums w-10 text-center text-sm font-semibold">{item.qty}</span>
                              <button
                                type="button"
                                onClick={() => void handleQty(item.product_id, item.qty + 1)}
                                aria-label={`Increase quantity of ${title}`}
                                className="p-2 hover:bg-[#ECE7DC] rounded-r-xl"
                              >
                                <Plus className="h-3.5 w-3.5" />
                              </button>
                            </div>

                            <div className="w-24 text-right">
                              <p className="tabular-nums text-sm font-semibold text-[#1B241E]">
                                {formatMoney(item.line_subtotal_cents)}
                              </p>
                              <button
                                type="button"
                                onClick={() => void handleQty(item.product_id, 0)}
                                className="mt-0.5 text-[11px] font-medium text-[#8F2D22] hover:underline"
                              >
                                Remove
                              </button>
                            </div>
                          </div>
                        </li>
                      );
                    })}
                  </ul>

                  <div className="flex flex-wrap items-center justify-end gap-6 border-t border-[#ECE7DC] bg-[#FAF8F4] px-5 py-3 text-xs text-[#5A655D]">
                    <span>
                      Subtotal <strong className="tabular-nums text-[#1B241E]">{formatMoney(group.subtotal_cents)}</strong>
                    </span>
                    <span>
                      Tax <strong className="tabular-nums text-[#1B241E]">{formatMoney(group.tax_cents)}</strong>
                    </span>
                    <span>
                      Delivery{' '}
                      <strong className={`tabular-nums ${appliedFee === 0 ? 'text-[#1F5C42]' : 'text-[#1B241E]'}`}>
                        {appliedFee === 0 ? 'Free' : formatMoney(appliedFee)}
                      </strong>
                    </span>
                  </div>
                </section>
              );
            })}
          </div>

          {/* Checkout Panel */}
          <aside id="cart-checkout-panel" className="scroll-mt-24 lg:col-span-4">
            <form onSubmit={handleCheckout} className="editorial-card sticky top-22 p-5 sm:p-6">
              <h2 className="font-display text-xl font-semibold text-[#1B241E]">Order Summary</h2>
              <p className="mt-0.5 text-xs text-[#5A655D]">
                Will create <strong>{groups.length}</strong> purchase order{groups.length === 1 ? '' : 's'} ·{' '}
                <span className={`font-semibold ${readyCount === groups.length ? 'text-[#1F5C42]' : 'text-[#B8860B]'}`}>
                  {readyCount} of {groups.length} ready for checkout
                </span>
              </p>

              <dl className="mt-5 space-y-2.5 border-y border-[#ECE7DC] py-4 text-sm">
                <div className="flex justify-between">
                  <dt className="text-[#5A655D]">Subtotal</dt>
                  <dd className="tabular-nums font-medium text-[#1B241E]">{formatMoney(cart?.subtotal_cents)}</dd>
                </div>
                {totalSavingsCents > 0 && (
                  <div className="flex justify-between text-[#1F5C42]">
                    <dt className="font-medium">Bulk tier savings</dt>
                    <dd className="tabular-nums font-semibold">−{formatMoney(totalSavingsCents)}</dd>
                  </div>
                )}
                <div className="flex justify-between">
                  <dt className="text-[#5A655D]">Estimated tax</dt>
                  <dd className="tabular-nums font-medium text-[#1B241E]">{formatMoney(cart?.tax_cents)}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#5A655D]">Delivery fees</dt>
                  <dd className="tabular-nums font-medium text-[#1B241E]">
                    {cart?.delivery_fee_cents === 0 ? 'Free' : formatMoney(cart?.delivery_fee_cents)}
                  </dd>
                </div>
                <div className="flex justify-between border-t border-[#ECE7DC] pt-3 text-base font-semibold">
                  <dt>Total</dt>
                  <dd className="font-display tabular-nums text-xl text-[#1B241E]">
                    {formatMoney(cart?.total_cents)}
                  </dd>
                </div>
              </dl>

              <div className="mt-5 space-y-3.5">
                <div>
                  <label htmlFor="chk-addr" className="mb-1 block text-xs font-semibold text-[#1B241E]">
                    Delivery Address *
                  </label>
                  <textarea
                    id="chk-addr"
                    rows={2}
                    required
                    value={deliveryAddress}
                    onChange={(e) => setDeliveryAddress(e.target.value)}
                    placeholder="480 Valencia St, San Francisco, CA 94103"
                    className="w-full resize-none rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm leading-snug focus:border-[#1F5C42] focus:bg-white focus:outline-none"
                  />
                </div>
                <div>
                  <label htmlFor="chk-date" className="mb-1 block text-xs font-semibold text-[#1B241E]">
                    Requested Delivery Date
                  </label>
                  <input
                    id="chk-date"
                    type="date"
                    value={deliveryDate}
                    onChange={(e) => setDeliveryDate(e.target.value)}
                    className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
                  />
                </div>
                <div>
                  <label htmlFor="chk-notes" className="mb-1 block text-xs font-semibold text-[#1B241E]">
                    Receiving Notes
                  </label>
                  <textarea
                    id="chk-notes"
                    rows={2}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Back alley gate code, preferred morning window…"
                    className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
                  />
                </div>
              </div>

              {checkoutError && (
                <p role="alert" className="mt-4 rounded-xl border border-[#E6C0BA] bg-[#FDF6F5] p-3 text-xs text-[#8F2D22]">
                  {checkoutError}
                </p>
              )}

              {hasBlocking && (
                <p className="mt-4 rounded-xl border border-[#EBD391] bg-[#FAF2DB] p-3 text-xs text-[#876207]">
                  Resolve all MOQ or stock warnings above before placing purchase orders.
                </p>
              )}

              <button
                type="submit"
                disabled={submitting || hasBlocking}
                className="mt-5 w-full rounded-xl bg-[#1F5C42] px-5 py-3 text-sm font-semibold text-[#FAF8F4] shadow-sm transition hover:bg-[#174732] disabled:cursor-not-allowed disabled:opacity-45"
              >
                {submitting ? 'Submitting purchase orders…' : `Place ${groups.length} Purchase Order${groups.length === 1 ? '' : 's'}`}
              </button>
              <p className="mt-2.5 text-center text-[11px] text-[#5A655D]">
                Protected by idempotency key. Server recomputes final totals atomically.
              </p>
            </form>
          </aside>
        </div>
      )}

      {/* Mobile Sticky Checkout Bar (div, not section.editorial-card) */}
      {groups.length > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-30 border-t border-[#E4DFD5] bg-white/95 px-4 py-3 shadow-[0_-8px_24px_-12px_rgba(27,36,30,0.16)] backdrop-blur-md lg:hidden">
          <div className="mx-auto flex max-w-7xl items-center justify-between gap-4">
            <div className="min-w-0">
              <p className="font-display tabular-nums text-lg leading-tight font-semibold text-[#1B241E]">
                {formatMoney(cart?.total_cents)}
              </p>
              <p className="tabular-nums text-[11px] font-medium text-[#5A655D]">
                {readyCount}/{groups.length} ready
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
                document.getElementById('cart-checkout-panel')?.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
              }}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-[#1F5C42] px-5 py-2.5 text-sm font-semibold text-[#FAF8F4] shadow-sm transition hover:bg-[#174732] active:scale-[0.98] motion-reduce:active:scale-100"
            >
              Checkout <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
