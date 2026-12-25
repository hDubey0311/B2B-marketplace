import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  BadgeCheck,
  Clock,
  Leaf,
  MapPin,
  MessageSquare,
  Minus,
  Plus,
  ShoppingCart,
  TrendingDown,
} from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { Product } from '../../types/api';
import { computeBestTier, formatMoney, getCategoryIllustration, parseTags } from '../../lib/format';
import { ErrorState, RatingStars } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useCart } from '../../context/CartContext';
import { useToast } from '../../context/ToastContext';
import { Modal } from '../../components/Modal';

export function ProductDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const { addItem } = useCart();
  const toast = useToast();
  const navigate = useNavigate();

  const [product, setProduct] = useState<Product | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [qty, setQty] = useState(1);
  const [note, setNote] = useState('');
  const [adding, setAdding] = useState(false);

  const [msgOpen, setMsgOpen] = useState(false);
  const [msgBody, setMsgBody] = useState('');
  const [sendingMsg, setSendingMsg] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError('');
    try {
      const data = await api.get<Product>(`/products/${id}`);
      setProduct(data);
      setQty(Math.max(1, data.moq || 1));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  const tierCalc = useMemo(() => {
    if (!product) return null;
    return computeBestTier(product.base_price_cents, product.price_tiers, qty);
  }, [product, qty]);

  const sortedTiers = useMemo(() => {
    if (!product) return [];
    return [...(product.price_tiers || [])].sort((a, b) => a.min_qty - b.min_qty);
  }, [product]);

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
          <div className="h-80 animate-pulse rounded-3xl bg-[#F2EFE8] lg:col-span-6" />
          <div className="space-y-4 lg:col-span-6">
            <div className="h-6 w-1/3 animate-pulse rounded bg-[#F2EFE8]" />
            <div className="h-10 w-3/4 animate-pulse rounded bg-[#F2EFE8]" />
            <div className="h-24 animate-pulse rounded-xl bg-[#F2EFE8]" />
          </div>
        </div>
      </div>
    );
  }

  if (error || !product || !tierCalc) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-12">
        <ErrorState message={error || 'Product not found.'} onRetry={load} />
      </div>
    );
  }

  const tags = parseTags(product.tags);
  const belowMoq = qty < product.moq;
  const overStock = qty > product.stock_qty;
  const canAdd = user?.role === 'restaurant' && !belowMoq && !overStock && product.stock_qty > 0;

  const handleAdd = async () => {
    if (!user) {
      navigate(`/login?next=${encodeURIComponent(`/products/${product.id}`)}`);
      return;
    }
    if (!canAdd) return;
    setAdding(true);
    try {
      await addItem(product.id, qty, note.trim());
      toast.success('Added to cart', `${qty} × ${product.name}`);
    } catch (err) {
      toast.error('Could not add to cart', errorMessage(err));
    } finally {
      setAdding(false);
    }
  };

  const handleMessageSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!msgBody.trim()) return;
    setSendingMsg(true);
    try {
      const thread = await api.post<{ id: number }>('/messages/threads', {
        supplier_id: product.supplier_id,
        subject: `Question about ${product.name} (${product.sku})`,
        body: msgBody.trim(),
      });
      toast.success('Message sent');
      setMsgOpen(false);
      setMsgBody('');
      navigate(`/messages?thread=${thread.id}`);
    } catch (err) {
      toast.error('Could not send message', errorMessage(err));
    } finally {
      setSendingMsg(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-5 flex flex-wrap items-center gap-2 text-sm text-[#5A655D]">
        <Link to="/marketplace" className="inline-flex items-center gap-1 hover:text-[#1F5C42]">
          <ArrowLeft className="h-4 w-4" /> Marketplace
        </Link>
        {product.category_name && (
          <>
            <span>/</span>
            <Link
              to={`/marketplace?category=${encodeURIComponent(product.category_slug || '')}`}
              className="hover:text-[#1F5C42]"
            >
              {product.category_name}
            </Link>
          </>
        )}
      </div>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        {/* Left: Artwork & Specs */}
        <div className="space-y-6 lg:col-span-6">
          <div className="editorial-card overflow-hidden p-3">
            <img
              src={getCategoryIllustration(product.category_slug || product.category_name)}
              alt={product.name}
              className="aspect-[3/2] w-full rounded-xl object-cover"
            />
          </div>

          <div className="editorial-card p-6">
            <h2 className="text-xs font-semibold tracking-[0.12em] text-[#5A655D] uppercase">Product Details</h2>
            <p className="mt-3 text-sm leading-relaxed text-[#2C372F]">{product.description}</p>
            <dl className="mt-5 grid grid-cols-2 gap-4 border-t border-[#ECE7DC] pt-4 text-sm sm:grid-cols-3">
              <div>
                <dt className="text-xs text-[#5A655D]">SKU</dt>
                <dd className="tabular-nums mt-0.5 font-semibold text-[#1B241E]">{product.sku}</dd>
              </div>
              <div>
                <dt className="text-xs text-[#5A655D]">Pack Size</dt>
                <dd className="mt-0.5 font-semibold text-[#1B241E]">{product.pack_size || product.unit}</dd>
              </div>
              <div>
                <dt className="text-xs text-[#5A655D]">Origin</dt>
                <dd className="mt-0.5 font-semibold text-[#1B241E]">{product.origin_region || 'Regional'}</dd>
              </div>
              <div>
                <dt className="text-xs text-[#5A655D]">Lead Time</dt>
                <dd className="tabular-nums mt-0.5 inline-flex items-center gap-1 font-semibold text-[#1B241E]">
                  <Clock className="h-3.5 w-3.5 text-[#1F5C42]" /> {product.lead_time_days} day(s)
                </dd>
              </div>
              <div>
                <dt className="text-xs text-[#5A655D]">Available Stock</dt>
                <dd className="tabular-nums mt-0.5 font-semibold text-[#1B241E]">
                  {product.stock_qty} {product.unit}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-[#5A655D]">Tax Rate</dt>
                <dd className="tabular-nums mt-0.5 font-semibold text-[#1B241E]">
                  {(product.tax_rate_bps / 100).toFixed(2)}%
                </dd>
              </div>
            </dl>
          </div>
        </div>

        {/* Right: Pricing Calculator & Add to Cart */}
        <div className="space-y-5 lg:col-span-6">
          <div className="editorial-card p-6 sm:p-7">
            <div className="flex flex-wrap items-center gap-2">
              {Boolean(product.is_organic) && (
                <span className="inline-flex items-center gap-1 rounded-full bg-[#E8F1EC] px-2.5 py-0.5 text-xs font-medium text-[#1F5C42]">
                  <Leaf className="h-3 w-3" /> Organic
                </span>
              )}
              {Boolean(product.is_local) && (
                <span className="inline-flex items-center gap-1 rounded-full bg-[#F9EDE6] px-2.5 py-0.5 text-xs font-medium text-[#C45A2C]">
                  <MapPin className="h-3 w-3" /> Local Harvest
                </span>
              )}
              {tags.map((t) => (
                <span key={t} className="rounded-full bg-[#F2EFE8] px-2.5 py-0.5 text-xs text-[#5A655D] capitalize">
                  {t}
                </span>
              ))}
            </div>

            <h1 className="font-display mt-3 text-3xl font-semibold text-[#1B241E]">{product.name}</h1>

            <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
              <Link
                to={`/suppliers/${product.supplier_id}`}
                className="inline-flex items-center gap-1.5 font-semibold text-[#1F5C42] hover:underline"
              >
                {product.supplier_name || 'Supplier'}
                {product.supplier_verification_status === 'verified' && <BadgeCheck className="h-4 w-4" />}
              </Link>
              {product.supplier_avg_rating !== undefined && (
                <RatingStars rating={product.supplier_avg_rating} count={product.supplier_review_count} />
              )}
            </div>

            {/* Live Unit Price Readout */}
            <div className="mt-6 flex flex-wrap items-end justify-between gap-4 border-y border-[#ECE7DC] py-5">
              <div>
                <p className="text-xs font-medium text-[#5A655D] uppercase tracking-[0.08em]">Active Unit Price</p>
                <div className="mt-1 flex items-baseline gap-2.5">
                  <span className="font-display tabular-nums text-4xl font-semibold text-[#1B241E]">
                    {formatMoney(tierCalc.unitPriceCents)}
                  </span>
                  <span className="text-sm text-[#5A655D]">/ {product.unit}</span>
                  {tierCalc.appliedTier && (
                    <span className="tabular-nums text-sm text-[#869087] line-through">
                      {formatMoney(product.base_price_cents)}
                    </span>
                  )}
                </div>
              </div>
              {tierCalc.savingsCents > 0 && (
                <div className="inline-flex items-center gap-1.5 rounded-xl bg-[#E3F1E8] px-3 py-2 text-xs font-semibold text-[#174732]">
                  <TrendingDown className="h-4 w-4" />
                  Saving <span className="tabular-nums">{formatMoney(tierCalc.savingsCents)}</span> ({tierCalc.savingsPct}%)
                </div>
              )}
            </div>

            {/* Tiered Bulk Pricing Table */}
            {sortedTiers.length > 0 && (
              <div className="mt-5">
                <p className="mb-2 text-xs font-semibold tracking-[0.08em] text-[#5A655D] uppercase">
                  Bulk Volume Tiers (click to jump quantity)
                </p>
                <div className="overflow-hidden rounded-xl border border-[#E4DFD5]">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-[#FAF8F4] text-xs font-semibold text-[#5A655D]">
                      <tr>
                        <th className="px-3.5 py-2">Quantity</th>
                        <th className="px-3.5 py-2">Unit Rate</th>
                        <th className="px-3.5 py-2 text-right">Savings</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#ECE7DC]">
                      <tr
                        onClick={() => setQty(product.moq)}
                        className={`cursor-pointer transition hover:bg-[#FAF8F4] ${
                          !tierCalc.appliedTier ? 'bg-[#E8F1EC]/70 font-semibold' : ''
                        }`}
                      >
                        <td className="tabular-nums px-3.5 py-2">
                          {product.moq}–{sortedTiers[0].min_qty - 1} {product.unit}
                        </td>
                        <td className="tabular-nums px-3.5 py-2">{formatMoney(product.base_price_cents)}</td>
                        <td className="px-3.5 py-2 text-right text-xs text-[#5A655D]">Standard</td>
                      </tr>
                      {sortedTiers.map((tier, idx) => {
                        const isActive = tierCalc.appliedTier?.min_qty === tier.min_qty;
                        const nextMin = sortedTiers[idx + 1]?.min_qty;
                        const pctOff = Math.round((1 - tier.unit_price_cents / product.base_price_cents) * 100);
                        return (
                          <tr
                            key={tier.min_qty}
                            onClick={() => setQty(Math.min(product.stock_qty || tier.min_qty, tier.min_qty))}
                            className={`cursor-pointer transition hover:bg-[#FAF8F4] ${
                              isActive ? 'bg-[#E8F1EC] font-semibold text-[#174732]' : ''
                            }`}
                          >
                            <td className="tabular-nums px-3.5 py-2">
                              {nextMin ? `${tier.min_qty}–${nextMin - 1}` : `${tier.min_qty}+`} {product.unit}
                            </td>
                            <td className="tabular-nums px-3.5 py-2">{formatMoney(tier.unit_price_cents)}</td>
                            <td className="tabular-nums px-3.5 py-2 text-right text-xs font-semibold text-[#C45A2C]">
                              −{pctOff}%
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                {tierCalc.nextTier && (
                  <p className="mt-2 text-xs text-[#5A655D]">
                    Add <strong className="tabular-nums text-[#C45A2C]">{tierCalc.qtyToNextTier}</strong> more{' '}
                    {product.unit} to unlock{' '}
                    <strong className="tabular-nums text-[#1B241E]">
                      {formatMoney(tierCalc.nextTier.unit_price_cents)}/{product.unit}
                    </strong>
                    .
                  </p>
                )}
              </div>
            )}

            {/* Quantity Stepper + Live Total */}
            <div className="mt-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <label htmlFor="product-qty" className="block text-xs font-semibold text-[#1B241E]">
                    Quantity (MOQ: <span className="tabular-nums">{product.moq}</span>)
                  </label>
                  <div className="mt-1.5 inline-flex items-center rounded-xl border border-[#DDD6C7] bg-[#FAF8F4]">
                    <button
                      type="button"
                      onClick={() => setQty((q) => Math.max(1, q - 1))}
                      aria-label="Decrease quantity"
                      className="p-2.5 text-[#1B241E] hover:bg-[#ECE7DC] rounded-l-xl"
                    >
                      <Minus className="h-4 w-4" />
                    </button>
                    <input
                      id="product-qty"
                      type="number"
                      min={1}
                      max={product.stock_qty || undefined}
                      value={qty}
                      onChange={(e) => setQty(Math.max(1, Number.parseInt(e.target.value, 10) || 1))}
                      className="tabular-nums w-16 bg-transparent text-center text-sm font-semibold text-[#1B241E] focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setQty((q) => q + 1)}
                      aria-label="Increase quantity"
                      className="p-2.5 text-[#1B241E] hover:bg-[#ECE7DC] rounded-r-xl"
                    >
                      <Plus className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                <div className="text-right">
                  <p className="text-xs text-[#5A655D]">Estimated line subtotal</p>
                  <p className="font-display tabular-nums text-2xl font-semibold text-[#1B241E]">
                    {formatMoney(tierCalc.lineSubtotalCents)}
                  </p>
                  <p className="text-[11px] text-[#5A655D]">Tax &amp; delivery confirmed at checkout</p>
                </div>
              </div>

              {(belowMoq || overStock) && (
                <p role="alert" className="rounded-xl border border-[#E6C0BA] bg-[#FDF6F5] px-3.5 py-2 text-xs font-medium text-[#8F2D22]">
                  {belowMoq
                    ? `Minimum order quantity for this item is ${product.moq} ${product.unit}.`
                    : `Only ${product.stock_qty} ${product.unit} currently in stock.`}
                </p>
              )}

              {user?.role === 'restaurant' && (
                <div>
                  <label htmlFor="line-note" className="mb-1 block text-xs font-medium text-[#5A655D]">
                    Line note (optional)
                  </label>
                  <input
                    id="line-note"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="e.g. Prefer firm ripeness for Friday service"
                    className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
                  />
                </div>
              )}

              <div className="flex flex-wrap gap-3 pt-1">
                {!user ? (
                  <button
                    type="button"
                    onClick={handleAdd}
                    className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-[#1F5C42] px-5 py-3 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
                  >
                    Sign in to order wholesale
                  </button>
                ) : user.role === 'restaurant' ? (
                  <button
                    type="button"
                    disabled={!canAdd || adding}
                    onClick={handleAdd}
                    className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-[#1F5C42] px-5 py-3 text-sm font-semibold text-[#FAF8F4] transition hover:bg-[#174732] disabled:cursor-not-allowed disabled:opacity-45"
                  >
                    <ShoppingCart className="h-4 w-4" />
                    {adding ? 'Adding to cart…' : `Add ${qty} to Cart`}
                  </button>
                ) : (
                  <Link
                    to="/supplier/catalog"
                    className="flex flex-1 items-center justify-center rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] px-5 py-3 text-sm font-semibold text-[#1B241E]"
                  >
                    Viewing as {user.role}
                  </Link>
                )}

                {user?.role === 'restaurant' && (
                  <button
                    type="button"
                    onClick={() => setMsgOpen(true)}
                    className="inline-flex items-center justify-center gap-2 rounded-xl border border-[#CFC7B8] bg-white px-4 py-3 text-sm font-semibold text-[#1B241E] transition hover:border-[#1F5C42]"
                  >
                    <MessageSquare className="h-4 w-4" /> Ask Supplier
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      <Modal
        open={msgOpen}
        onClose={() => setMsgOpen(false)}
        title={`Ask ${product.supplier_name || 'Supplier'}`}
        subtitle={`Product: ${product.name} (${product.sku})`}
      >
        <form onSubmit={handleMessageSupplier} className="space-y-4">
          <textarea
            required
            rows={4}
            value={msgBody}
            onChange={(e) => setMsgBody(e.target.value)}
            placeholder="Ask about harvest dates, pack specs, substitutions, or larger volume pricing…"
            className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2.5 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setMsgOpen(false)} className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm font-medium">
              Cancel
            </button>
            <button
              type="submit"
              disabled={sendingMsg}
              className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732] disabled:opacity-50"
            >
              {sendingMsg ? 'Sending…' : 'Send inquiry'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
