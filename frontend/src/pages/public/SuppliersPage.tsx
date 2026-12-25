import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, BadgeCheck, Clock, MapPin, MessageSquare, Search, Truck, X } from 'lucide-react';
import { api, buildQuery, errorMessage } from '../../lib/api';
import type { PaginatedResponse, Product, Review, SupplierDetailResponse, SupplierProfile } from '../../types/api';
import { formatDate, formatDistance, formatMoney } from '../../lib/format';
import { ProductCard } from '../../components/ProductCard';
import { CardSkeleton, EmptyState, ErrorState, PageHeader, RatingStars, StatusBadge } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Modal } from '../../components/Modal';

export function SuppliersPage() {
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [verifiedOnly, setVerifiedOnly] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const qs = buildQuery({
        q: query.trim() || undefined,
        verified_only: verifiedOnly ? 'true' : undefined,
        page_size: 24,
      });
      const res = await api.get<PaginatedResponse<SupplierProfile>>(`/suppliers${qs}`);
      setSuppliers(res.items ?? []);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [query, verifiedOnly]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <PageHeader
        eyebrow="Purveyor Directory"
        title="Independent farms, docks & specialty suppliers"
        description="Inspect delivery zones, lead times, minimum orders, and verified kitchen reviews before building your order."
      />

      <div className="editorial-card mb-6 flex flex-col gap-3 bg-white/95 p-4 backdrop-blur-md sm:flex-row sm:items-center sm:justify-between lg:sticky lg:top-[4.5rem] lg:z-20 lg:shadow-[0_6px_20px_-14px_rgba(27,36,30,0.16)]">
        <div className="relative flex-1 max-w-md">
          <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#5A655D]" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by name, specialty, or city…"
            aria-label="Search suppliers"
            className={`w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] py-2 pl-10 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none ${
              query ? 'pr-9' : 'pr-4'
            }`}
          />
          {query && (
            <button
              type="button"
              aria-label="Clear search"
              onClick={() => setQuery('')}
              className="absolute top-1/2 right-2 -translate-y-1/2 rounded-md p-1 text-[#5A655D] transition hover:bg-[#ECE7DC] hover:text-[#1B241E]"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
        <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-[#1B241E]">
          <input
            type="checkbox"
            checked={verifiedOnly}
            onChange={(e) => setVerifiedOnly(e.target.checked)}
            className="h-4 w-4 rounded accent-[#1F5C42]"
          />
          Verified suppliers only
        </label>
      </div>

      {loading ? (
        <CardSkeleton count={6} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : suppliers.length === 0 ? (
        <EmptyState
          title="No suppliers found"
          description="Try clearing your search term or toggling the verified filter."
        />
      ) : (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
          {suppliers.map((sup) => (
            <Link
              key={sup.id}
              to={`/suppliers/${sup.id}`}
              className="editorial-card editorial-card-hover flex h-full flex-col p-6"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <h2 className="font-display truncate text-xl font-semibold text-[#1B241E]">
                      {sup.business_name}
                    </h2>
                    {sup.verification_status === 'verified' && (
                      <BadgeCheck className="h-4 w-4 shrink-0 text-[#1F5C42]" />
                    )}
                  </div>
                  <p className="mt-0.5 text-xs font-semibold text-[#C45A2C]">{sup.specialty}</p>
                </div>
                <StatusBadge status={sup.verification_status} />
              </div>

              <p className="mt-3 line-clamp-2 text-sm leading-relaxed text-[#5A655D]">
                {sup.tagline || sup.description}
              </p>

              <div className="mt-4 grid grid-cols-2 gap-2 rounded-xl bg-[#FAF8F4] p-3 text-xs">
                <div>
                  <span className="text-[#5A655D]">Min order</span>
                  <p className="tabular-nums mt-0.5 font-semibold text-[#1B241E]">
                    {formatMoney(sup.min_order_cents, true)}
                  </p>
                </div>
                <div>
                  <span className="text-[#5A655D]">Delivery fee</span>
                  <p className="tabular-nums mt-0.5 font-semibold text-[#1B241E]">
                    {formatMoney(sup.delivery_fee_cents)}
                  </p>
                </div>
                <div>
                  <span className="text-[#5A655D]">Lead time</span>
                  <p className="tabular-nums mt-0.5 font-semibold text-[#1B241E]">{sup.base_lead_days} day(s)</p>
                </div>
                <div>
                  <span className="text-[#5A655D]">Radius</span>
                  <p className="tabular-nums mt-0.5 font-semibold text-[#1B241E]">
                    {sup.service_radius_miles} mi
                  </p>
                </div>
              </div>

              <div className="mt-auto flex items-center justify-between border-t border-[#ECE7DC] pt-4 text-xs text-[#5A655D]">
                <RatingStars rating={sup.avg_rating || 0} count={sup.review_count} />
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5 text-[#1F5C42]" />
                  {sup.city}, {sup.state}
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

export function SupplierDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();

  const [supplier, setSupplier] = useState<SupplierProfile | null>(null);
  const [products, setProducts] = useState<Product[]>([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [msgOpen, setMsgOpen] = useState(false);
  const [msgSubject, setMsgSubject] = useState('');
  const [msgBody, setMsgBody] = useState('');
  const [sending, setSending] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.get<SupplierDetailResponse | SupplierProfile>(`/suppliers/${id}`);
      if ('supplier' in res && res.supplier) {
        setSupplier(res.supplier);
        setProducts(res.products ?? []);
        setReviews(res.reviews ?? []);
      } else {
        const s = res as SupplierProfile;
        setSupplier(s);
        const prodRes = await api.get<PaginatedResponse<Product>>(`/products?supplier_id=${s.id}&page_size=50`);
        setProducts(prodRes.items ?? []);
        setReviews([]);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!supplier || !msgSubject.trim() || !msgBody.trim()) return;
    setSending(true);
    try {
      const thread = await api.post<{ id: number }>('/messages/threads', {
        supplier_id: supplier.id,
        subject: msgSubject.trim(),
        body: msgBody.trim(),
      });
      toast.success('Message sent', `Started thread with ${supplier.business_name}`);
      setMsgOpen(false);
      setMsgSubject('');
      setMsgBody('');
      navigate(`/messages?thread=${thread.id}`);
    } catch (err) {
      toast.error('Could not send message', errorMessage(err));
    } finally {
      setSending(false);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <CardSkeleton count={4} />
      </div>
    );
  }

  if (error || !supplier) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-12">
        <ErrorState message={error || 'Supplier not found.'} onRetry={load} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <Link to="/suppliers" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-[#5A655D] hover:text-[#1F5C42]">
        <ArrowLeft className="h-4 w-4" /> Back to suppliers
      </Link>

      {/* Storefront Hero */}
      <div className="editorial-card mb-8 overflow-hidden">
        <div className="grid grid-cols-1 gap-6 p-6 sm:p-8 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <div className="flex flex-wrap items-center gap-2.5">
              <StatusBadge status={supplier.verification_status} />
              <span className="rounded-full bg-[#F2EFE8] px-2.5 py-0.5 text-xs font-medium text-[#5A655D]">
                {supplier.specialty}
              </span>
            </div>
            <h1 className="font-display mt-3 flex items-center gap-2 text-3xl font-semibold text-[#1B241E] sm:text-4xl">
              {supplier.business_name}
              {supplier.verification_status === 'verified' && <BadgeCheck className="h-7 w-7 text-[#1F5C42]" />}
            </h1>
            {supplier.tagline && <p className="mt-2 text-base font-medium text-[#C45A2C]">{supplier.tagline}</p>}
            <p className="mt-3 max-w-2xl text-sm leading-relaxed text-[#5A655D]">{supplier.description}</p>

            <div className="mt-5 flex flex-wrap items-center gap-5 text-sm text-[#5A655D]">
              <RatingStars rating={supplier.avg_rating || 0} count={supplier.review_count} size="md" />
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="h-4 w-4 text-[#1F5C42]" />
                {supplier.city}, {supplier.state} {supplier.postal_code}
                {supplier.distance_miles !== undefined && supplier.distance_miles !== null
                  ? ` · ${formatDistance(supplier.distance_miles)}`
                  : ''}
              </span>
            </div>

            {user?.role === 'restaurant' && (
              <div className="mt-6 flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => setMsgOpen(true)}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#1F5C42] px-4 py-2.5 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
                >
                  <MessageSquare className="h-4 w-4" /> Message Supplier
                </button>
                <Link
                  to={`/rfqs?supplier=${supplier.id}`}
                  className="inline-flex items-center gap-2 rounded-xl border border-[#CFC7B8] bg-white px-4 py-2.5 text-sm font-semibold text-[#1B241E] hover:border-[#1F5C42]"
                >
                  Request Custom Quote
                </Link>
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-[#E4DFD5] bg-[#FAF8F4] p-5 lg:col-span-4">
            <h2 className="text-xs font-semibold tracking-[0.1em] text-[#5A655D] uppercase">Delivery Terms</h2>
            <dl className="mt-4 space-y-3 text-sm">
              <div className="flex justify-between">
                <dt className="text-[#5A655D]">Minimum order</dt>
                <dd className="tabular-nums font-semibold text-[#1B241E]">{formatMoney(supplier.min_order_cents)}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-[#5A655D]">Delivery fee</dt>
                <dd className="tabular-nums font-semibold text-[#1B241E]">{formatMoney(supplier.delivery_fee_cents)}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-[#5A655D]">Free delivery at</dt>
                <dd className="tabular-nums font-semibold text-[#1F5C42]">
                  {supplier.free_delivery_threshold_cents !== null
                    ? formatMoney(supplier.free_delivery_threshold_cents)
                    : 'Not offered'}
                </dd>
              </div>
              <div className="flex justify-between border-t border-[#E4DFD5] pt-3">
                <dt className="inline-flex items-center gap-1.5 text-[#5A655D]">
                  <Clock className="h-4 w-4" /> Base lead time
                </dt>
                <dd className="tabular-nums font-semibold text-[#1B241E]">{supplier.base_lead_days} day(s)</dd>
              </div>
              <div className="flex justify-between">
                <dt className="inline-flex items-center gap-1.5 text-[#5A655D]">
                  <Truck className="h-4 w-4" /> Service radius
                </dt>
                <dd className="tabular-nums font-semibold text-[#1B241E]">{supplier.service_radius_miles} mi</dd>
              </div>
            </dl>
          </div>
        </div>
      </div>

      {/* Catalog */}
      <section className="mb-12">
        <div className="mb-5 flex items-baseline justify-between">
          <h2 className="font-display text-2xl font-semibold text-[#1B241E]">Wholesale Catalog</h2>
          <span className="tabular-nums text-xs text-[#5A655D]">{products.length} products</span>
        </div>
        {products.length === 0 ? (
          <EmptyState title="No active listings" description="This supplier has not published active products yet." />
        ) : (
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {products.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        )}
      </section>

      {/* Verified Reviews */}
      <section>
        <h2 className="font-display mb-5 text-2xl font-semibold text-[#1B241E]">
          Verified Kitchen Reviews ({reviews.length})
        </h2>
        {reviews.length === 0 ? (
          <EmptyState
            title="No reviews yet"
            description="Reviews are only accepted from restaurants with a delivered purchase order from this supplier."
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {reviews.map((rev) => (
              <div key={rev.id} className="editorial-card p-5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-[#1B241E]">{rev.restaurant_name || 'Verified Buyer'}</p>
                    <p className="text-xs text-[#5A655D]">{formatDate(rev.created_at)}</p>
                  </div>
                  <RatingStars rating={rev.rating} />
                </div>
                {rev.comment && <p className="mt-3 text-sm leading-relaxed text-[#2C372F]">{rev.comment}</p>}
                {rev.supplier_reply && (
                  <div className="mt-4 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] p-3 text-xs">
                    <p className="font-semibold text-[#1F5C42]">Response from {supplier.business_name}</p>
                    <p className="mt-1 leading-relaxed text-[#5A655D]">{rev.supplier_reply}</p>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      <Modal
        open={msgOpen}
        onClose={() => setMsgOpen(false)}
        title={`Message ${supplier.business_name}`}
        subtitle="Start a direct thread for availability, specs, or delivery scheduling."
      >
        <form onSubmit={handleSendMessage} className="space-y-4">
          <div>
            <label htmlFor="sup-msg-subj" className="mb-1 block text-xs font-semibold text-[#1B241E]">
              Subject
            </label>
            <input
              id="sup-msg-subj"
              required
              value={msgSubject}
              onChange={(e) => setMsgSubject(e.target.value)}
              placeholder="e.g. Weekend harvest availability"
              className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="sup-msg-body" className="mb-1 block text-xs font-semibold text-[#1B241E]">
              Message
            </label>
            <textarea
              id="sup-msg-body"
              required
              rows={4}
              value={msgBody}
              onChange={(e) => setMsgBody(e.target.value)}
              placeholder="Share quantity needs, delivery window, or prep notes…"
              className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setMsgOpen(false)}
              className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm font-medium text-[#1B241E]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={sending}
              className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732] disabled:opacity-50"
            >
              {sending ? 'Sending…' : 'Send message'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
