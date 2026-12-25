import { useEffect, useState, type ReactNode } from 'react';
import { Link, NavLink, Navigate, useLocation, useNavigate } from 'react-router-dom';
import {
  Bell,
  ClipboardList,
  FileText,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Mail,
  Menu,
  MessageSquare,
  Package,
  Receipt,
  ShieldAlert,
  ShieldCheck,
  ShoppingCart,
  Star,
  Store,
  Users,
  Webhook,
  X,
  BarChart3,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { useToast } from '../context/ToastContext';
import type { UserRole } from '../types/api';

function BrandMark() {
  return (
    <Link to="/" className="inline-flex shrink-0 items-center gap-2.5 group">
      <img src="/favicon.svg" alt="" className="h-8 w-8 rounded-lg shadow-sm" />
      <div className="leading-none">
        <span className="font-display text-xl font-semibold tracking-tight text-[#1B241E] group-hover:text-[#1F5C42] transition">
          PantryBridge
        </span>
      </div>
    </Link>
  );
}

function roleHome(role?: UserRole): string {
  if (role === 'supplier') return '/supplier/dashboard';
  if (role === 'admin') return '/admin/analytics';
  return '/orders';
}

export function TopNav() {
  const { user, logout } = useAuth();
  const { itemCount } = useCart();
  const toast = useToast();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    toast.info('Signed out', 'See you before the next prep.');
    navigate('/');
    setMobileOpen(false);
  };

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `rounded-lg px-3 py-1.5 text-sm font-medium transition ${
      isActive ? 'bg-[#E8F1EC] text-[#1F5C42]' : 'text-[#5A655D] hover:bg-[#F2EFE8] hover:text-[#1B241E]'
    }`;

  return (
    <header className="sticky top-0 z-40 border-b border-[#E4DFD5] bg-[#FAF8F4]/95 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-6">
          <BrandMark />
          <nav aria-label="Primary navigation" className="hidden items-center gap-1 md:flex">
            <NavLink to="/marketplace" className={navLinkClass}>
              Marketplace
            </NavLink>
            <NavLink to="/suppliers" className={navLinkClass}>
              Suppliers
            </NavLink>
            {user && (
              <NavLink to={roleHome(user.role)} className={navLinkClass}>
                {user.role === 'restaurant'
                  ? 'Buyer Portal'
                  : user.role === 'supplier'
                    ? 'Supplier Portal'
                    : 'Admin Console'}
              </NavLink>
            )}
          </nav>
        </div>

        <div className="flex items-center gap-2 sm:gap-2.5">
          {user ? (
            <>
              <Link
                to="/notifications"
                aria-label="Notifications"
                className="relative inline-flex min-h-[40px] min-w-[40px] items-center justify-center rounded-xl p-2 text-[#5A655D] transition hover:bg-[#F2EFE8] hover:text-[#1B241E]"
              >
                <Bell className="h-5 w-5" />
                {(user.unread_notifications ?? 0) > 0 && (
                  <span className="tabular-nums absolute top-1 right-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#C45A2C] px-1 text-[10px] font-bold text-white">
                    {user.unread_notifications! > 9 ? '9+' : user.unread_notifications}
                  </span>
                )}
              </Link>

              {user.role === 'restaurant' && (
                <Link
                  to="/cart"
                  aria-label={`Shopping cart with ${itemCount} items`}
                  className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-[#1F5C42] px-3 py-2 text-sm font-semibold text-[#FAF8F4] transition hover:bg-[#174732] active:scale-[0.98] motion-reduce:active:scale-100"
                >
                  <ShoppingCart className="h-4 w-4" />
                  <span className="hidden sm:inline">Cart</span>
                  <span className="tabular-nums rounded-full bg-[#FAF8F4]/20 px-1.5 py-0.5 text-xs leading-none">
                    {itemCount}
                  </span>
                </Link>
              )}

              <div className="hidden items-center gap-2 border-l border-[#E4DFD5] pl-3 sm:flex">
                <div className="text-right leading-tight">
                  <p className="max-w-[140px] truncate text-xs font-semibold text-[#1B241E]">
                    {user.restaurant?.business_name || user.supplier?.business_name || user.full_name}
                  </p>
                  <p className="text-[11px] capitalize text-[#5A655D]">{user.role}</p>
                </div>
                <button
                  type="button"
                  onClick={handleLogout}
                  title="Sign out"
                  aria-label="Sign out"
                  className="inline-flex min-h-[40px] min-w-[40px] items-center justify-center rounded-xl border border-[#E4DFD5] bg-white p-2 text-[#5A655D] transition hover:border-[#C45A2C] hover:text-[#C45A2C]"
                >
                  <LogOut className="h-4 w-4" />
                </button>
              </div>
            </>
          ) : (
            <div className="hidden items-center gap-2 sm:flex">
              <Link
                to="/login"
                className="rounded-xl px-3.5 py-2 text-sm font-medium text-[#1B241E] transition hover:bg-[#F2EFE8]"
              >
                Sign in
              </Link>
              <Link
                to="/register"
                className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4] transition hover:bg-[#174732] active:scale-[0.98] motion-reduce:active:scale-100"
              >
                Get started
              </Link>
            </div>
          )}

          <button
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            aria-label="Toggle menu"
            aria-expanded={mobileOpen}
            className="inline-flex min-h-[40px] min-w-[40px] items-center justify-center rounded-xl border border-[#E4DFD5] bg-white p-2 text-[#1B241E] md:hidden"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="animate-fade-in border-t border-[#E4DFD5] bg-[#FAF8F4] px-4 py-4 md:hidden">
          <div className="flex flex-col gap-1.5">
            <Link to="/marketplace" onClick={() => setMobileOpen(false)} className="rounded-xl px-3 py-2 text-sm font-medium text-[#1B241E] hover:bg-[#F2EFE8]">
              Marketplace
            </Link>
            <Link to="/suppliers" onClick={() => setMobileOpen(false)} className="rounded-xl px-3 py-2 text-sm font-medium text-[#1B241E] hover:bg-[#F2EFE8]">
              Suppliers
            </Link>
            {user ? (
              <>
                <Link to={roleHome(user.role)} onClick={() => setMobileOpen(false)} className="rounded-xl bg-[#E8F1EC] px-3 py-2 text-sm font-semibold text-[#1F5C42]">
                  Open {user.role} portal
                </Link>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="mt-2 flex items-center gap-2 rounded-xl border border-[#E4DFD5] bg-white px-3 py-2 text-left text-sm font-medium text-[#B33A2B]"
                >
                  <LogOut className="h-4 w-4" /> Sign out ({user.email})
                </button>
              </>
            ) : (
              <div className="mt-2 grid grid-cols-2 gap-2">
                <Link to="/login" onClick={() => setMobileOpen(false)} className="rounded-xl border border-[#E4DFD5] bg-white px-3 py-2 text-center text-sm font-medium text-[#1B241E]">
                  Sign in
                </Link>
                <Link to="/register" onClick={() => setMobileOpen(false)} className="rounded-xl bg-[#1F5C42] px-3 py-2 text-center text-sm font-semibold text-[#FAF8F4] active:scale-[0.98] motion-reduce:active:scale-100">
                  Join now
                </Link>
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
}

export function Footer() {
  return (
    <footer className="mt-auto border-t border-[#E4DFD5] bg-[#F2EFE8]">
      <div className="mx-auto flex max-w-7xl flex-col gap-6 px-4 py-10 sm:px-6 md:flex-row md:items-center md:justify-between lg:px-8">
        <div>
          <BrandMark />
          <p className="mt-2 max-w-md text-xs leading-relaxed text-[#5A655D]">
            Farm-to-pass wholesale, without the clipboard. Connecting independent kitchens with verified growers,
            fishmongers, bakers, and artisan purveyors.
          </p>
        </div>
        <div className="flex flex-wrap gap-6 text-xs font-medium text-[#5A655D]">
          <Link to="/marketplace" className="hover:text-[#1F5C42]">Browse Catalog</Link>
          <Link to="/suppliers" className="hover:text-[#1F5C42]">Supplier Directory</Link>
          <Link to="/register?role=restaurant" className="hover:text-[#1F5C42]">For Restaurants</Link>
          <Link to="/register?role=supplier" className="hover:text-[#1F5C42]">For Suppliers</Link>
        </div>
      </div>
    </footer>
  );
}

export function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-[#FAF8F4]">
      <TopNav />
      <main className="flex-1">{children}</main>
      <Footer />
    </div>
  );
}

interface SidebarLink {
  to: string;
  label: string;
  icon: ReactNode;
  badge?: number;
}

export function PortalLayout({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const { itemCount } = useCart();
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setDrawerOpen(false);
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [drawerOpen]);

  const restaurantLinks: SidebarLink[] = [
    { to: '/marketplace', label: 'Browse Catalog', icon: <Store className="h-4 w-4" /> },
    { to: '/cart', label: 'Smart Cart', icon: <ShoppingCart className="h-4 w-4" />, badge: itemCount },
    { to: '/orders', label: 'Purchase Orders', icon: <ClipboardList className="h-4 w-4" /> },
    { to: '/rfqs', label: 'Quote Requests (RFQ)', icon: <FileText className="h-4 w-4" /> },
    { to: '/par-lists', label: 'Par Lists', icon: <ListChecks className="h-4 w-4" /> },
    { to: '/invoices', label: 'Invoices & Payments', icon: <Receipt className="h-4 w-4" /> },
    { to: '/messages', label: 'Messages', icon: <MessageSquare className="h-4 w-4" />, badge: user?.unread_messages },
    { to: '/notifications', label: 'Notifications', icon: <Bell className="h-4 w-4" />, badge: user?.unread_notifications },
  ];

  const supplierLinks: SidebarLink[] = [
    { to: '/supplier/dashboard', label: 'Dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
    { to: '/supplier/catalog', label: 'Catalog & Tiers', icon: <Package className="h-4 w-4" /> },
    { to: '/supplier/orders', label: 'Fulfillment Queue', icon: <ClipboardList className="h-4 w-4" /> },
    { to: '/supplier/rfqs', label: 'RFQ Inbox', icon: <FileText className="h-4 w-4" /> },
    { to: '/supplier/messages', label: 'Messages', icon: <MessageSquare className="h-4 w-4" />, badge: user?.unread_messages },
    { to: '/supplier/reviews', label: 'Reviews & Replies', icon: <Star className="h-4 w-4" /> },
    { to: '/supplier/storefront', label: 'Storefront Profile', icon: <Store className="h-4 w-4" /> },
    { to: '/notifications', label: 'Notifications', icon: <Bell className="h-4 w-4" />, badge: user?.unread_notifications },
  ];

  const adminLinks: SidebarLink[] = [
    { to: '/admin/analytics', label: 'Analytics & GMV', icon: <BarChart3 className="h-4 w-4" /> },
    { to: '/admin/organizations', label: 'Organizations', icon: <Users className="h-4 w-4" /> },
    { to: '/admin/orders', label: 'Platform Orders', icon: <ClipboardList className="h-4 w-4" /> },
    { to: '/admin/reviews', label: 'Review Moderation', icon: <ShieldCheck className="h-4 w-4" /> },
    { to: '/admin/sandbox', label: 'Outbox & Webhooks', icon: <Webhook className="h-4 w-4" /> },
    { to: '/notifications', label: 'Notifications', icon: <Bell className="h-4 w-4" />, badge: user?.unread_notifications },
  ];

  const links =
    user?.role === 'supplier' ? supplierLinks : user?.role === 'admin' ? adminLinks : restaurantLinks;

  const portalLabel =
    user?.role === 'supplier'
      ? 'Supplier Workbench'
      : user?.role === 'admin'
        ? 'Platform Oversight'
        : 'Kitchen Buyer Portal';

  const navContent = (
    <div className="flex h-full flex-col">
      <div className="mb-4 px-3">
        <p className="text-[11px] font-semibold tracking-[0.14em] text-[#C45A2C] uppercase">{portalLabel}</p>
        <p className="mt-1 truncate text-sm font-semibold text-[#1B241E]">
          {user?.restaurant?.business_name || user?.supplier?.business_name || user?.full_name || 'Account'}
        </p>
      </div>
      <nav aria-label="Portal navigation" className="flex-1 space-y-1">
        {links.map((link) => (
          <NavLink
            key={link.to}
            to={link.to}
            onClick={() => setDrawerOpen(false)}
            className={({ isActive }) =>
              `flex items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                isActive
                  ? 'bg-[#1F5C42] text-[#FAF8F4] shadow-sm'
                  : 'text-[#4B564E] hover:bg-[#ECE7DC] hover:text-[#1B241E]'
              }`
            }
          >
            {({ isActive }) => (
              <>
                <span className="inline-flex min-w-0 items-center gap-2.5 truncate">
                  {link.icon}
                  <span className="truncate">{link.label}</span>
                </span>
                {typeof link.badge === 'number' && link.badge > 0 && (
                  <span
                    className={`tabular-nums rounded-full px-1.5 py-0.5 text-[11px] font-semibold leading-none ${
                      isActive ? 'bg-[#FAF8F4]/25 text-white' : 'bg-[#C45A2C] text-white'
                    }`}
                  >
                    {link.badge}
                  </span>
                )}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      {user?.role === 'admin' && (
        <div className="mt-6 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] p-3 text-xs text-[#5A655D]">
          <p className="flex items-center gap-1.5 font-semibold text-[#1B241E]">
            <Mail className="h-3.5 w-3.5 text-[#1F5C42]" /> Sandbox Active
          </p>
          <p className="mt-1 leading-relaxed">Inspect captured emails & HMAC webhook deliveries safely.</p>
        </div>
      )}
    </div>
  );

  return (
    <div className="flex min-h-screen flex-col bg-[#FAF8F4]">
      <TopNav />
      <div className="mx-auto flex w-full max-w-7xl flex-1 gap-6 px-4 py-6 sm:px-6 lg:px-8">
        {/* Desktop Sidebar */}
        <aside className="hidden w-60 shrink-0 lg:block">
          <div className="sticky top-22 rounded-2xl border border-[#E4DFD5] bg-[#FFFFFF] p-3.5 shadow-[0_1px_2px_rgba(27,36,30,0.03)]">
            {navContent}
          </div>
        </aside>

        {/* Mobile Drawer Trigger */}
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="mb-4 flex items-center justify-between lg:hidden">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="inline-flex items-center gap-2 rounded-xl border border-[#E4DFD5] bg-white px-3.5 py-2 text-sm font-medium text-[#1B241E] shadow-xs"
            >
              <Menu className="h-4 w-4 text-[#1F5C42]" />
              {portalLabel}
            </button>
          </div>
          <main className="min-w-0 flex-1">{children}</main>
        </div>
      </div>

      {/* Mobile Drawer Overlay */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Portal menu">
          <div className="fixed inset-0 bg-[#1B241E]/40" onClick={() => setDrawerOpen(false)} />
          <div className="animate-fade-in relative z-10 flex h-full w-72 max-w-[85vw] flex-col bg-[#FFFFFF] p-4 shadow-2xl">
            <div className="mb-4 flex items-center justify-between border-b border-[#E4DFD5] pb-3">
              <BrandMark />
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                aria-label="Close portal menu"
                className="rounded-lg p-1.5 text-[#5A655D] hover:bg-[#F2EFE8]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {navContent}
          </div>
        </div>
      )}
    </div>
  );
}

export function RequireRole({
  roles,
  children,
}: {
  roles: UserRole[];
  children: ReactNode;
}) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <PublicLayout>
        <div className="mx-auto flex max-w-7xl items-center justify-center px-6 py-24">
          <div className="flex flex-col items-center gap-3 text-sm text-[#5A655D]">
            <span className="h-8 w-8 animate-spin rounded-full border-3 border-[#E4DFD5] border-t-[#1F5C42]" />
            <span>Loading workspace…</span>
          </div>
        </div>
      </PublicLayout>
    );
  }

  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }

  if (!roles.includes(user.role)) {
    return (
      <PublicLayout>
        <div className="mx-auto max-w-xl px-6 py-20 text-center">
          <div className="editorial-card p-8">
            <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#F9EDE6] text-[#C45A2C]">
              <ShieldAlert className="h-6 w-6" />
            </div>
            <p className="text-xs font-semibold tracking-[0.14em] text-[#C45A2C] uppercase">403 Forbidden</p>
            <h1 className="font-display mt-2 text-2xl font-semibold text-[#1B241E]">Access restricted</h1>
            <p className="mt-2 text-sm text-[#5A655D]">
              This workspace requires a{' '}
              <strong className="text-[#1B241E]">{roles.join(' or ')}</strong> account. You are signed in as{' '}
              <strong className="text-[#1B241E]">{user.role}</strong>.
            </p>
            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <Link
                to={roleHome(user.role)}
                className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
              >
                Go to my portal
              </Link>
              <Link
                to="/marketplace"
                className="rounded-xl border border-[#E4DFD5] bg-white px-4 py-2 text-sm font-medium text-[#1B241E] hover:bg-[#F2EFE8]"
              >
                Browse marketplace
              </Link>
            </div>
          </div>
        </div>
      </PublicLayout>
    );
  }

  return <PortalLayout>{children}</PortalLayout>;
}
