import { useEffect, useState } from 'react';
import {
  CheckCircle2,
  CreditCard,
  ExternalLink,
  FileText,
  MapPin,
  Navigation,
  Plus,
  RefreshCw,
  ShoppingBag,
  Trash2,
  Truck,
  Wallet,
} from 'lucide-react';
import { api } from '../api';
import { formatInr, type Lang, STRINGS } from '../i18n';
import type { BuyerOrg, NavigationInfo, OrderRecord } from '../types';

export function CartView({
  cart,
  lang,
  onReload,
  onToast,
  onOrdersRedirect,
}: {
  cart: any;
  lang: Lang;
  onReload: (coupon?: string) => Promise<void>;
  onToast: (msg: string) => void;
  onOrdersRedirect: () => void;
}) {
  const t = STRINGS[lang];
  const [coupon, setCoupon] = useState('');
  const [payMethod, setPayMethod] = useState<'upi' | 'card' | 'netbanking' | 'wallet' | 'credit' | 'cod' | 'cheque' | 'milestone'>('upi');
  const [chequeRef, setChequeRef] = useState('');
  const [advancePct, setAdvancePct] = useState(30);
  const [busy, setBusy] = useState(false);

  const toggleMode = async (supplierId: number, mode: 'delivery' | 'pickup') => {
    await api(`/cart/supplier/${supplierId}`, { method: 'PATCH', body: JSON.stringify({ fulfillment_mode: mode }) });
    await onReload(coupon);
    onToast(mode === 'pickup' ? 'Switched seller to Self-Pickup (₹0 delivery)' : 'Switched seller to Supplier Delivery');
  };

  const updateSlot = async (supplierId: number, slot: string) => {
    await api(`/cart/supplier/${supplierId}`, { method: 'PATCH', body: JSON.stringify({ slot_label: slot }) });
    await onReload(coupon);
  };

  const updateQty = async (cartItemId: number, qty: number) => {
    await api(`/cart/items/${cartItemId}`, { method: 'PATCH', body: JSON.stringify({ qty }) });
    await onReload(coupon);
  };

  const handleCheckout = async () => {
    setBusy(true);
    try {
      const res = await api('/orders/checkout', {
        method: 'POST',
        body: JSON.stringify({ payment_method: payMethod, coupon_code: coupon, cheque_ref: chequeRef, advance_pct: advancePct }),
      });
      onToast(`Placed ${res.order_count} split PO(s)! Handover OTP sent via WhatsApp/Push.`);
      await onReload('');
      onOrdersRedirect();
    } catch (e: any) {
      onToast(`Error: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  if (!cart || !cart.groups || cart.groups.length === 0) {
    return (
      <div className="card" style={{ textAlign: 'center', padding: 48 }}>
        <ShoppingBag size={40} color="var(--muted)" />
        <h2 style={{ margin: '12px 0 6px' }}>Your multi-seller cart is empty</h2>
        <p style={{ color: 'var(--muted)', margin: 0 }}>Compare offers from our 1P central warehouse and verified local suppliers to build your order.</p>
      </div>
    );
  }

  const paymentOptions: Array<{ key: typeof payMethod; label: string; desc: string }> = [
    { key: 'upi', label: 'UPI (Intent / QR / Collect)', desc: 'Instant Razorpay/Cashfree sandbox settlement' },
    { key: 'card', label: 'Debit / Credit Card', desc: 'Visa, Mastercard, RuPay corporate cards' },
    { key: 'netbanking', label: 'Net Banking (NEFT/RTGS/IMPS)', desc: 'HDFC, ICICI, SBI, Axis & 50+ Indian banks' },
    { key: 'wallet', label: 'Prepaid Kitchen Wallet', desc: 'Instant zero-friction debit from kitchen wallet' },
    { key: 'credit', label: 'B2B Credit Terms (Net-15 / Net-30)', desc: 'Uses approved credit limit; tracked in ledger' },
    { key: 'cod', label: 'Cash on Delivery (COD)', desc: 'Driver collects cash & confirms handover OTP' },
    { key: 'cheque', label: 'Cheque on Delivery', desc: 'Log cheque number at dock with OTP receipt' },
    { key: 'milestone', label: `Partial Advance (${advancePct}% / ${100 - advancePct}%)`, desc: 'Ideal for hotel banquets & catering bulk orders' },
  ];

  return (
    <div className="split-2">
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        {cart.groups.map((g: any) => (
          <div key={g.supplier_org_id} className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap', marginBottom: 12 }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                  <strong style={{ fontSize: 15.5 }}>{g.supplier_name}</strong>
                  {g.is_first_party && <span className="badge badge-accent">1P Assured</span>}
                  {g.is_interstate ? <span className="badge badge-info">IGST (Inter-state)</span> : <span className="badge badge-soft">CGST + SGST</span>}
                </div>
                <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 2 }}>
                  {g.supplier_city} · Pickup bay: {g.pickup_bay_instructions}
                </div>
              </div>
              <div style={{ display: 'flex', gap: 6 }}>
                <button
                  className={`chip ${g.fulfillment_mode === 'delivery' ? 'active' : ''}`}
                  onClick={() => toggleMode(g.supplier_org_id, 'delivery')}
                >
                  <Truck size={13} /> {t.delivery}
                </button>
                <button
                  className={`chip ${g.fulfillment_mode === 'pickup' ? 'active' : ''}`}
                  onClick={() => toggleMode(g.supplier_org_id, 'pickup')}
                >
                  <MapPin size={13} /> {t.pickup} (₹0)
                </button>
              </div>
            </div>

            <div className="field" style={{ maxWidth: 320 }}>
              <label>{g.fulfillment_mode === 'pickup' ? 'Self-Pickup Slot' : 'Delivery Slot'}</label>
              <select value={g.slot_label} onChange={(e) => updateSlot(g.supplier_org_id, e.target.value)}>
                <option>Today 11:00 AM – 1:00 PM</option>
                <option>Today 3:00 PM – 6:00 PM</option>
                <option>Tomorrow 6:00 AM – 9:00 AM</option>
                <option>Tomorrow 9:00 AM – 12:00 PM</option>
              </select>
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Item</th><th>HSN / GST</th><th>Qty</th><th>Rate</th><th style={{ textAlign: 'right' }}>Amount</th><th /></tr>
                </thead>
                <tbody>
                  {g.items.map((it: any) => (
                    <tr key={it.cart_item_id}>
                      <td><strong>{it.emoji} {it.name}</strong></td>
                      <td style={{ fontSize: 12, color: 'var(--muted)' }}>{it.hsn} · {it.gst_rate_bps / 100}%</td>
                      <td>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                          <button className="btn btn-outline btn-sm" onClick={() => updateQty(it.cart_item_id, Math.max(0, it.qty - 1))}>−</button>
                          <span style={{ minWidth: 24, textAlign: 'center', fontWeight: 700 }}>{it.qty}</span>
                          <button className="btn btn-outline btn-sm" onClick={() => updateQty(it.cart_item_id, it.qty + 1)}>+</button>
                        </div>
                      </td>
                      <td>{formatInr(it.unit_price_paise)}</td>
                      <td style={{ textAlign: 'right', fontWeight: 700 }}>{formatInr(it.line_subtotal_paise)}</td>
                      <td><button className="btn btn-ghost btn-sm" onClick={() => updateQty(it.cart_item_id, 0)}><Trash2 size={14} /></button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div style={{ textAlign: 'right', marginTop: 10, fontSize: 13, color: 'var(--muted)' }}>
              Subtotal {formatInr(g.subtotal_paise)} · Delivery {formatInr(g.delivery_fee_paise)} · GST {formatInr(g.cgst_paise + g.sgst_paise + g.igst_paise)} · <strong style={{ color: 'var(--ink)' }}>Seller Total {formatInr(g.total_paise)}</strong>
            </div>
          </div>
        ))}
      </div>

      <div className="card">
        <h3 style={{ margin: '0 0 12px' }}>Checkout Summary & Payment</h3>
        <div style={{ fontSize: 12, marginBottom: 12 }}>
          {cart.buyer_gst_registered ? (
            <span className="badge badge-soft">GSTIN B2B Tax Invoice (ITC eligible)</span>
          ) : (
            <span className="badge badge-neutral">Non-GSTIN Small Business Invoice Mode</span>
          )}
        </div>

        <div style={{ display: 'flex', gap: 6, marginBottom: 12 }}>
          <input
            value={coupon}
            onChange={(e) => setCoupon(e.target.value)}
            placeholder="Coupon (HORECA500 / FIRST10)"
            style={{ flex: 1, padding: '8px 10px', borderRadius: 8, border: '1px solid var(--line-strong)', fontSize: 13 }}
          />
          <button className="btn btn-outline btn-sm" onClick={() => onReload(coupon)}>Apply</button>
        </div>

        <div style={{ fontSize: 13.5, display: 'flex', flexDirection: 'column', gap: 6, borderTop: '1px solid var(--line)', borderBottom: '1px solid var(--line)', padding: '12px 0', marginBottom: 14 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>Subtotal</span><span>{formatInr(cart.subtotal_paise)}</span></div>
          <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>Delivery Fees</span><span>{formatInr(cart.delivery_fee_paise)}</span></div>
          <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>CGST + SGST</span><span>{formatInr(cart.cgst_paise + cart.sgst_paise)}</span></div>
          {cart.igst_paise > 0 && <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>IGST</span><span>{formatInr(cart.igst_paise)}</span></div>}
          {cart.discount_paise > 0 && <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--brand)', fontWeight: 700 }}><span>Coupon Discount</span><span>−{formatInr(cart.discount_paise)}</span></div>}
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 18, fontWeight: 800, paddingTop: 6 }}><span>Grand Total</span><span>{formatInr(cart.total_paise)}</span></div>
        </div>

        <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--muted)', textTransform: 'uppercase', marginBottom: 8 }}>Select Payment Method</div>
        {paymentOptions.map((po) => (
          <div key={po.key} className={`pay-option ${payMethod === po.key ? 'selected' : ''}`} onClick={() => setPayMethod(po.key)}>
            <input type="radio" checked={payMethod === po.key} readOnly style={{ marginTop: 3 }} />
            <div>
              <div style={{ fontWeight: 700, fontSize: 13 }}>{po.label}</div>
              <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>{po.desc}</div>
            </div>
          </div>
        ))}

        {payMethod === 'cheque' && (
          <div className="field"><label>Cheque Number & Bank</label><input value={chequeRef} onChange={(e) => setChequeRef(e.target.value)} placeholder="e.g. HDFC #440192" /></div>
        )}
        {payMethod === 'milestone' && (
          <div className="field">
            <label>Advance % ({advancePct}% now = {formatInr(Math.round((cart.total_paise * advancePct) / 100))})</label>
            <input type="range" min={10} max={90} step={10} value={advancePct} onChange={(e) => setAdvancePct(Number(e.target.value))} />
          </div>
        )}

        <button className="btn btn-primary btn-full" disabled={busy} onClick={handleCheckout} style={{ marginTop: 8, padding: '12px' }}>
          <CreditCard size={16} /> {busy ? 'Processing…' : t.checkout}
        </button>
      </div>
    </div>
  );
}

export function OrdersView({ lang, role }: { lang: Lang; role: string }) {
  const t = STRINGS[lang];
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [navMap, setNavMap] = useState<Record<number, NavigationInfo>>({});
  const [invoices, setInvoices] = useState<any[]>([]);

  const load = async () => {
    const [o, inv] = await Promise.all([api<{ items: OrderRecord[] }>('/orders'), api<{ items: any[] }>('/invoices')]);
    setOrders(o.items);
    setInvoices(inv.items);
  };

  useEffect(() => { void load(); }, []);

  const fetchNav = async (orderId: number) => {
    const info = await api<NavigationInfo>(`/orders/${orderId}/navigation`);
    setNavMap((m) => ({ ...m, [orderId]: info }));
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h2 style={{ margin: 0 }}>{t.orders}</h2>
        <button className="btn btn-outline btn-sm" onClick={load}><RefreshCw size={14} /> Refresh</button>
      </div>

      {orders.length === 0 ? (
        <div className="card" style={{ padding: 36, textAlign: 'center', color: 'var(--muted)' }}>No purchase orders yet.</div>
      ) : orders.map((o) => {
        const nav = navMap[o.id];
        const inv = invoices.find((i) => i.order_id === o.id);
        return (
          <div key={o.id} className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 10 }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                  <strong style={{ fontSize: 16 }}>{o.po_number}</strong>
                  <span className={`badge ${o.fulfillment_mode === 'pickup' ? 'badge-info' : 'badge-soft'}`}>
                    {o.fulfillment_mode === 'pickup' ? 'Self-Pickup' : 'Delivery'}
                  </span>
                  <span className="badge badge-accent">{o.status.replace(/_/g, ' ')}</span>
                  <span className="badge badge-neutral">{o.payment_method.toUpperCase()} · {o.payment_status}</span>
                </div>
                <div style={{ fontSize: 13, color: 'var(--muted)', marginTop: 4 }}>
                  {o.supplier_name} → <strong>{o.buyer_name}</strong> · Slot: {o.slot_label}
                  {o.driver_name && <> · Driver: <strong>{o.driver_name}</strong></>}
                </div>
              </div>
              <div style={{ textAlign: 'right' }}>
                <div className="price-lg">{formatInr(o.total_paise)}</div>
                <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>Payout: {o.payout_status.replace(/_/g, ' ')}</div>
              </div>
            </div>

            <div className="otp-box" style={{ marginTop: 12 }}>
              <div>
                <strong>{o.fulfillment_mode === 'pickup' ? 'Pickup Handover OTP (Show at Supplier Bay)' : 'Delivery Handover OTP (Share with Driver at Dock)'}</strong>
                <div style={{ fontSize: 12, color: 'var(--muted)' }}>
                  {o.fulfillment_mode === 'pickup' ? o.pickup_bay_instructions : o.dock_instructions || o.destination_address}
                </div>
              </div>
              <div className="otp-code">{role === 'driver' ? '••••••' : o.handover_otp_plain}</div>
            </div>

            {o.grn_short_note && <div className="badge badge-danger" style={{ marginTop: 10, padding: '6px 10px' }}>{o.grn_short_note}</div>}

            <div style={{ display: 'flex', gap: 8, marginTop: 12, flexWrap: 'wrap' }}>
              <button className="btn btn-primary btn-sm" onClick={() => fetchNav(o.id)}>
                <Navigation size={14} /> {o.fulfillment_mode === 'pickup' ? t.navPickup : t.navDock}
              </button>
              {inv && (
                <a className="btn btn-outline btn-sm" href={`/api/invoices/${inv.id}/html`} target="_blank" rel="noreferrer">
                  <FileText size={14} /> GST Tax Invoice ({inv.invoice_number})
                </a>
              )}
            </div>

            {nav && (
              <div style={{ marginTop: 12, padding: 12, borderRadius: 12, background: 'var(--info-soft)', border: '1px solid #c3dafe' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 13.5, color: 'var(--info)' }}>
                      Google Maps Route: {nav.eta_label}
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--ink)', marginTop: 2 }}>
                      <strong>From:</strong> {nav.origin.label}<br />
                      <strong>To:</strong> {nav.destination.label}<br />
                      <strong>Note:</strong> {nav.instructions}
                    </div>
                  </div>
                  <a href={nav.google_maps_directions_url} target="_blank" rel="noreferrer" className="btn btn-primary btn-sm">
                    <ExternalLink size={14} /> Open Google Maps Turn-by-Turn
                  </a>
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function LedgerView({ onToast }: { onToast: (msg: string) => void }) {
  const [data, setData] = useState<any>(null);
  const [topup, setTopup] = useState('5000');

  const load = async () => setData(await api('/payments/ledger'));
  useEffect(() => { void load(); }, []);

  if (!data) return <div className="card">Loading credit & wallet ledger…</div>;
  const acc = data.buyer_account;

  const handleTopup = async () => {
    await api('/payments/wallet/topup', { method: 'POST', body: JSON.stringify({ amount_paise: Math.round(Number(topup) * 100) }) });
    onToast(`Added ₹${topup} to Kitchen Wallet (UPI sandbox)`);
    await load();
  };

  const handleSettle = async (id: number, method: 'upi' | 'wallet') => {
    try {
      await api('/payments/ledger/settle', { method: 'POST', body: JSON.stringify({ ledger_id: id, method }) });
      onToast(`Credit invoice settled via ${method.toUpperCase()}!`);
      await load();
    } catch (e: any) {
      onToast(e.message);
    }
  };

  return (
    <div>
      {acc && (
        <div className="kpi-grid">
          <div className="kpi-card"><div className="label">Kitchen Wallet</div><div className="val">{formatInr(acc.wallet_balance_paise)}</div><div className="sub">Instant checkout & refunds</div></div>
          <div className="kpi-card"><div className="label">Available Credit</div><div className="val">{formatInr(acc.available_credit_paise)}</div><div className="sub">Limit {formatInr(acc.credit_limit_paise)} · Net-{acc.credit_days}</div></div>
          <div className="kpi-card"><div className="label">Due in 0–7 Days</div><div className="val" style={{ color: 'var(--accent)' }}>{formatInr(data.aging.due_0_7_paise)}</div><div className="sub">Auto WhatsApp reminder active</div></div>
          <div className="kpi-card"><div className="label">Due in 8–30 Days</div><div className="val">{formatInr(data.aging.due_8_30_paise)}</div><div className="sub">{acc.is_pro_member ? 'Business Pro Member' : 'Standard Buyer'}</div></div>
        </div>
      )}

      {acc && (
        <div className="card" style={{ marginBottom: 16, display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <Wallet size={18} color="var(--brand)" />
          <strong>Top Up Prepaid Kitchen Wallet:</strong>
          <input value={topup} onChange={(e) => setTopup(e.target.value)} style={{ width: 110, padding: '7px 10px', borderRadius: 8, border: '1px solid var(--line-strong)' }} />
          <button className="btn btn-primary btn-sm" onClick={handleTopup}><Plus size={14} /> Add via UPI</button>
        </div>
      )}

      <div className="card table-wrap">
        <h3 style={{ marginTop: 0 }}>Double-Entry Payment & Credit Ledger</h3>
        <table>
          <thead><tr><th>Type</th><th>Description</th><th>Due Date</th><th>Amount</th><th>Status / Action</th></tr></thead>
          <tbody>
            {data.entries.map((e: any) => (
              <tr key={e.id}>
                <td><span className="badge badge-neutral">{e.entry_type}</span></td>
                <td>{e.description}</td>
                <td>{e.due_date || '—'}</td>
                <td style={{ fontWeight: 700 }}>{formatInr(e.amount_paise)}</td>
                <td>
                  {e.settled ? <span className="badge badge-soft"><CheckCircle2 size={12} /> Settled</span> : (
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button className="btn btn-primary btn-sm" onClick={() => handleSettle(e.id, 'upi')}>Pay UPI</button>
                      <button className="btn btn-outline btn-sm" onClick={() => handleSettle(e.id, 'wallet')}>Use Wallet</button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ProcurementExtrasView({ onCartReload, onToast }: { onCartReload: () => Promise<void>; onToast: (msg: string) => void }) {
  const [rfqs, setRfqs] = useState<any[]>([]);
  const [parLists, setParLists] = useState<any[]>([]);
  const [standing, setStanding] = useState<any[]>([]);
  const [title, setTitle] = useState('');
  const [guests, setGuests] = useState('250');

  const load = async () => {
    const [r, p, s] = await Promise.all([
      api<{ items: any[] }>('/rfqs'),
      api<{ items: any[] }>('/par-lists'),
      api<{ items: any[] }>('/standing-orders'),
    ]);
    setRfqs(r.items);
    setParLists(p.items);
    setStanding(s.items);
  };
  useEffect(() => { void load(); }, []);

  const createRfq = async () => {
    if (!title.trim()) return;
    await api('/rfqs', {
      method: 'POST',
      body: JSON.stringify({
        title,
        guest_count: Number(guests) || 100,
        needed_by_date: '2027-01-10',
        items: [{ name: 'Bulk Raw Material Lot', qty: 10, unit: 'case' }],
      }),
    });
    setTitle('');
    onToast('Event/Banquet RFQ broadcast to verified suppliers!');
    await load();
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="card">
        <h3 style={{ marginTop: 0 }}>Create Banquet / Catering Bulk RFQ</h3>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Corporate Buffet — 250 Guests" style={{ flex: 1, minWidth: 220, padding: '9px 12px', borderRadius: 10, border: '1px solid var(--line-strong)' }} />
          <input value={guests} onChange={(e) => setGuests(e.target.value)} placeholder="Guests" style={{ width: 90, padding: '9px 12px', borderRadius: 10, border: '1px solid var(--line-strong)' }} />
          <button className="btn btn-primary" onClick={createRfq}>Post RFQ</button>
        </div>
      </div>

      <div className="row-form">
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Par Lists (1-Click Delta Reorder)</h3>
          {parLists.map((p) => (
            <div key={p.id} style={{ padding: 12, border: '1px solid var(--line)', borderRadius: 10, marginBottom: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <strong>{p.name}</strong>
                <button
                  className="btn btn-primary btn-sm"
                  onClick={async () => {
                    await api(`/par-lists/${p.id}/load-to-cart`, { method: 'POST' });
                    await onCartReload();
                    onToast(`Loaded restock deltas from "${p.name}" into cart!`);
                  }}
                >
                  Load Deltas to Cart
                </button>
              </div>
              <ul style={{ margin: '8px 0 0', paddingLeft: 18, fontSize: 12.5, color: 'var(--muted)' }}>
                {p.items.map((it: any, i: number) => <li key={i}>{it.name}: Par {it.par_qty} / On-hand {it.on_hand_qty} (Need {Math.max(0, it.par_qty - it.on_hand_qty)})</li>)}
              </ul>
            </div>
          ))}
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>Subscribe & Save (Standing Orders)</h3>
          {standing.length === 0 ? <p style={{ fontSize: 13, color: 'var(--muted)' }}>No active recurring deliveries yet.</p> : standing.map((st) => (
            <div key={st.id} style={{ padding: 12, border: '1px solid var(--line)', borderRadius: 10, marginBottom: 10 }}>
              <strong>{st.name_en || st.title_override}</strong>
              <div style={{ fontSize: 12.5, color: 'var(--muted)' }}>
                Qty {st.qty} · {st.cadence} · {st.fulfillment_mode} · Next run: {st.next_run_date}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Active RFQs & Supplier Bids</h3>
        {rfqs.map((r) => (
          <div key={r.id} style={{ padding: 12, border: '1px solid var(--line)', borderRadius: 10, marginBottom: 10 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <strong>{r.rfq_number} — {r.title}</strong>
              <span className="badge badge-soft">{r.guest_count} guests · {r.status}</span>
            </div>
            <div style={{ fontSize: 12.5, color: 'var(--muted)', marginTop: 4 }}>Needed by: {r.needed_by_date} · {r.quotes.length} private quote(s)</div>
            {r.quotes.map((q: any) => (
              <div key={q.id} style={{ marginTop: 8, padding: 8, background: 'var(--brand-soft)', borderRadius: 8, fontSize: 12.5 }}>
                <strong>{q.supplier_name}</strong>: {formatInr(q.total_paise)} ({q.lead_hours}h lead) — {q.note}
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

export function BuyerKycView({ org, onSaved, onToast }: { org: BuyerOrg | null; onSaved: () => Promise<void>; onToast: (msg: string) => void }) {
  const [name, setName] = useState(org?.business_name || '');
  const [bType, setBType] = useState(org?.business_type || 'restaurant');
  const [fssai, setFssai] = useState(org?.fssai_number || '');
  const [gstReg, setGstReg] = useState(org ? Boolean(org.gst_registered) : false);
  const [gstin, setGstin] = useState(org?.gstin || '');
  const [pan, setPan] = useState(org?.pan || '');
  const [addr, setAddr] = useState(org?.address_line || '');
  const [dock, setDock] = useState(org?.dock_instructions || '');

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api('/kyc/buyer', {
        method: 'POST',
        body: JSON.stringify({
          business_name: name, business_type: bType, fssai_number: fssai,
          gst_registered: gstReg, gstin, pan, address_line: addr, dock_instructions: dock,
        }),
      });
      await onSaved();
      onToast('Buyer KYC saved! GSTIN optional setting applied.');
    } catch (err: any) {
      onToast(err.message);
    }
  };

  return (
    <form className="card" onSubmit={handleSave} style={{ maxWidth: 680 }}>
      <h2 style={{ marginTop: 0 }}>Business Profile & KYC (Optional GSTIN for Small Cafés)</h2>
      <div className="row-form">
        <div className="field"><label>Business Name</label><input value={name} onChange={(e) => setName(e.target.value)} required /></div>
        <div className="field">
          <label>Business Type</label>
          <select value={bType} onChange={(e) => setBType(e.target.value)}>
            <option value="restaurant">Restaurant</option>
            <option value="hotel">Hotel / Resort</option>
            <option value="catering">Catering / Banquet</option>
            <option value="cafe">Café / Coffee Shop</option>
            <option value="cloud_kitchen">Cloud Kitchen</option>
            <option value="bakery">Bakery / Sweet Shop</option>
            <option value="qsr">QSR / Fast Food</option>
            <option value="hostel_canteen">Hostel / Canteen</option>
          </select>
        </div>
      </div>
      <div className="row-form">
        <div className="field"><label>FSSAI License #</label><input value={fssai} onChange={(e) => setFssai(e.target.value)} placeholder="14-digit FSSAI number" /></div>
        <div className="field"><label>PAN</label><input value={pan} onChange={(e) => setPan(e.target.value)} placeholder="AABCS1429B" /></div>
      </div>
      <div className="pay-option" style={{ background: 'var(--bg)' }} onClick={() => setGstReg((v) => !v)}>
        <input type="checkbox" checked={gstReg} readOnly />
        <div>
          <strong>I am GST-registered (Optional)</strong>
          <div style={{ fontSize: 12, color: 'var(--muted)' }}>
            Leave unchecked for small restaurants/cafés without GST registration to receive standard non-GSTIN invoices.
          </div>
        </div>
      </div>
      {gstReg && (
        <div className="field"><label>GSTIN (15 characters)</label><input value={gstin} onChange={(e) => setGstin(e.target.value)} placeholder="27AABCS1429B1Z1" /></div>
      )}
      <div className="field"><label>Delivery Kitchen Address</label><input value={addr} onChange={(e) => setAddr(e.target.value)} required /></div>
      <div className="field"><label>Unloading Dock / Gate Instructions (Shown to Driver on Google Maps)</label><textarea rows={2} value={dock} onChange={(e) => setDock(e.target.value)} /></div>
      <button className="btn btn-primary" type="submit">Save & Verify Profile</button>
    </form>
  );
}
