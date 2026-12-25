import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ListChecks, Plus, ShoppingCart, Trash2 } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { PaginatedResponse, ParFrequency, ParList, Product } from '../../types/api';
import { formatMoney } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, TableSkeleton } from '../../components/ui';
import { Modal } from '../../components/Modal';
import { useCart } from '../../context/CartContext';
import { useToast } from '../../context/ToastContext';

interface DraftParItem {
  product_id: number;
  par_qty: number;
  on_hand_qty: number;
  notes: string;
}

const FREQ_OPTIONS: Array<{ value: ParFrequency; label: string }> = [
  { value: 'daily', label: 'Daily' },
  { value: 'twice_weekly', label: 'Twice Weekly' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'biweekly', label: 'Biweekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'custom', label: 'Custom' },
];

export function ParListsPage() {
  const { refreshCart } = useCart();
  const toast = useToast();
  const navigate = useNavigate();

  const [lists, setLists] = useState<ParList[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Local on-hand overrides keyed by `${listId}-${productId}`
  const [onHandEdits, setOnHandEdits] = useState<Record<string, number>>({});
  const [busyId, setBusyId] = useState<number | null>(null);

  // Create / Edit Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<ParList | null>(null);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [frequency, setFrequency] = useState<ParFrequency>('weekly');
  const [draftItems, setDraftItems] = useState<DraftParItem[]>([]);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [plRes, prodRes] = await Promise.all([
        api.get<ParList[] | PaginatedResponse<ParList>>('/par-lists'),
        api.get<PaginatedResponse<Product>>('/products?page_size=100'),
      ]);
      const rawLists = Array.isArray(plRes) ? plRes : plRes.items ?? [];
      setLists(rawLists);
      setProducts(prodRes.items ?? []);
      const nextEdits: Record<string, number> = {};
      rawLists.forEach((l) => {
        (l.items ?? []).forEach((it) => {
          nextEdits[`${l.id}-${it.product_id}`] = it.on_hand_qty ?? 0;
        });
      });
      setOnHandEdits(nextEdits);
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
    setDescription('');
    setFrequency('weekly');
    setDraftItems(products[0] ? [{ product_id: products[0].id, par_qty: 5, on_hand_qty: 0, notes: '' }] : []);
    setModalOpen(true);
  };

  const openEdit = (list: ParList) => {
    setEditing(list);
    setName(list.name);
    setDescription(list.description || '');
    setFrequency(list.frequency || 'weekly');
    setDraftItems(
      (list.items ?? []).map((it) => ({
        product_id: it.product_id,
        par_qty: it.par_qty,
        on_hand_qty: onHandEdits[`${list.id}-${it.product_id}`] ?? it.on_hand_qty ?? 0,
        notes: it.notes || '',
      })),
    );
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!draftItems.length) {
      toast.error('Add at least one product to the par list');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        name: name.trim(),
        description: description.trim(),
        frequency,
        items: draftItems.map((it) => ({
          product_id: Number(it.product_id),
          par_qty: Math.max(1, Number(it.par_qty) || 1),
          on_hand_qty: Math.max(0, Number(it.on_hand_qty) || 0),
          notes: it.notes.trim(),
        })),
      };
      if (editing) {
        await api.patch(`/par-lists/${editing.id}`, payload);
        toast.success('Par list updated');
      } else {
        await api.post('/par-lists', payload);
        toast.success('Par list created');
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      toast.error('Could not save par list', errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (list: ParList) => {
    try {
      await api.delete(`/par-lists/${list.id}`);
      toast.info('Par list deleted', list.name);
      await load();
    } catch (err) {
      toast.error('Could not delete', errorMessage(err));
    }
  };

  const handleLoadToCart = async (list: ParList) => {
    setBusyId(list.id);
    try {
      const on_hand_overrides: Record<string, number> = {};
      (list.items ?? []).forEach((it) => {
        on_hand_overrides[String(it.product_id)] = onHandEdits[`${list.id}-${it.product_id}`] ?? it.on_hand_qty ?? 0;
      });
      await api.post(`/par-lists/${list.id}/load-to-cart`, { on_hand_overrides });
      await refreshCart();
      toast.success('Loaded into cart', `Calculated deltas from "${list.name}".`);
      navigate('/cart');
    } catch (err) {
      toast.error('Could not load to cart', errorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Recurring Prep"
        title="Par Lists & Delta Calculator"
        description="Set standard par levels for your kitchen line. Enter current on-hand counts to auto-calculate exact restock quantities and load them into your cart in one click."
        actions={
          <button
            type="button"
            onClick={openCreate}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#1F5C42] px-4 py-2.5 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
          >
            <Plus className="h-4 w-4" /> New Par List
          </button>
        }
      />

      {loading ? (
        <TableSkeleton rows={5} cols={4} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : lists.length === 0 ? (
        <EmptyState
          icon={<ListChecks className="h-6 w-6" />}
          title="No par lists yet"
          description="Save your weekly produce, dairy, or bar prep sheets for lightning-fast restocking."
          action={
            <button type="button" onClick={openCreate} className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4]">
              Create Par List
            </button>
          }
        />
      ) : (
        <div className="space-y-6">
          {lists.map((list) => {
            const listItems = list.items ?? [];
            const totalOrderUnits = listItems.reduce((sum, it) => {
              const onHand = onHandEdits[`${list.id}-${it.product_id}`] ?? it.on_hand_qty ?? 0;
              return sum + Math.max(0, it.par_qty - onHand);
            }, 0);

            return (
              <section key={list.id} className="editorial-card overflow-hidden">
                <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#E4DFD5] bg-[#FAF8F4] p-5">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="font-display text-xl font-semibold text-[#1B241E]">{list.name}</h2>
                      <span className="rounded-full bg-[#E8F1EC] px-2.5 py-0.5 text-[11px] font-medium capitalize text-[#1F5C42]">
                        {list.frequency.replace('_', ' ')}
                      </span>
                    </div>
                    {list.description && <p className="mt-1 text-xs text-[#5A655D]">{list.description}</p>}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openEdit(list)}
                      className="rounded-xl border border-[#CFC7B8] bg-white px-3 py-1.5 text-xs font-medium text-[#1B241E] hover:border-[#1F5C42]"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDelete(list)}
                      aria-label={`Delete ${list.name}`}
                      className="rounded-xl border border-[#E6C0BA] bg-white p-1.5 text-[#8F2D22] hover:bg-[#FDF6F5]"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      disabled={busyId === list.id || totalOrderUnits === 0}
                      onClick={() => void handleLoadToCart(list)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#1F5C42] px-4 py-2 text-xs font-semibold text-[#FAF8F4] hover:bg-[#174732] disabled:opacity-45"
                    >
                      <ShoppingCart className="h-3.5 w-3.5" />
                      Load {totalOrderUnits} units to Cart
                    </button>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full min-w-[600px] text-left text-sm">
                    <thead className="border-b border-[#ECE7DC] text-xs font-semibold text-[#5A655D]">
                      <tr>
                        <th className="px-5 py-2.5">Product</th>
                        <th className="px-4 py-2.5">Supplier</th>
                        <th className="px-4 py-2.5 text-right">Par Qty</th>
                        <th className="px-4 py-2.5 text-right">On Hand</th>
                        <th className="px-5 py-2.5 text-right">Order Delta</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#ECE7DC]">
                      {listItems.map((it) => {
                        const key = `${list.id}-${it.product_id}`;
                        const onHand = onHandEdits[key] ?? it.on_hand_qty ?? 0;
                        const delta = Math.max(0, it.par_qty - onHand);
                        return (
                          <tr key={key}>
                            <td className="px-5 py-3">
                              <p className="font-medium text-[#1B241E]">{it.product_name || `Product #${it.product_id}`}</p>
                              <p className="tabular-nums text-xs text-[#5A655D]">
                                {it.base_price_cents ? formatMoney(it.base_price_cents) : ''} / {it.unit || 'unit'}
                              </p>
                            </td>
                            <td className="px-4 py-3 text-xs text-[#5A655D]">{it.supplier_name || '—'}</td>
                            <td className="tabular-nums px-4 py-3 text-right font-semibold">{it.par_qty}</td>
                            <td className="px-4 py-3 text-right">
                              <input
                                type="number"
                                min={0}
                                aria-label={`On hand quantity for ${it.product_name || it.product_id}`}
                                value={onHand}
                                onChange={(e) =>
                                  setOnHandEdits((prev) => ({
                                    ...prev,
                                    [key]: Math.max(0, Number.parseInt(e.target.value, 10) || 0),
                                  }))
                                }
                                className="tabular-nums w-20 rounded-lg border border-[#DDD6C7] bg-[#FAF8F4] px-2.5 py-1 text-right text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
                              />
                            </td>
                            <td className="tabular-nums px-5 py-3 text-right">
                              <span
                                className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                                  delta > 0 ? 'bg-[#E3F1E8] text-[#174732]' : 'bg-[#F2EFE8] text-[#869087]'
                                }`}
                              >
                                {delta > 0 ? `+${delta} ${it.unit || ''}` : 'Stocked'}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </section>
            );
          })}
        </div>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? 'Edit Par List' : 'Create Par List'}
        size="lg"
      >
        <form onSubmit={handleSave} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="par-name" className="mb-1 block text-xs font-semibold text-[#1B241E]">List Name *</label>
              <input
                id="par-name"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Garde Manger Monday Prep"
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="par-freq" className="mb-1 block text-xs font-semibold text-[#1B241E]">Frequency</label>
              <select
                id="par-freq"
                value={frequency}
                onChange={(e) => setFrequency(e.target.value as ParFrequency)}
                className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3 py-2 text-sm"
              >
                {FREQ_OPTIONS.map((f) => (
                  <option key={f.value} value={f.value}>{f.label}</option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label htmlFor="par-desc" className="mb-1 block text-xs font-semibold text-[#1B241E]">Notes</label>
            <input
              id="par-desc"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional station notes"
              className="w-full rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm"
            />
          </div>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <p className="text-xs font-semibold uppercase tracking-[0.06em] text-[#1B241E]">Template Items</p>
              <button
                type="button"
                onClick={() => {
                  if (!products[0]) return;
                  setDraftItems((prev) => [...prev, { product_id: products[0].id, par_qty: 5, on_hand_qty: 0, notes: '' }]);
                }}
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#1F5C42]"
              >
                <Plus className="h-3.5 w-3.5" /> Add product
              </button>
            </div>
            <div className="space-y-2">
              {draftItems.map((it, idx) => (
                <div key={idx} className="grid grid-cols-12 items-center gap-2 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] p-2.5">
                  <select
                    value={it.product_id}
                    onChange={(e) =>
                      setDraftItems((prev) =>
                        prev.map((x, i) => (i === idx ? { ...x, product_id: Number(e.target.value) } : x)),
                      )
                    }
                    className="col-span-12 rounded-lg border border-[#DDD6C7] bg-white px-2.5 py-1.5 text-xs sm:col-span-7"
                  >
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} — {p.supplier_name || ''} ({formatMoney(p.base_price_cents)}/{p.unit})
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    min={1}
                    value={it.par_qty}
                    onChange={(e) =>
                      setDraftItems((prev) =>
                        prev.map((x, i) => (i === idx ? { ...x, par_qty: Number(e.target.value) || 1 } : x)),
                      )
                    }
                    placeholder="Par"
                    className="tabular-nums col-span-5 rounded-lg border border-[#DDD6C7] bg-white px-2 py-1.5 text-xs sm:col-span-2"
                  />
                  <input
                    type="number"
                    min={0}
                    value={it.on_hand_qty}
                    onChange={(e) =>
                      setDraftItems((prev) =>
                        prev.map((x, i) => (i === idx ? { ...x, on_hand_qty: Number(e.target.value) || 0 } : x)),
                      )
                    }
                    placeholder="Hand"
                    className="tabular-nums col-span-5 rounded-lg border border-[#DDD6C7] bg-white px-2 py-1.5 text-xs sm:col-span-2"
                  />
                  <button
                    type="button"
                    onClick={() => setDraftItems((prev) => prev.filter((_, i) => i !== idx))}
                    aria-label="Remove item"
                    className="col-span-2 flex justify-center text-[#8F2D22] sm:col-span-1"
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
              {saving ? 'Saving…' : editing ? 'Save Changes' : 'Create Par List'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
