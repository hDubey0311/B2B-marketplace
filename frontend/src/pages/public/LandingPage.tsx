import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  BadgeCheck,
  ChefHat,
  ClipboardCheck,
  Layers,
  MapPin,
  Receipt,
  Sparkles,
  Store,
  Truck,
} from 'lucide-react';
import { api } from '../../lib/api';
import type { Category, PaginatedResponse, Product, SupplierProfile } from '../../types/api';
import { formatDistance, formatMoney, getCategoryIllustration } from '../../lib/format';
import { ProductCard } from '../../components/ProductCard';
import { CardSkeleton, RatingStars } from '../../components/ui';

export function LandingPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [featured, setFeatured] = useState<Product[]>([]);
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.allSettled([
      api.get<Category[] | PaginatedResponse<Category>>('/categories'),
      api.get<PaginatedResponse<Product>>('/products?page_size=4&sort=featured'),
      api.get<PaginatedResponse<SupplierProfile>>('/suppliers?page_size=3&verified_only=true'),
    ]).then(([catRes, prodRes, supRes]) => {
      if (!active) return;
      if (catRes.status === 'fulfilled') {
        const raw = catRes.value;
        setCategories(Array.isArray(raw) ? raw : raw.items ?? []);
      }
      if (prodRes.status === 'fulfilled') {
        setFeatured(prodRes.value.items ?? []);
      }
      if (supRes.status === 'fulfilled') {
        setSuppliers(supRes.value.items ?? []);
      }
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div>
      {/* Editorial Hero */}
      <section className="relative overflow-hidden border-b border-[#E4DFD5] bg-gradient-to-b from-[#FAF8F4] to-[#F3EFE6]">
        <div className="mx-auto grid max-w-7xl grid-cols-1 items-center gap-10 px-4 py-14 sm:px-6 sm:py-20 lg:grid-cols-12 lg:gap-12 lg:px-8">
          <div className="lg:col-span-6">
            <span className="inline-flex items-center gap-2 rounded-full border border-[#D8D1C2] bg-white/80 px-3 py-1 text-xs font-semibold tracking-[0.08em] text-[#1F5C42] uppercase">
              <Sparkles className="h-3.5 w-3.5 text-[#C45A2C]" /> B2B Culinary Marketplace
            </span>
            <h1 className="font-display mt-5 text-4xl font-semibold leading-[1.08] tracking-tight text-[#1B241E] sm:text-5xl lg:text-[3.5rem]">
              Farm-to-pass wholesale, without the clipboard.
            </h1>
            <p className="mt-5 max-w-xl text-base leading-relaxed text-[#5A655D] sm:text-lg">
              Source directly from verified growers, fishmongers, bakers, and artisan purveyors. Compare live bulk
              pricing tiers, run one-click par lists, request custom quotes, and split multi-supplier carts into clean
              purchase orders.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link
                to="/marketplace"
                className="inline-flex items-center gap-2 rounded-xl bg-[#1F5C42] px-6 py-3 text-sm font-semibold text-[#FAF8F4] shadow-sm transition hover:bg-[#174732]"
              >
                Explore Marketplace <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/register?role=supplier"
                className="inline-flex items-center gap-2 rounded-xl border border-[#CFC7B8] bg-white px-5 py-3 text-sm font-semibold text-[#1B241E] transition hover:border-[#1F5C42] hover:text-[#1F5C42]"
              >
                Sell Wholesale
              </Link>
            </div>
            <div className="mt-9 grid max-w-lg grid-cols-3 gap-4 border-t border-[#DFD9CC] pt-6">
              <div>
                <p className="font-display tabular-nums text-2xl font-semibold text-[#1B241E]">1 Cart</p>
                <p className="mt-0.5 text-xs text-[#5A655D]">Auto-split per supplier PO</p>
              </div>
              <div>
                <p className="font-display tabular-nums text-2xl font-semibold text-[#1F5C42]">Tiered</p>
                <p className="mt-0.5 text-xs text-[#5A655D]">Live case-rate discounts</p>
              </div>
              <div>
                <p className="font-display tabular-nums text-2xl font-semibold text-[#C45A2C]">Verified</p>
                <p className="mt-0.5 text-xs text-[#5A655D]">Delivered-order reviews</p>
              </div>
            </div>
          </div>

          <div className="lg:col-span-6">
            <div className="relative overflow-hidden rounded-3xl border border-[#DDD6C7] bg-[#F2EFE8] p-2 shadow-[0_24px_56px_-22px_rgba(27,36,30,0.22)]">
              <img
                src="/illustrations/hero-harvest.svg"
                alt="Illustration of a wholesale harvest crate with heirloom produce, sourdough, and digital purchase order"
                className="h-auto w-full rounded-2xl"
              />
            </div>
          </div>
        </div>
      </section>

      {/* Category Strip */}
      <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-[0.14em] text-[#C45A2C] uppercase">Shop by pantry aisle</p>
            <h2 className="font-display mt-1 text-2xl font-semibold text-[#1B241E] sm:text-3xl">
              Fresh &amp; dry wholesale categories
            </h2>
          </div>
          <Link to="/marketplace" className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#1F5C42] hover:underline">
            View full catalog <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        <div className="grid grid-cols-2 gap-3.5 sm:grid-cols-4 lg:grid-cols-8">
          {(categories.length > 0
            ? categories
            : [
                { id: 1, slug: 'produce', name: 'Produce', description: '' },
                { id: 2, slug: 'seafood', name: 'Seafood', description: '' },
                { id: 3, slug: 'butcher', name: 'Butcher', description: '' },
                { id: 4, slug: 'dairy', name: 'Dairy', description: '' },
                { id: 5, slug: 'bakery', name: 'Bakery', description: '' },
                { id: 6, slug: 'pantry', name: 'Pantry', description: '' },
                { id: 7, slug: 'supplies', name: 'Supplies', description: '' },
                { id: 8, slug: 'beverage', name: 'Beverage', description: '' },
              ]
          ).map((cat) => (
            <Link
              key={cat.slug}
              to={`/marketplace?category=${encodeURIComponent(cat.slug)}`}
              className="editorial-card editorial-card-hover group flex flex-col items-center p-2.5 text-center"
            >
              <img
                src={getCategoryIllustration(cat.slug || cat.name)}
                alt={cat.name}
                className="aspect-[3/2] w-full rounded-xl object-cover"
              />
              <span className="mt-2.5 text-xs font-semibold text-[#1B241E] group-hover:text-[#1F5C42]">
                {cat.name}
              </span>
              {typeof cat.product_count === 'number' && (
                <span className="tabular-nums text-[10px] text-[#5A655D]">{cat.product_count} SKUs</span>
              )}
            </Link>
          ))}
        </div>
      </section>

      {/* Featured Bulk-Deal Products */}
      <section className="border-y border-[#E4DFD5] bg-[#F4F1EA]">
        <div className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
          <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-xs font-semibold tracking-[0.14em] text-[#C45A2C] uppercase">Seasonal Highlights</p>
              <h2 className="font-display mt-1 text-2xl font-semibold text-[#1B241E] sm:text-3xl">
                Featured bulk-pricing staples
              </h2>
            </div>
            <Link
              to="/marketplace?sort=featured"
              className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#1F5C42] hover:underline"
            >
              Browse all products <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          {loading ? (
            <CardSkeleton count={4} />
          ) : featured.length > 0 ? (
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {featured.map((product) => (
                <ProductCard key={product.id} product={product} />
              ))}
            </div>
          ) : (
            <p className="rounded-2xl border border-[#E4DFD5] bg-white p-8 text-center text-sm text-[#5A655D]">
              Catalog products will appear here once the supplier feed is live.
            </p>
          )}
        </div>
      </section>

      {/* Verified Supplier Spotlight */}
      <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-[0.14em] text-[#C45A2C] uppercase">Direct Purveyors</p>
            <h2 className="font-display mt-1 text-2xl font-semibold text-[#1B241E] sm:text-3xl">
              Verified supplier spotlight
            </h2>
          </div>
          <Link to="/suppliers" className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#1F5C42] hover:underline">
            Meet all suppliers <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
          {suppliers.map((sup) => (
            <Link
              key={sup.id}
              to={`/suppliers/${sup.id}`}
              className="editorial-card editorial-card-hover flex flex-col p-6"
            >
              <div className="flex items-start justify-between gap-2.5">
                <div className="min-w-0 flex-1">
                  <h3 className="font-display line-clamp-2 text-lg leading-snug font-semibold text-[#1B241E]">
                    {sup.verification_status === 'verified' ? (() => {
                      const words = sup.business_name.trim().split(/\s+/);
                      const lastWord = words.pop() ?? '';
                      return (
                        <>
                          {words.length > 0 ? `${words.join(' ')} ` : ''}
                          <span className="whitespace-nowrap">
                            {lastWord}
                            <BadgeCheck
                              className="ml-1 inline h-4 w-4 shrink-0 align-[-2px] text-[#1F5C42]"
                              aria-label="Verified supplier"
                            />
                          </span>
                        </>
                      );
                    })() : sup.business_name}
                  </h3>
                  <p className="mt-0.5 text-xs font-medium text-[#C45A2C]">{sup.specialty}</p>
                </div>
                <span className="shrink-0 whitespace-nowrap rounded-full bg-[#F2EFE8] px-2 py-0.5 text-[10px] font-semibold text-[#5A655D]">
                  {sup.base_lead_days}d lead
                </span>
              </div>
              <p className="mt-3 line-clamp-2 text-sm leading-relaxed text-[#5A655D]">
                {sup.tagline || sup.description}
              </p>
              <div className="mt-auto flex flex-wrap items-center justify-between gap-3 border-t border-[#ECE7DC] pt-4 text-xs text-[#5A655D]">
                <RatingStars rating={sup.avg_rating || 0} count={sup.review_count} />
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5 text-[#1F5C42]" />
                  {sup.city}, {sup.state}
                  {sup.distance_miles !== undefined && sup.distance_miles !== null
                    ? ` · ${formatDistance(sup.distance_miles)}`
                    : ''}
                </span>
              </div>
              <div className="mt-2.5 flex items-center justify-between text-[11px] text-[#5A655D]">
                <span>Min order {formatMoney(sup.min_order_cents, true)}</span>
                <span>
                  {sup.free_delivery_threshold_cents !== null
                    ? `Free delivery ${formatMoney(sup.free_delivery_threshold_cents, true)}+`
                    : `Delivery ${formatMoney(sup.delivery_fee_cents)}`}
                </span>
              </div>
            </Link>
          ))}
        </div>
      </section>

      {/* How It Works */}
      <section className="border-t border-[#E4DFD5] bg-[#FFFFFF]">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <p className="text-xs font-semibold tracking-[0.14em] text-[#C45A2C] uppercase">How PantryBridge works</p>
            <h2 className="font-display mt-2 text-3xl font-semibold text-[#1B241E]">
              Built for busy prep hours, not spreadsheets
            </h2>
          </div>

          <div className="mt-10 grid grid-cols-1 gap-6 md:grid-cols-3">
            {[
              {
                step: '01',
                icon: <Layers className="h-5 w-5 text-[#1F5C42]" />,
                title: 'Build from par lists or catalog',
                body: 'Drop recurring staples in one click with our on-hand delta calculator, or browse live case-rate tiers across local purveyors.',
              },
              {
                step: '02',
                icon: <ClipboardCheck className="h-5 w-5 text-[#C45A2C]" />,
                title: 'One checkout, split per supplier',
                body: 'Each supplier’s minimum order and free-delivery threshold is tracked live. Checkout atomically generates separate purchase orders and invoices.',
              },
              {
                step: '03',
                icon: <Truck className="h-5 w-5 text-[#B8860B]" />,
                title: 'Track, message & settle invoices',
                body: 'Follow every order from confirmation to kitchen pass with threaded supplier chat, verifiable invoices, and one-click reordering.',
              },
            ].map((item) => (
              <div key={item.step} className="rounded-2xl border border-[#E4DFD5] bg-[#FAF8F4] p-6">
                <div className="flex items-center justify-between">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white shadow-xs">
                    {item.icon}
                  </div>
                  <span className="font-display tabular-nums text-2xl font-semibold text-[#D5CEC0]">{item.step}</span>
                </div>
                <h3 className="font-display mt-5 text-lg font-semibold text-[#1B241E]">{item.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-[#5A655D]">{item.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Dual CTAs */}
      <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <div className="flex flex-col justify-between rounded-3xl bg-[#1F5C42] p-8 text-[#FAF8F4] shadow-md">
            <div>
              <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#FAF8F4]/15">
                <ChefHat className="h-5 w-5" />
              </span>
              <h3 className="font-display mt-5 text-2xl font-semibold">For Restaurants &amp; Chefs</h3>
              <p className="mt-2 max-w-md text-sm leading-relaxed text-[#DCE8E0]">
                Standardize par sheets, compare RFQ quotes side-by-side, and keep every supplier PO and invoice in one
                calm ledger.
              </p>
            </div>
            <div className="mt-7">
              <Link
                to="/register?role=restaurant"
                className="inline-flex items-center gap-2 rounded-xl bg-[#FAF8F4] px-5 py-2.5 text-sm font-semibold text-[#1F5C42] transition hover:bg-[#ECE7DC]"
              >
                Join as Restaurant <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>

          <div className="flex flex-col justify-between rounded-3xl border border-[#DFD8CA] bg-[#F2EFE8] p-8 text-[#1B241E]">
            <div>
              <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#C45A2C]/15 text-[#C45A2C]">
                <Store className="h-5 w-5" />
              </span>
              <h3 className="font-display mt-5 text-2xl font-semibold">For Farms &amp; Purveyors</h3>
              <p className="mt-2 max-w-md text-sm leading-relaxed text-[#5A655D]">
                Publish wholesale catalogs with bulk tiers, respond to open RFQs, and manage order fulfillment and
                invoicing without chasing phone voicemails.
              </p>
            </div>
            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Link
                to="/register?role=supplier"
                className="inline-flex items-center gap-2 rounded-xl bg-[#C45A2C] px-5 py-2.5 text-sm font-semibold text-[#FAF8F4] transition hover:bg-[#A64820]"
              >
                Join as Supplier <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 px-3 py-2 text-sm font-medium text-[#1B241E] hover:text-[#1F5C42]"
              >
                <Receipt className="h-4 w-4" /> Try sandbox demo
              </Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
