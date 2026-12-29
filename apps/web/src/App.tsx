import { useCallback, useEffect, useState } from 'react';
import {
  Building2,
  FileSpreadsheet,
  Globe,
  MapPin,
  Package,
  Search,
  ShieldCheck,
  ShoppingCart,
  Store,
  Truck,
  User,
  Wallet,
} from 'lucide-react';
import { api, getToken, setToken } from './api';
import { formatInr, type Lang, STRINGS } from './i18n';
import type { BuyerOrg, CatalogItem, UserRecord } from './types';
import { AuthModal } from './components/AuthModal';
import { ProductCompareModal } from './components/ProductCompareModal';
import { BuyerKycView, CartView, LedgerView, OrdersView, ProcurementExtrasView } from './components/BuyerViews';
import { AdminConsoleView, SupplierAndDriverView, WarehouseOpsView } from './components/OpsViews';

type Tab = 'market' | 'cart' | 'orders' | 'ledger' | 'rfqs' | 'kyc' | 'supplier' | 'warehouse' | 'admin';

export function App() {
  const [lang, setLang] = useState<Lang>('en');
  const t = STRINGS[lang];
  const [tab, setTab] = useState<Tab>('market');
  const [user, setUser] = useState<UserRecord | null>(null);
  const [buyerOrg, setBuyerOrg] = useState<BuyerOrg | null>(null);
  const [demoAccounts, setDemoAccounts] = useState<any[]>([]);
  const [authOpen, setAuthOpen] = useState(false);

  const [categories, setCategories] = useState<any[]>([]);
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [zeroComm, setZeroComm] = useState(true);
  const [q, setQ] = useState('');
  const [catSlug, setCatSlug] = useState('');
  const [only1p, setOnly1p] = useState(false);
  const [pickupOnly, setPickupOnly] = useState(false);
  const [sort, setSort] = useState('featured');
  const [compareItem, setCompareItem] = useState<CatalogItem | null>(null);

  const [cart, setCart] = useState<any>(null);
  const [toast, setToast] = useState('');

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast((cur) => (cur === msg ? '' : cur)), 3400);
  }, []);

  const loadSession = useCallback(async () => {
    const demos = await api<{ accounts: any[] }>('/auth/demo-accounts').catch(() => ({ accounts: [] }));
    setDemoAccounts(demos.accounts);
    if (!getToken()) {
      // Auto sign-in as demo buyer on first visit so marketplace is immediately interactive
      if (demos.accounts.length > 0) {
        const res = await api('/auth/demo-login', { method: 'POST', body: JSON.stringify({ user_id: demos.accounts[0].id }) }).catch(() => null);
        if (res?.token) {
          setToken(res.token);
          setUser(res.user);
          setBuyerOrg(res.buyer_org);
          return;
        }
      }
      setUser(null);
      setBuyerOrg(null);
      return;
    }
    try {
      const me = await api('/auth/me');
      setUser(me.user);
      setBuyerOrg(me.buyer_org);
      if (me.user?.role === 'driver' || me.user?.role === 'supplier') setTab('supplier');
      else if (me.user?.role === 'warehouse_ops') setTab('warehouse');
      else if (me.user?.role === 'admin') setTab('admin');
      else setTab('market');
    } catch {
      setToken(null);
      setUser(null);
      setBuyerOrg(null);
    }
  }, []);

  const loadCatalog = useCallback(async () => {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (catSlug) params.set('category', catSlug);
    if (only1p) params.set('is_1p', 'true');
    if (pickupOnly) params.set('pickup_only', 'true');
    if (sort) params.set('sort', sort);
    const [cats, catRes] = await Promise.all([
      api<{ items: any[] }>('/categories'),
      api<{ items: CatalogItem[]; zero_commission_launch_mode: boolean }>(`/catalog?${params.toString()}`),
    ]);
    setCategories(cats.items);
    setCatalog(catRes.items);
    setZeroComm(catRes.zero_commission_launch_mode);
  }, [q, catSlug, only1p, pickupOnly, sort]);

  const loadCart = useCallback(async (coupon = '') => {
    if (!getToken()) { setCart(null); return; }
    try {
      const res = await api(`/cart${coupon ? `?coupon=${encodeURIComponent(coupon)}` : ''}`);
      setCart(res);
    } catch {
      setCart(null);
    }
  }, []);

  useEffect(() => { void loadSession(); }, [loadSession]);
  useEffect(() => { void loadCatalog(); }, [loadCatalog]);
  useEffect(() => { if (user?.role === 'buyer') void loadCart(); }, [user, loadCart]);

  const addToCart = async (offerId: number, qty: number, mode: 'delivery' | 'pickup' = 'delivery') => {
    if (!user || user.role !== 'buyer') {
      setAuthOpen(true);
      showToast('Switch to a Buyer account to add items to cart.');
      return;
    }
    try {
      await api('/cart/items', { method: 'POST', body: JSON.stringify({ offer_id: offerId, qty, fulfillment_mode: mode }) });
      await loadCart();
      showToast(`Added ${qty} unit(s) to cart (${mode === 'pickup' ? 'Self-Pickup' : 'Delivery'})`);
    } catch (e: any) {
      showToast(e.message);
    }
  };

  const toggleLanguage = async () => {
    const next: Lang = lang === 'en' ? 'hi' : 'en';
    setLang(next);
    if (user) void api('/auth/language', { method: 'PATCH', body: JSON.stringify({ language: next }) }).catch(() => {});
  };

  return (
    <div>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand-mark" onClick={() => setTab('market')}>
            <div className="brand-logo">PB</div>
            <div>
              <div className="brand-title">PantryBridge India</div>
              <div className="brand-sub">{t.brandSub}</div>
            </div>
          </div>

          <div className="search-wrap">
            <Search size={16} className="search-icon" />
            <input
              id="catalog-search"
              value={q}
              onChange={(e) => { setQ(e.target.value); if (tab !== 'market') setTab('market'); }}
              placeholder={t.searchPlaceholder}
            />
          </div>

          <div className="topbar-actions">
            <button className="btn btn-outline btn-sm" onClick={toggleLanguage}>
              <Globe size={14} /> {lang === 'en' ? 'हिन्दी' : 'English'}
            </button>
            <button className="btn btn-outline btn-sm" onClick={() => setAuthOpen(true)}>
              <User size={14} /> {user ? user.full_name.split(' ')[0] : t.signIn}
            </button>
            {user?.role === 'buyer' && (
              <button className="btn btn-primary btn-sm" onClick={() => setTab('cart')}>
                <ShoppingCart size={14} /> {t.cart} {cart?.item_count ? `(${cart.item_count})` : ''}
              </button>
            )}
          </div>
        </div>

        <nav className="nav-strip">
          <div className="nav-strip-inner">
            <button className={`nav-tab ${tab === 'market' ? 'active' : ''}`} onClick={() => setTab('market')}><Store size={14} /> {t.marketplace}</button>
            {user?.role === 'buyer' && (
              <>
                <button className={`nav-tab ${tab === 'orders' ? 'active' : ''}`} onClick={() => setTab('orders')}><MapPin size={14} /> {t.orders}</button>
                <button className={`nav-tab ${tab === 'ledger' ? 'active' : ''}`} onClick={() => setTab('ledger')}><Wallet size={14} /> {t.ledger}</button>
                <button className={`nav-tab ${tab === 'rfqs' ? 'active' : ''}`} onClick={() => setTab('rfqs')}><FileSpreadsheet size={14} /> {t.rfqs}</button>
                <button className={`nav-tab ${tab === 'kyc' ? 'active' : ''}`} onClick={() => setTab('kyc')}><ShieldCheck size={14} /> {t.kyc}</button>
              </>
            )}
            {(user?.role === 'supplier' || user?.role === 'driver' || user?.role === 'admin') && (
              <button className={`nav-tab ${tab === 'supplier' ? 'active' : ''}`} onClick={() => setTab('supplier')}><Truck size={14} /> {t.supplierPortal}</button>
            )}
            {(user?.role === 'warehouse_ops' || user?.role === 'admin') && (
              <button className={`nav-tab ${tab === 'warehouse' ? 'active' : ''}`} onClick={() => setTab('warehouse')}><Package size={14} /> {t.warehouseOps}</button>
            )}
            {user?.role === 'admin' && (
              <button className={`nav-tab ${tab === 'admin' ? 'active' : ''}`} onClick={() => setTab('admin')}><Building2 size={14} /> {t.adminConsole}</button>
            )}
          </div>
        </nav>
      </header>

      <main className="container">
        {tab === 'market' && (
          <>
            <section className="hero">
              <div>
                <h1>{t.heroTitle}</h1>
                <p>{t.heroDesc}</p>
                <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                  <button className="btn btn-accent" onClick={() => document.getElementById('catalog-grid')?.scrollIntoView({ behavior: 'smooth' })}>
                    {t.exploreAisles}
                  </button>
                  <button className="btn btn-outline" style={{ background: 'rgba(255,255,255,0.1)', color: '#fff', borderColor: 'rgba(255,255,255,0.3)' }} onClick={() => setAuthOpen(true)}>
                    {t.switchRole}
                  </button>
                </div>
              </div>
              <div className="hero-stats">
                <div className="hero-stat"><strong>1P + 3P</strong><span>Central Warehouse & Local Suppliers</span></div>
                <div className="hero-stat"><strong>2-Way Maps</strong><span>Delivery Dock & Pickup Bay</span></div>
                <div className="hero-stat"><strong>8 Pay Modes</strong><span>UPI, Net-30, COD, Cheque, Wallet</span></div>
                <div className="hero-stat"><strong>GST Ready</strong><span>Optional GSTIN for Small Cafés</span></div>
              </div>
            </section>

            {zeroComm && (
              <div className="promo-strip">
                <span>{t.launchBanner}</span>
                <span className="badge badge-accent">Coupons: HORECA500 · FIRST10</span>
              </div>
            )}

            <div className="pill-row">
              <button className={`chip ${catSlug === '' ? 'active' : ''}`} onClick={() => setCatSlug('')}>{t.allCategories}</button>
              {categories.map((c) => (
                <button key={c.slug} className={`chip ${catSlug === c.slug ? 'active' : ''}`} onClick={() => setCatSlug(c.slug)}>
                  {c.emoji} {lang === 'hi' ? c.name_hi : c.name_en}
                </button>
              ))}
            </div>

            <div className="filter-bar">
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button className={`chip ${only1p ? 'active' : ''}`} onClick={() => setOnly1p((v) => !v)}>{t.only1p}</button>
                <button className={`chip ${pickupOnly ? 'active' : ''}`} onClick={() => setPickupOnly((v) => !v)}><MapPin size={13} /> {t.pickupOnly}</button>
              </div>
              <select
                value={sort}
                onChange={(e) => setSort(e.target.value)}
                style={{ padding: '7px 12px', borderRadius: 10, border: '1px solid var(--line-strong)', background: '#fff', fontSize: 13 }}
              >
                <option value="featured">{t.sortFeatured}</option>
                <option value="price_asc">{t.sortPriceAsc}</option>
                <option value="price_desc">{t.sortPriceDesc}</option>
                <option value="rating">{t.sortRating}</option>
              </select>
            </div>

            <section id="catalog-grid" className="grid-catalog">
              {catalog.map((item) => {
                const o = item.buy_box_offer;
                return (
                  <article key={item.id} className="card card-interactive" style={{ display: 'flex', flexDirection: 'column' }}>
                    <div className="product-thumb">
                      <div className="badge-stack">
                        {item.has_first_party ? (
                          <span className="badge badge-brand">{t.assured1p}</span>
                        ) : <span className="badge badge-soft">Verified 3P</span>}
                        {item.is_sponsored && <span className="badge badge-accent">{t.sponsored}</span>}
                      </div>
                      <span>{item.emoji}</span>
                    </div>

                    <div style={{ fontSize: 11.5, color: 'var(--muted)', display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 4 }}>
                      <span>{item.brand}</span>
                      <span>·</span>
                      <span>HSN {item.hsn_code}</span>
                      <span>·</span>
                      <span>GST {item.gst_rate_bps / 100}%</span>
                    </div>

                    <h3 style={{ margin: '0 0 6px', fontSize: 15, lineHeight: 1.3 }}>
                      {lang === 'hi' ? item.title_hi : item.title_en}
                    </h3>
                    <div style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 10 }}>
                      {item.pack_size} · MOQ {o.moq} · {o.supplier_name}
                    </div>

                    <div style={{ marginTop: 'auto' }}>
                      <div style={{ marginBottom: 10 }}>
                        <span className="price-lg">{formatInr(o.price_paise)}</span>
                        {o.mrp_paise && o.mrp_paise > o.price_paise && <span className="price-mrp">{formatInr(o.mrp_paise)}</span>}
                      </div>
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        <button className="btn btn-primary btn-sm" style={{ flex: 1 }} onClick={() => addToCart(o.id, o.moq, 'delivery')}>
                          <ShoppingCart size={13} /> {t.addToCart}
                        </button>
                        <button className="btn btn-outline btn-sm" onClick={() => setCompareItem(item)}>
                          {item.seller_count > 1 ? `${item.seller_count} ${t.sellersLabel}` : t.details}
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </section>
          </>
        )}

        {tab === 'cart' && <CartView cart={cart} lang={lang} onReload={loadCart} onToast={showToast} onOrdersRedirect={() => setTab('orders')} />}
        {tab === 'orders' && <OrdersView lang={lang} role={user?.role || 'buyer'} />}
        {tab === 'ledger' && <LedgerView onToast={showToast} />}
        {tab === 'rfqs' && <ProcurementExtrasView onCartReload={() => loadCart()} onToast={showToast} />}
        {tab === 'kyc' && <BuyerKycView org={buyerOrg} onSaved={loadSession} onToast={showToast} />}
        {tab === 'supplier' && <SupplierAndDriverView role={user?.role || 'supplier'} onToast={showToast} />}
        {tab === 'warehouse' && <WarehouseOpsView />}
        {tab === 'admin' && <AdminConsoleView onToast={showToast} />}
      </main>

      <nav className="mobile-bar">
        <button className={tab === 'market' ? 'active' : ''} onClick={() => setTab('market')}><Store size={18} /> Shop</button>
        {user?.role === 'buyer' && <button className={tab === 'cart' ? 'active' : ''} onClick={() => setTab('cart')}><ShoppingCart size={18} /> Cart ({cart?.item_count || 0})</button>}
        <button className={tab === 'orders' ? 'active' : ''} onClick={() => setTab(user?.role === 'driver' || user?.role === 'supplier' ? 'supplier' : 'orders')}><MapPin size={18} /> Orders</button>
        <button onClick={() => setAuthOpen(true)}><User size={18} /> Role</button>
      </nav>

      {authOpen && <AuthModal demoAccounts={demoAccounts} onSuccess={loadSession} onClose={() => setAuthOpen(false)} />}
      {compareItem && <ProductCompareModal item={compareItem} lang={lang} onAddToCart={addToCart} onClose={() => setCompareItem(null)} />}
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}
