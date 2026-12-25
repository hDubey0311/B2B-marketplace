import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Search, SlidersHorizontal, X } from 'lucide-react';
import { api, buildQuery, errorMessage } from '../../lib/api';
import type { Category, PaginatedResponse, Product } from '../../types/api';
import { ProductCard } from '../../components/ProductCard';
import { CardSkeleton, EmptyState, ErrorState, PageHeader, Pagination } from '../../components/ui';

const TAG_OPTIONS = ['organic', 'local', 'sustainable', 'artisan', 'seasonal', 'grass-fed', 'gluten-free'];

export function MarketplacePage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [categories, setCategories] = useState<Category[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [filtersOpen, setFiltersOpen] = useState(false);

  const q = searchParams.get('q') || '';
  const category = searchParams.get('category') || '';
  const tag = searchParams.get('tag') || '';
  const sort = searchParams.get('sort') || 'featured';
  const inStock = searchParams.get('in_stock') === 'true';
  const verifiedOnly = searchParams.get('verified_only') === 'true';
  const maxMoq = searchParams.get('max_moq') || '';
  const page = Math.max(1, Number.parseInt(searchParams.get('page') || '1', 10) || 1);

  const [searchInput, setSearchInput] = useState(q);

  useEffect(() => {
    setSearchInput(q);
  }, [q]);

  const updateParam = useCallback(
    (updates: Record<string, string | null>, resetPage = true) => {
      const next = new URLSearchParams(searchParams);
      Object.entries(updates).forEach(([k, v]) => {
        if (!v) next.delete(k);
        else next.set(k, v);
      });
      if (resetPage) next.set('page', '1');
      setSearchParams(next);
    },
    [searchParams, setSearchParams],
  );

  useEffect(() => {
    api
      .get<Category[] | PaginatedResponse<Category>>('/categories')
      .then((res) => setCategories(Array.isArray(res) ? res : res.items ?? []))
      .catch((err) => {
        console.warn('Failed to load categories:', err);
      });
  }, []);

  const loadProducts = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const qs = buildQuery({
        q: q || undefined,
        category: category || undefined,
        tag: tag || undefined,
        sort,
        in_stock: inStock ? 'true' : undefined,
        verified_only: verifiedOnly ? 'true' : undefined,
        max_moq: maxMoq || undefined,
        page,
        page_size: 12,
      });
      const res = await api.get<PaginatedResponse<Product>>(`/products${qs}`);
      setProducts(res.items ?? []);
      setTotal(res.total ?? 0);
      setTotalPages(res.total_pages ?? 1);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [q, category, tag, sort, inStock, verifiedOnly, maxMoq, page]);

  useEffect(() => {
    void loadProducts();
  }, [loadProducts]);

  const hasActiveFilters = Boolean(q || category || tag || inStock || verifiedOnly || maxMoq);
  const advancedFilterCount = [tag, maxMoq, inStock, verifiedOnly].filter(Boolean).length;

  const activeCategoryName = category
    ? categories.find((c) => c.slug === category)?.name || category
    : '';

  const activeFilterChips: Array<{ key: string; label: string; onRemove: () => void }> = [];
  if (q) {
    activeFilterChips.push({
      key: 'q',
      label: `Search: "${q}"`,
      onRemove: () => {
        setSearchInput('');
        updateParam({ q: null });
      },
    });
  }
  if (category) {
    activeFilterChips.push({
      key: 'category',
      label: activeCategoryName,
      onRemove: () => updateParam({ category: null }),
    });
  }
  if (tag) {
    activeFilterChips.push({
      key: 'tag',
      label: tag.charAt(0).toUpperCase() + tag.slice(1),
      onRemove: () => updateParam({ tag: null }),
    });
  }
  if (maxMoq) {
    activeFilterChips.push({
      key: 'max_moq',
      label: `Max MOQ ${maxMoq}`,
      onRemove: () => updateParam({ max_moq: null }),
    });
  }
  if (inStock) {
    activeFilterChips.push({
      key: 'in_stock',
      label: 'In stock',
      onRemove: () => updateParam({ in_stock: null }),
    });
  }
  if (verifiedOnly) {
    activeFilterChips.push({
      key: 'verified_only',
      label: 'Verified only',
      onRemove: () => updateParam({ verified_only: null }),
    });
  }

  const clearAll = () => {
    setSearchInput('');
    setSearchParams(new URLSearchParams());
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <PageHeader
        eyebrow="Wholesale Catalog"
        title="Source directly from independent purveyors"
        description="Filter by pantry aisle, certification tag, MOQ, and stock availability. Bulk tier discounts apply automatically in your cart."
      />

      {/* Search + Sort + Filter Toggle */}
      <div className="editorial-card mb-5 bg-white/95 p-4 backdrop-blur-md lg:sticky lg:top-[4.5rem] lg:z-20 lg:shadow-[0_6px_20px_-14px_rgba(27,36,30,0.16)]">
        <div className="flex flex-col gap-3 md:flex-row md:items-center">
          <form
            className="relative flex-1"
            onSubmit={(e) => {
              e.preventDefault();
              updateParam({ q: searchInput.trim() || null });
            }}
          >
            <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#5A655D]" />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search items or SKUs…"
              aria-label="Search products"
              className={`w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] py-2.5 pl-10 text-sm text-[#1B241E] placeholder-[#7B857D] focus:border-[#1F5C42] focus:bg-white focus:outline-none ${
                searchInput ? 'pr-28' : 'pr-20'
              }`}
            />
            {searchInput && (
              <button
                type="button"
                aria-label="Clear search"
                onClick={() => {
                  setSearchInput('');
                  if (q) updateParam({ q: null });
                }}
                className="absolute top-1/2 right-[4.6rem] -translate-y-1/2 rounded-md p-1 text-[#5A655D] transition hover:bg-[#ECE7DC] hover:text-[#1B241E]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
            <button
              type="submit"
              className="absolute top-1/2 right-1.5 -translate-y-1/2 rounded-lg bg-[#1F5C42] px-3 py-1.5 text-xs font-semibold text-[#FAF8F4] transition hover:bg-[#174732] active:scale-[0.98] motion-reduce:active:scale-100"
            >
              Search
            </button>
          </form>

          <div className="flex items-center gap-2.5">
            <label className="sr-only" htmlFor="marketplace-sort">Sort products</label>
            <select
              id="marketplace-sort"
              value={sort}
              onChange={(e) => updateParam({ sort: e.target.value })}
              className="rounded-xl border border-[#DDD6C7] bg-white px-3 py-2.5 text-sm font-medium text-[#1B241E] focus:border-[#1F5C42] focus:outline-none"
            >
              <option value="featured">Sort: Featured</option>
              <option value="price_asc">Price: Low to High</option>
              <option value="price_desc">Price: High to Low</option>
              <option value="rating">Supplier Rating</option>
              <option value="distance">Closest First</option>
            </select>

            <button
              type="button"
              onClick={() => setFiltersOpen((v) => !v)}
              aria-expanded={filtersOpen}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2.5 text-sm font-medium transition ${
                filtersOpen || hasActiveFilters
                  ? 'border-[#1F5C42] bg-[#E8F1EC] text-[#1F5C42]'
                  : 'border-[#DDD6C7] bg-white text-[#1B241E] hover:bg-[#F2EFE8]'
              }`}
            >
              <SlidersHorizontal className="h-4 w-4" />
              Filters
              {advancedFilterCount > 0 && (
                <span className="tabular-nums inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#1F5C42] px-1 text-[10px] font-bold text-white">
                  {advancedFilterCount}
                </span>
              )}
            </button>
          </div>
        </div>

        {/* Category Chips */}
        <div className="no-scrollbar -mx-1 mt-4 flex flex-nowrap items-center gap-1.5 overflow-x-auto px-1 pb-0.5">
          <button
            type="button"
            onClick={() => updateParam({ category: null })}
            className={`shrink-0 whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-medium transition ${
              !category
                ? 'border-[#1F5C42] bg-[#1F5C42] text-[#FAF8F4]'
                : 'border-[#E4DFD5] bg-[#FAF8F4] text-[#5A655D] hover:border-[#CFC7B8] hover:text-[#1B241E]'
            }`}
          >
            All aisles
          </button>
          {categories.map((cat) => (
            <button
              key={cat.slug}
              type="button"
              onClick={() => updateParam({ category: category === cat.slug ? null : cat.slug })}
              className={`shrink-0 whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                category === cat.slug
                  ? 'border-[#1F5C42] bg-[#1F5C42] text-[#FAF8F4]'
                  : 'border-[#E4DFD5] bg-[#FAF8F4] text-[#5A655D] hover:border-[#CFC7B8] hover:text-[#1B241E]'
              }`}
            >
              {cat.name}
            </button>
          ))}
        </div>

        {/* Expandable Advanced Filters */}
        {filtersOpen && (
          <div className="animate-fade-in mt-4 grid grid-cols-1 gap-4 border-t border-[#ECE7DC] pt-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <p className="mb-2 text-xs font-semibold tracking-[0.06em] text-[#5A655D] uppercase">Tag</p>
              <div className="flex flex-wrap gap-1.5">
                {TAG_OPTIONS.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => updateParam({ tag: tag === t ? null : t })}
                    className={`rounded-full border px-2.5 py-0.5 text-xs capitalize transition ${
                      tag === t
                        ? 'border-[#C45A2C] bg-[#C45A2C] text-white'
                        : 'border-[#E4DFD5] bg-white text-[#5A655D] hover:text-[#1B241E]'
                    }`}
                  >
                    {t}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label htmlFor="max-moq" className="mb-2 block text-xs font-semibold tracking-[0.06em] text-[#5A655D] uppercase">
                Max MOQ
              </label>
              <input
                id="max-moq"
                type="number"
                min={1}
                value={maxMoq}
                onChange={(e) => updateParam({ max_moq: e.target.value || null })}
                placeholder="Any MOQ"
                className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
              />
            </div>

            <div className="flex flex-col justify-center gap-2">
              <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-[#1B241E]">
                <input
                  type="checkbox"
                  checked={inStock}
                  onChange={(e) => updateParam({ in_stock: e.target.checked ? 'true' : null })}
                  className="h-4 w-4 rounded accent-[#1F5C42]"
                />
                In stock only
              </label>
              <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-[#1B241E]">
                <input
                  type="checkbox"
                  checked={verifiedOnly}
                  onChange={(e) => updateParam({ verified_only: e.target.checked ? 'true' : null })}
                  className="h-4 w-4 rounded accent-[#1F5C42]"
                />
                Verified suppliers only
              </label>
            </div>

            <div className="flex items-end justify-end">
              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={clearAll}
                  className="inline-flex items-center gap-1 rounded-xl px-3 py-2 text-xs font-semibold text-[#C45A2C] hover:bg-[#F9EDE6]"
                >
                  <X className="h-3.5 w-3.5" /> Reset all filters
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Results Meta */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 text-xs text-[#5A655D]">
        <div className="flex flex-wrap items-center gap-2">
          <p className="tabular-nums">
            {loading ? 'Loading catalog…' : `Showing ${products.length} of ${total} wholesale products`}
          </p>
          {activeFilterChips.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              {activeFilterChips.map((chip) => (
                <span
                  key={chip.key}
                  className="inline-flex items-center gap-1 rounded-full border border-[#D8D1C2] bg-white px-2.5 py-0.5 text-[11px] font-medium text-[#1B241E]"
                >
                  {chip.label}
                  <button
                    type="button"
                    onClick={chip.onRemove}
                    aria-label={`Remove ${chip.label} filter`}
                    className="rounded-full p-0.5 text-[#5A655D] transition hover:bg-[#F2EFE8] hover:text-[#C45A2C]"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>
        {hasActiveFilters && (
          <button type="button" onClick={clearAll} className="font-semibold text-[#C45A2C] hover:underline">
            Clear filters
          </button>
        )}
      </div>

      {loading ? (
        <CardSkeleton count={8} />
      ) : error ? (
        <ErrorState message={error} onRetry={loadProducts} />
      ) : products.length === 0 ? (
        <EmptyState
          title="No matching wholesale items"
          description="Try broadening your search term, removing a tag filter, or resetting MOQ limits."
          action={
            <button
              type="button"
              onClick={clearAll}
              className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
            >
              Reset filters
            </button>
          }
        />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {products.map((product) => (
              <ProductCard key={product.id} product={product} />
            ))}
          </div>
          <Pagination
            page={page}
            totalPages={totalPages}
            total={total}
            onPageChange={(nextPage) => updateParam({ page: String(nextPage) }, false)}
          />
        </>
      )}
    </div>
  );
}
