import { useCallback, useEffect, useState } from 'react';
import { Edit3, Package, Plus, Search, Trash2 } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { Category, PaginatedResponse, Product } from '../../types/api';
import { centsToDollarsInput, dollarsInputToCents, formatMoney } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, TableSkeleton } from '../../components/ui';
import { Modal } from '../../components/Modal';
import { useToast } from '../../context/ToastContext';

interface TierDraft {
  min_qty: string;
  price_dollars: string;
}

export function SupplierCatalogPage() {
  const toast = useToast();
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Product | null>(null);
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Product | null>(null);

  // Form fields
  const [name, setName] = useState('');
  const [sku, setSku] = useState('');
  const [categoryId, setCategoryId] = useState<number>(1);
  const [unit, setUnit] = useState('case');
  const [packSize, setPackSize] = useState('');
  const [description, setDescription] = useState('');
  const [basePrice, setBasePrice] = useState('');
  const [taxRatePct, setTaxRatePct] = useState('8.25');
  const [moq, setMoq] = useState('1');
  const [stockQty, setStockQty] = useState('50');
  const [leadDays, setLeadDays] = useState('1');
  const [originRegion, setOriginRegion] = useState('');
  const [tags, setTags] = useState('');
  const [isOrganic, setIsOrganic] = useState(false);
  const [isLocal, setIsLocal] = useState(true);
  const [isActive, setIsActive] = useState(true);
  const [tiers, setTiers] = useState<TierDraft[]>([]);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [pRes, cRes] = await Promise.all([
        api.get<PaginatedResponse<Product> | Product[]>('/suppliers/me/products'),
        api.get<Category[] | PaginatedResponse<Category>>('/categories'),
      ]);
      setProducts(Array.isArray(pRes) ? pRes : pRes.items ?? []);
      const cats = Array.isArray(cRes) ? cRes : cRes.items ?? [];
      setCategories(cats);
      if (cats[0]) setCategoryId((prev) => prev || cats[0].id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const openCreate = () => {
    setEditing(null);
    setName('');
    setSku('');
    setCategoryId(categories[0]?.id ?? 1);
    setUnit('case');
    setPackSize('');
    setDescription('');
    setBasePrice('48.00');
    setTaxRatePct('0');
    setMoq('1');
    setStockQty('40');
    setLeadDays('1');
    setOriginRegion('California');
    setTags('local, seasonal');
    setIsOrganic(false);
    setIsLocal(true);
    setIsActive(true);
    setTiers([{ min_qty: '5', price_dollars: '44.00' }]);
    setModalOpen(true);
  };

  const openEdit = (p: Product) => {
    setEditing(p);
    setName(p.name);
    setSku(p.sku);
    setCategoryId(p.category_id);
    setUnit(p.unit);
    setPackSize(p.pack_size || '');
    setDescription(p.description || '');
    setBasePrice(centsToDollarsInput(p.base_price_cents));
    setTaxRatePct(String((p.tax_rate_bps ?? 0) / 100));
    setMoq(String(p.moq));
    setStockQty(String(p.stock_qty));
    setLeadDays(String(p.lead_time_days));
    setOriginRegion(p.origin_region || '');
    setTags(Array.isArray(p.tags) ? p.tags.join(', ') : p.tags || '');
    setIsOrganic(Boolean(p.is_organic));
    setIsLocal(Boolean(p.is_local));
    setIsActive(Boolean(p.is_active));
    setTiers(
      (p.price_tiers ?? []).map((t) => ({
        min_qty: String(t.min_qty),
        price_dollars: centsToDollarsInput(t.unit_price_cents),
      })),
    );
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const baseCents = dollarsInputToCents(basePrice);
    if (baseCents <= 0) {
      toast.error('Enter a valid base price');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        name: name.trim(),
        sku: sku.trim().toUpperCase(),
        category_id: Number(categoryId),
        unit: unit.trim(),
        pack_size: packSize.trim(),
        description: description.trim(),
        base_price_cents: baseCents,
        tax_rate_bps: Math.round((Number.parseFloat(taxRatePct) || 0) * 100),
        moq: Math.max(1, Number.parseInt(moq, 10) || 1),
        stock_qty: Math.max(0, Number.parseInt(stockQty, 10) || 0),
        lead_time_days: Math.max(0, Number.parseInt(leadDays, 10) || 1),
        origin_region: originRegion.trim(),
        tags: tags
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
        is_organic: isOrganic,
        is_local: isLocal,
        is_active: isActive,
        price_tiers: tiers
          .map((t) => ({
            min_qty: Number.parseInt(t.min_qty, 10) || 0,
            unit_price_cents: dollarsInputToCents(t.price_dollars),
          }))
          .filter((t) => t.min_qty >= 2 && t.unit_price_cents > 0),
      };
      if (editing) {
        await api.patch(`/suppliers/me/products/${editing.id}`, payload);
        toast.success('Product updated', payload.name);
      } else {
        await api.post('/suppliers/me/products', payload);
        toast.success('Product published', payload.name);
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      toast.error('Could not save product', errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const toggleActive = async (p: Product) => {
    try {
      await api.patch(`/suppliers/me/products/${p.id}`, { is_active: !p.is_active });
      toast.info(p.is_active ? 'Listing paused' : 'Listing activated', p.name);
      await load();
    } catch (err) {
      toast.error('Could not update status', errorMessage(err));
    }
  };

  const adjustStock = async (p: Product, delta: number) => {
    const nextQty = Math.max(0, p.stock_qty + delta);
    try {
      await api.patch(`/suppliers/me/products/${p.id}`, { stock_qty: nextQty });
      await load();
    } catch (err) {
      toast.error('Stock update failed', errorMessage(err));
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.delete(`/suppliers/me/products/${deleteTarget.id}`);
      toast.info('Product removed', deleteTarget.name);
      setDeleteTarget(null);
      await load();
    } catch (err) {
      toast.error('Delete failed', errorMessage(err));
    }
  };

  const filtered = products.filter((p) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q);
  });

  return (
    <div>
      <PageHeader
        eyebrow="Supplier Catalog"
        title="Products & Bulk Pricing Tiers"
        description="Manage wholesale SKUs, inventory counts, active visibility, and volume discount breaks."
        actions={
          <button
            type="button"
            onClick={openCreate}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#1F5C42] px-4 py-2.5 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
          >
            <Plus className="h-4 w-4" /> New Product
          </button>
        }
      />

      <div className="editorial-card mb-5 p-3.5">
        <div className="relative max-w-md">
          <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#5A655D]" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by product name or SKU…"
            className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] py-2 pr-4 pl-10 text-sm"
          />
        </div>
      </div>

      {loading ? (
        <TableSkeleton rows={6} cols={6} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<Package className="h-6 w-6" />}
          title="No products in catalog"
          description="Publish your first wholesale item with bulk volume pricing."
          action={
            <button type="button" onClick={openCreate} className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4]">
              Add product
            </button>
          }
        />
      ) : (
        <div className="editorial-card overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="border-b border-[#E4DFD5] bg-[#FAF8F4] text-xs font-semibold text-[#5A655D] uppercase">
              <tr>
                <th className="px-4 py-3">Product</th>
                <th className="px-4 py-3">Base Price</th>
                <th className="px-4 py-3">Tiers</th>
                <th className="px-4 py-3">Stock</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ECE7DC]">
              {filtered.map((p) => (
                <tr key={p.id} className="hover:bg-[#FAF8F4]">
                  <td className="px-4 py-3.5">
                    <p className="font-semibold text-[#1B241E]">{p.name}</p>
                    <p className="tabular-nums text-xs text-[#5A655D]">
                      {p.sku} · {p.category_name || 'Catalog'} · MOQ {p.moq}
                    </p>
                  </td>
                  <td className="tabular-nums px-4 py-3.5 font-medium">
                    {formatMoney(p.base_price_cents)}/{p.unit}
                  </td>
                  <td className="tabular-nums px-4 py-3.5 text-xs text-[#5A655D]">
                    {p.price_tiers?.length ? `${p.price_tiers.length} tier(s)` : 'Base only'}
                  </td>
                  <td className="px-4 py-3.5">
                    <div className="inline-flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => void adjustStock(p, -5)}
                        className="rounded border border-[#DDD6C7] px-1.5 py-0.5 text-xs hover:bg-[#ECE7DC]"
                        title="Subtract 5"
                      >
                        −5
                      </button>
                      <span className="tabular-nums min-w-[42px] text-center text-xs font-semibold">
                        {p.stock_qty}
                      </span>
                      <button
                        type="button"
                        onClick={() => void adjustStock(p, 10)}
                        className="rounded border border-[#DDD6C7] px-1.5 py-0.5 text-xs hover:bg-[#ECE7DC]"
                        title="Add 10"
                      >
                        +10
                      </button>
                    </div>
                  </td>
                  <td className="px-4 py-3.5">
                    <button
                      type="button"
                      onClick={() => void toggleActive(p)}
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold transition ${
                        p.is_active
                          ? 'bg-[#E3F1E8] text-[#174732] hover:bg-[#D0E6D8]'
                          : 'bg-[#F2EFE8] text-[#5A655D] hover:bg-[#E4DFD5]'
                      }`}
                    >
                      {p.is_active ? 'Active' : 'Paused'}
                    </button>
                  </td>
                  <td className="px-4 py-3.5 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => openEdit(p)}
                        aria-label={`Edit ${p.name}`}
                        className="rounded-lg border border-[#E4DFD5] bg-white p-1.5 text-[#1B241E] hover:border-[#1F5C42]"
                      >
                        <Edit3 className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(p)}
                        aria-label={`Delete ${p.name}`}
                        className="rounded-lg border border-[#E6C0BA] bg-white p-1.5 text-[#8F2D22] hover:bg-[#FDF6F5]"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Create / Edit Modal */}
      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? 'Edit Product' : 'New Wholesale Product'} size="xl">
        <form onSubmit={handleSave} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold">Product Name *</label>
              <input required value={name} onChange={(e) => setName(e.target.value)} className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">SKU *</label>
              <input required value={sku} onChange={(e) => setSku(e.target.value)} placeholder="SVO-TOM-20" className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm uppercase" />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-semibold">Category</label>
              <select value={categoryId} onChange={(e) => setCategoryId(Number(e.target.value))} className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm">
                {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Unit *</label>
              <input required value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="case" className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Base Price ($) *</label>
              <input required type="number" step="0.01" min="0.01" value={basePrice} onChange={(e) => setBasePrice(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Tax Rate (%)</label>
              <input type="number" step="0.01" min="0" max="30" value={taxRatePct} onChange={(e) => setTaxRatePct(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-semibold">MOQ *</label>
              <input required type="number" min="1" value={moq} onChange={(e) => setMoq(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Stock Qty *</label>
              <input required type="number" min="0" value={stockQty} onChange={(e) => setStockQty(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Lead Days</label>
              <input type="number" min="0" max="30" value={leadDays} onChange={(e) => setLeadDays(e.target.value)} className="tabular-nums w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Pack Size</label>
              <input value={packSize} onChange={(e) => setPackSize(e.target.value)} placeholder="10 lb flat" className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold">Origin Region</label>
              <input value={originRegion} onChange={(e) => setOriginRegion(e.target.value)} className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Tags (comma separated)</label>
              <input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="organic, local, heirloom" className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold">Description</label>
            <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm" />
          </div>

          <div className="flex flex-wrap gap-5 text-sm">
            <label className="inline-flex cursor-pointer items-center gap-2">
              <input type="checkbox" checked={isOrganic} onChange={(e) => setIsOrganic(e.target.checked)} className="h-4 w-4 accent-[#1F5C42]" /> Organic
            </label>
            <label className="inline-flex cursor-pointer items-center gap-2">
              <input type="checkbox" checked={isLocal} onChange={(e) => setIsLocal(e.target.checked)} className="h-4 w-4 accent-[#1F5C42]" /> Local
            </label>
            <label className="inline-flex cursor-pointer items-center gap-2">
              <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} className="h-4 w-4 accent-[#1F5C42]" /> Active in marketplace
            </label>
          </div>

          {/* Dynamic Price Tier Editor */}
          <div className="rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] p-4">
            <div className="mb-2.5 flex items-center justify-between">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.06em] text-[#1B241E]">Bulk Price Tiers</p>
                <p className="text-[11px] text-[#5A655D]">Reward larger orders with automatic unit discounts (min qty ≥ 2).</p>
              </div>
              <button
                type="button"
                onClick={() => setTiers((prev) => [...prev, { min_qty: '10', price_dollars: '' }])}
                className="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1.5 text-xs font-semibold text-[#1F5C42] border border-[#DDD6C7]"
              >
                <Plus className="h-3.5 w-3.5" /> Add Tier
              </button>
            </div>
            <div className="space-y-2">
              {tiers.length === 0 && <p className="text-xs text-[#869087]">No bulk tiers configured.</p>}
              {tiers.map((t, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <span className="text-xs text-[#5A655D]">Min qty</span>
                  <input
                    type="number"
                    min="2"
                    value={t.min_qty}
                    onChange={(e) => setTiers((prev) => prev.map((x, i) => (i === idx ? { ...x, min_qty: e.target.value } : x)))}
                    className="tabular-nums w-24 rounded-lg border border-[#DDD6C7] bg-white px-2.5 py-1.5 text-xs"
                  />
                  <span className="text-xs text-[#5A655D]">→ Unit price ($)</span>
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    value={t.price_dollars}
                    onChange={(e) => setTiers((prev) => prev.map((x, i) => (i === idx ? { ...x, price_dollars: e.target.value } : x)))}
                    className="tabular-nums w-28 rounded-lg border border-[#DDD6C7] bg-white px-2.5 py-1.5 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => setTiers((prev) => prev.filter((_, i) => i !== idx))}
                    aria-label="Remove tier"
                    className="ml-auto p-1 text-[#8F2D22] hover:bg-[#FDF6F5] rounded"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm">
              Cancel
            </button>
            <button type="submit" disabled={saving} className="rounded-xl bg-[#1F5C42] px-5 py-2 text-sm font-semibold text-[#FAF8F4] disabled:opacity-50">
              {saving ? 'Saving…' : editing ? 'Save Changes' : 'Publish Product'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Delete Confirm */}
      <Modal open={Boolean(deleteTarget)} onClose={() => setDeleteTarget(null)} title="Remove Product" size="sm">
        <p className="text-sm text-[#5A655D]">
          Remove <strong className="text-[#1B241E]">{deleteTarget?.name}</strong> from your active wholesale catalog?
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" onClick={() => setDeleteTarget(null)} className="rounded-xl border border-[#E4DFD5] px-4 py-2 text-sm">
            Cancel
          </button>
          <button type="button" onClick={() => void confirmDelete()} className="rounded-xl bg-[#B33A2B] px-4 py-2 text-sm font-semibold text-white">
            Delete
          </button>
        </div>
      </Modal>
    </div>
  );
}
