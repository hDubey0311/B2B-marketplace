import { useEffect, useState } from 'react';
import { Bell, CheckCircle2, ExternalLink, MapPin, Navigation, PackageCheck, ShieldAlert, Truck } from 'lucide-react';
import { api } from '../api';
import { formatInr } from '../i18n';
import type { NavigationInfo, OrderRecord } from '../types';

export function SupplierAndDriverView({
  role,
  onToast,
}: {
  role: string;
  onToast: (msg: string) => void;
}) {
  const [mode, setMode] = useState<'manager' | 'driver'>(role === 'driver' ? 'driver' : 'manager');
  const [offers, setOffers] = useState<any[]>([]);
  const [drivers, setDrivers] = useState<any[]>([]);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [navMap, setNavMap] = useState<Record<number, NavigationInfo>>({});
  const [otpInput, setOtpInput] = useState<Record<number, string>>({});
  const [shortInput, setShortInput] = useState<Record<number, string>>({});
  const [codInput, setCodInput] = useState<Record<number, string>>({});

  const load = async () => {
    const oRes = await api<{ items: OrderRecord[] }>('/orders');
    setOrders(oRes.items);
    if (role !== 'driver') {
      const sRes = await api<{ items: any[]; drivers: any[] }>('/supplier/offers');
      setOffers(sRes.items);
      setDrivers(sRes.drivers);
    }
  };
  useEffect(() => { void load(); }, [role]);

  const loadNav = async (id: number) => {
    const info = await api<NavigationInfo>(`/orders/${id}/navigation`);
    setNavMap((m) => ({ ...m, [id]: info }));
  };

  const assignDriver = async (orderId: number, driverId: number) => {
    await api(`/orders/${orderId}/assign-driver`, { method: 'POST', body: JSON.stringify({ driver_user_id: driverId }) });
    onToast('Driver assigned & Push notification sent!');
    await load();
  };

  const markStatus = async (orderId: number, status: string) => {
    await api(`/orders/${orderId}/status`, { method: 'POST', body: JSON.stringify({ status }) });
    onToast(`Order updated → ${status.replace(/_/g, ' ')}`);
    await load();
  };

  const completeHandover = async (o: OrderRecord) => {
    try {
      const shortQty = Number(shortInput[o.id] || 0);
      const unitP = o.items[0]?.unit_price_paise || 0;
      await api(`/orders/${o.id}/handover`, {
        method: 'POST',
        body: JSON.stringify({
          otp: otpInput[o.id] || '',
          short_qty: shortQty,
          credit_note_paise: shortQty > 0 ? shortQty * unitP : 0,
          cod_collected_paise: Math.round(Number(codInput[o.id] || 0) * 100),
          pod_note: mode === 'driver' ? 'Delivered at dock with OTP' : 'Picked up at bay with OTP',
        }),
      });
      onToast(shortQty > 0 ? 'Handover complete + GRN Credit Note issued to buyer wallet!' : 'Handover OTP verified! Escrow payout released.');
      await load();
    } catch (e: any) {
      onToast(e.message);
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 14 }}>
        <h2 style={{ margin: 0 }}>{mode === 'driver' ? 'Driver Delivery Mode (Turn-by-Turn Maps & OTP)' : 'Supplier Manager Portal'}</h2>
        {role !== 'driver' && (
          <div style={{ display: 'flex', gap: 6 }}>
            <button className={`chip ${mode === 'manager' ? 'active' : ''}`} onClick={() => setMode('manager')}>Manager Mode</button>
            <button className={`chip ${mode === 'driver' ? 'active' : ''}`} onClick={() => setMode('driver')}><Truck size={13} /> Driver Mode</button>
          </div>
        )}
      </div>

      {mode === 'driver' ? (
        <div>
          {orders.filter((o) => o.fulfillment_mode === 'delivery').length === 0 ? (
            <div className="card">No delivery stops assigned right now.</div>
          ) : orders.filter((o) => o.fulfillment_mode === 'delivery').map((o) => {
            const nav = navMap[o.id];
            return (
              <div key={o.id} className="driver-card">
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
                  <div>
                    <span className="badge badge-accent">{o.status.replace(/_/g, ' ')}</span>
                    <h3 style={{ margin: '8px 0 4px', fontSize: 20 }}>{o.buyer_name}</h3>
                    <div className="muted" style={{ fontSize: 13 }}>{o.po_number} · {o.slot_label}</div>
                    <div className="muted" style={{ fontSize: 13, marginTop: 4 }}><MapPin size={13} style={{ verticalAlign: 'middle' }} /> {o.dock_instructions || o.destination_address}</div>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <div style={{ fontSize: 12 }} className="muted">Collect COD / Balance</div>
                    <div style={{ fontSize: 24, fontWeight: 800, color: '#f7c87e' }}>{formatInr(o.balance_due_paise)}</div>
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8, marginTop: 14, flexWrap: 'wrap' }}>
                  <button className="btn btn-accent" onClick={() => loadNav(o.id)}><Navigation size={16} /> Get Google Maps Route</button>
                  {nav && (
                    <a href={nav.google_maps_directions_url} target="_blank" rel="noreferrer" className="btn btn-primary">
                      <ExternalLink size={16} /> Launch Navigation ({nav.eta_label})
                    </a>
                  )}
                </div>
                {o.status !== 'delivered' && (
                  <div style={{ marginTop: 14, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 8 }}>
                    <input
                      placeholder="6-digit Delivery OTP"
                      value={otpInput[o.id] || ''}
                      onChange={(e) => setOtpInput((m) => ({ ...m, [o.id]: e.target.value }))}
                      style={{ padding: '10px', borderRadius: 10, border: '1px solid #355447', background: '#18362a', color: '#fff' }}
                    />
                    <input
                      type="number"
                      placeholder="Short Qty (GRN)"
                      value={shortInput[o.id] || ''}
                      onChange={(e) => setShortInput((m) => ({ ...m, [o.id]: e.target.value }))}
                      style={{ padding: '10px', borderRadius: 10, border: '1px solid #355447', background: '#18362a', color: '#fff' }}
                    />
                    <input
                      type="number"
                      placeholder="COD Collected ₹"
                      value={codInput[o.id] || ''}
                      onChange={(e) => setCodInput((m) => ({ ...m, [o.id]: e.target.value }))}
                      style={{ padding: '10px', borderRadius: 10, border: '1px solid #355447', background: '#18362a', color: '#fff' }}
                    />
                    <button className="btn btn-primary" onClick={() => completeHandover(o)}><PackageCheck size={16} /> Verify & Complete</button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card table-wrap">
            <h3 style={{ marginTop: 0 }}>Incoming Orders, Dispatch & Pickup Bay Desk</h3>
            <table>
              <thead><tr><th>PO #</th><th>Mode / Buyer</th><th>Status</th><th>Total / Payout</th><th>Actions</th></tr></thead>
              <tbody>
                {orders.map((o) => (
                  <tr key={o.id}>
                    <td><strong>{o.po_number}</strong><div style={{ fontSize: 11.5, color: 'var(--muted)' }}>{o.slot_label}</div></td>
                    <td>
                      <span className={`badge ${o.fulfillment_mode === 'pickup' ? 'badge-info' : 'badge-soft'}`}>{o.fulfillment_mode}</span>
                      <div style={{ fontSize: 12.5, marginTop: 2 }}>{o.buyer_name}</div>
                    </td>
                    <td><span className="badge badge-accent">{o.status.replace(/_/g, ' ')}</span></td>
                    <td><strong>{formatInr(o.total_paise)}</strong><div style={{ fontSize: 11.5, color: 'var(--muted)' }}>Net: {formatInr(o.net_payout_paise)}</div></td>
                    <td>
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
                        {o.fulfillment_mode === 'pickup' && o.status === 'placed' && (
                          <button className="btn btn-primary btn-sm" onClick={() => markStatus(o.id, 'ready_for_pickup')}>Mark Ready for Pickup</button>
                        )}
                        {o.fulfillment_mode === 'delivery' && o.status !== 'delivered' && drivers.length > 0 && (
                          <button className="btn btn-outline btn-sm" onClick={() => assignDriver(o.id, drivers[0].id)}>Assign {drivers[0].full_name.split(' ')[0]}</button>
                        )}
                        {(o.status === 'ready_for_pickup' || o.status === 'out_for_delivery') && (
                          <>
                            <input placeholder="OTP" value={otpInput[o.id] || ''} onChange={(e) => setOtpInput((m) => ({ ...m, [o.id]: e.target.value }))} style={{ width: 78, padding: '5px 7px', borderRadius: 6, border: '1px solid var(--line-strong)', fontSize: 12 }} />
                            <button className="btn btn-primary btn-sm" onClick={() => completeHandover(o)}>Verify</button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="card table-wrap">
            <h3 style={{ marginTop: 0 }}>My Active Offers (Master SKU & Independent)</h3>
            <table>
              <thead><tr><th>SKU / Product</th><th>Type</th><th>Price</th><th>Stock</th><th>Delivery / Pickup</th></tr></thead>
              <tbody>
                {offers.map((of) => (
                  <tr key={of.id}>
                    <td><strong>{of.master_name || of.title_override}</strong><div style={{ fontSize: 11.5, color: 'var(--muted)' }}>{of.sku} · Bin {of.warehouse_bin || '—'}</div></td>
                    <td><span className="badge badge-neutral">{of.master_product_id ? 'Master SKU' : 'Independent'}</span></td>
                    <td style={{ fontWeight: 700 }}>{formatInr(of.price_paise)}</td>
                    <td>{of.stock_qty}</td>
                    <td style={{ fontSize: 12 }}>{of.delivery_available ? 'Delivery' : ''} {of.pickup_available ? '· Pickup' : ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export function WarehouseOpsView() {
  const [data, setData] = useState<any>(null);
  useEffect(() => { api('/warehouse/overview').then(setData).catch(() => {}); }, []);
  if (!data) return <div className="card">Loading 1P Central Warehouse Console…</div>;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="kpi-grid">
        <div className="kpi-card"><div className="label">1P Hub Location</div><div className="val" style={{ fontSize: 18 }}>{data.warehouse.city}</div><div className="sub">{data.warehouse.pickup_hours}</div></div>
        <div className="kpi-card"><div className="label">Tracked Bins</div><div className="val">{data.inventory_bins.length}</div><div className="sub">Vashi APMC Central Hub</div></div>
        <div className="kpi-card"><div className="label">Pickup Bay Queue</div><div className="val">{data.pickup_bay_orders.length}</div><div className="sub">{data.warehouse.pickup_bay_instructions}</div></div>
      </div>

      <div className="card table-wrap">
        <h3 style={{ marginTop: 0 }}>1P Inventory Bin Stock (Lowest First)</h3>
        <table>
          <thead><tr><th>Bin</th><th>SKU / Item</th><th>Pack</th><th>Price</th><th>Stock</th></tr></thead>
          <tbody>
            {data.inventory_bins.map((b: any) => (
              <tr key={b.id}>
                <td><span className="badge badge-accent">{b.warehouse_bin}</span></td>
                <td><strong>{b.name_en}</strong><div style={{ fontSize: 11.5, color: 'var(--muted)' }}>{b.sku}</div></td>
                <td>{b.pack_size}</td>
                <td>{formatInr(b.price_paise)}</td>
                <td style={{ fontWeight: 700, color: b.stock_qty < 60 ? 'var(--danger)' : 'var(--brand)' }}>{b.stock_qty}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function AdminConsoleView({ onToast }: { onToast: (msg: string) => void }) {
  const [data, setData] = useState<any>(null);
  const load = async () => setData(await api('/admin/overview'));
  useEffect(() => { void load(); }, []);

  if (!data) return <div className="card">Loading Admin Console…</div>;
  const mon = data.monetization;

  const toggleLaunchZero = async () => {
    const next = !mon.zero_commission_launch_mode;
    await api('/admin/monetization', { method: 'PATCH', body: JSON.stringify({ zero_commission_launch_mode: next }) });
    onToast(next ? '0% Commission Launch Promo ENABLED' : 'Category commission % ENABLED');
    await load();
  };

  const kycDecision = async (id: number, status: 'verified' | 'rejected') => {
    await api(`/admin/kyc/supplier/${id}/decision`, { method: 'POST', body: JSON.stringify({ status, note: `Reviewed by admin` }) });
    onToast(`Supplier #${id} marked ${status}`);
    await load();
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="kpi-grid">
        <div className="kpi-card"><div className="label">Total GMV</div><div className="val">{formatInr(data.kpis.gmv_paise)}</div><div className="sub">{data.kpis.order_count} orders</div></div>
        <div className="kpi-card"><div className="label">Pending Supplier KYC</div><div className="val" style={{ color: 'var(--accent)' }}>{data.kpis.pending_kyc_count}</div><div className="sub">{data.kpis.verified_suppliers} verified live</div></div>
        <div className="kpi-card"><div className="label">Registered Buyers</div><div className="val">{data.kpis.registered_buyers}</div><div className="sub">GSTIN & Non-GSTIN HoReCa</div></div>
        <div className="kpi-card">
          <div className="label">Launch Commission Mode</div>
          <div className="val" style={{ fontSize: 18 }}>{mon.zero_commission_launch_mode ? '0% Promo ON' : 'Standard %'}</div>
          <button className="btn btn-outline btn-sm" style={{ marginTop: 6 }} onClick={toggleLaunchZero}>Toggle Commission</button>
        </div>
      </div>

      <div className="card table-wrap">
        <h3 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}><ShieldAlert size={18} color="var(--accent)" /> Supplier KYC Verification Queue</h3>
        {data.pending_suppliers.length === 0 ? <p style={{ fontSize: 13, color: 'var(--muted)' }}>All supplier applications reviewed.</p> : (
          <table>
            <thead><tr><th>Supplier</th><th>FSSAI / GSTIN / PAN</th><th>City</th><th>Action</th></tr></thead>
            <tbody>
              {data.pending_suppliers.map((s: any) => (
                <tr key={s.id}>
                  <td><strong>{s.business_name}</strong><div style={{ fontSize: 12, color: 'var(--muted)' }}>{s.specialty}</div></td>
                  <td style={{ fontSize: 12 }}>FSSAI: {s.fssai_number}<br />GSTIN: {s.gstin} · PAN: {s.pan}</td>
                  <td>{s.city}, {s.state}</td>
                  <td>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button className="btn btn-primary btn-sm" onClick={() => kycDecision(s.id, 'verified')}><CheckCircle2 size={13} /> Approve</button>
                      <button className="btn btn-outline btn-sm" onClick={() => kycDecision(s.id, 'rejected')}>Reject</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card table-wrap">
        <h3 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}><Bell size={18} color="var(--brand)" /> WhatsApp Business & FCM Push Outbox</h3>
        <table>
          <thead><tr><th>Channel</th><th>Recipient</th><th>Title</th><th>Message</th></tr></thead>
          <tbody>
            {data.outbox.map((m: any) => (
              <tr key={m.id}>
                <td><span className={`badge ${m.channel === 'whatsapp' ? 'badge-soft' : 'badge-info'}`}>{m.channel}</span></td>
                <td style={{ fontSize: 12 }}>{m.recipient}</td>
                <td style={{ fontWeight: 700, fontSize: 12.5 }}>{m.title}</td>
                <td style={{ fontSize: 12, color: 'var(--muted)' }}>{m.body}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
