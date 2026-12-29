import { useEffect, useState } from 'react';
import { Award, MapPin, ShieldCheck, ShoppingCart, Truck, X } from 'lucide-react';
import { api } from '../api';
import { formatInr, type Lang } from '../i18n';
import type { CatalogItem, Offer } from '../types';

export function ProductCompareModal({
  item,
  lang,
  onAddToCart,
  onClose,
}: {
  item: CatalogItem;
  lang: Lang;
  onAddToCart: (offerId: number, qty: number, mode: 'delivery' | 'pickup') => Promise<void>;
  onClose: () => void;
}) {
  const [offers, setOffers] = useState<Offer[]>([item.buy_box_offer]);
  const [loading, setLoading] = useState(item.listing_type === 'master');
  const [modeMap, setModeMap] = useState<Record<number, 'delivery' | 'pickup'>>({});
  const [qtyMap, setQtyMap] = useState<Record<number, number>>({});

  useEffect(() => {
    if (!item.master_product_id) return;
    setLoading(true);
    api<{ all_offers: Offer[] }>(`/catalog/master/${item.master_product_id}`)
      .then((res) => setOffers(res.all_offers))
      .catch(() => setOffers([item.buy_box_offer]))
      .finally(() => setLoading(false));
  }, [item]);

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, marginBottom: 14 }}>
          <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
            <div style={{ width: 64, height: 64, borderRadius: 14, background: 'var(--brand-soft)', display: 'grid', placeItems: 'center', fontSize: 32 }}>
              {item.emoji}
            </div>
            <div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 4 }}>
                <span className="badge badge-neutral">HSN {item.hsn_code}</span>
                <span className="badge badge-soft">GST {item.gst_rate_bps / 100}%</span>
                <span className="badge badge-neutral">{item.pack_size}</span>
                {item.is_perishable && <span className="badge badge-accent">Chilled / Perishable</span>}
              </div>
              <h2 style={{ margin: 0, fontSize: 19 }}>{lang === 'hi' ? item.title_hi : item.title_en}</h2>
              <div style={{ fontSize: 12.5, color: 'var(--muted)' }}>
                {item.brand} · {item.listing_type === 'master' ? 'Master Catalog SKU (Compare competing sellers)' : 'Independent Local Listing'}
              </div>
            </div>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={onClose}><X size={18} /></button>
        </div>

        <h3 style={{ fontSize: 13.5, textTransform: 'uppercase', letterSpacing: '0.04em', color: 'var(--muted)', marginBottom: 10 }}>
          {loading ? 'Loading competing sellers…' : `${offers.length} Seller Offer${offers.length === 1 ? '' : 's'} (Buy Box Ranked)`}
        </h3>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {offers.map((o, idx) => {
            const mode = modeMap[o.id] || 'delivery';
            const qty = qtyMap[o.id] ?? o.moq;
            return (
              <div
                key={o.id}
                className="card"
                style={{
                  borderColor: idx === 0 ? 'var(--brand)' : 'var(--line)',
                  background: idx === 0 ? '#fafdfb' : '#fff',
                  padding: 14,
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', marginBottom: 4 }}>
                      {idx === 0 && <span className="badge badge-brand"><Award size={11} /> Buy Box Winner</span>}
                      {o.is_first_party ? (
                        <span className="badge badge-accent">1P Assured · Central Warehouse</span>
                      ) : (
                        <span className="badge badge-soft"><ShieldCheck size={11} /> Verified 3P</span>
                      )}
                      <span style={{ fontWeight: 700, fontSize: 14 }}>{o.supplier_name}</span>
                    </div>
                    <div style={{ fontSize: 12.5, color: 'var(--muted)' }}>
                      {o.supplier_city} · ★ {o.avg_rating.toFixed(1)} ({o.review_count}) · MOQ {o.moq} · {o.stock_qty} in stock · Ready in {o.lead_hours}h
                    </div>
                    {o.price_tiers?.length > 0 && (
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 6 }}>
                        {o.price_tiers.map(([minQ, p], i) => (
                          <span key={i} className="badge badge-neutral">
                            {minQ}+ units: {formatInr(p)}
                          </span>
                        ))}
                      </div>
                    )}
                    <div style={{ fontSize: 11.5, color: 'var(--muted)', marginTop: 6, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                      {Boolean(o.delivery_available) && <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}><Truck size={12} /> Delivery to dock</span>}
                      {Boolean(o.pickup_available) && <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}><MapPin size={12} /> Self-pickup ({o.pickup_hours || '6 AM–8 PM'})</span>}
                    </div>
                  </div>

                  <div style={{ textAlign: 'right', minWidth: 210 }}>
                    <div>
                      <span className="price-lg">{formatInr(o.price_paise)}</span>
                      {o.mrp_paise && o.mrp_paise > o.price_paise && <span className="price-mrp">{formatInr(o.mrp_paise)}</span>}
                    </div>
                    <div style={{ display: 'flex', gap: 6, marginTop: 8, justifyContent: 'flex-end' }}>
                      <button
                        className={`chip ${mode === 'delivery' ? 'active' : ''}`}
                        style={{ padding: '4px 10px', fontSize: 11.5 }}
                        onClick={() => setModeMap((m) => ({ ...m, [o.id]: 'delivery' }))}
                      >
                        Delivery
                      </button>
                      {Boolean(o.pickup_available) && (
                        <button
                          className={`chip ${mode === 'pickup' ? 'active' : ''}`}
                          style={{ padding: '4px 10px', fontSize: 11.5 }}
                          onClick={() => setModeMap((m) => ({ ...m, [o.id]: 'pickup' }))}
                        >
                          Pickup
                        </button>
                      )}
                    </div>
                    <div style={{ display: 'flex', gap: 6, marginTop: 8, justifyContent: 'flex-end', alignItems: 'center' }}>
                      <input
                        type="number"
                        min={o.moq}
                        value={qty}
                        onChange={(e) => setQtyMap((q) => ({ ...q, [o.id]: Math.max(o.moq, Number(e.target.value) || o.moq) }))}
                        style={{ width: 62, padding: '6px 8px', borderRadius: 8, border: '1px solid var(--line-strong)', textAlign: 'center', fontSize: 13 }}
                      />
                      <button
                        className="btn btn-primary btn-sm"
                        onClick={async () => {
                          await onAddToCart(o.id, qty, mode);
                          onClose();
                        }}
                      >
                        <ShoppingCart size={13} /> Add
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
