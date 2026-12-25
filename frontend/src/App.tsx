import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { CartProvider } from './context/CartContext';
import { ToastProvider } from './context/ToastContext';
import { ErrorBoundary } from './components/ErrorBoundary';
import { PublicLayout, RequireRole } from './components/Layout';

// Public pages
import { LandingPage } from './pages/public/LandingPage';
import { MarketplacePage } from './pages/public/MarketplacePage';
import { SupplierDetailPage, SuppliersPage } from './pages/public/SuppliersPage';
import { ProductDetailPage } from './pages/public/ProductDetailPage';
import { LoginPage, RegisterPage } from './pages/public/AuthPages';
import { NotFoundPage } from './pages/public/NotFoundPage';

// Restaurant & shared pages
import { CartPage } from './pages/restaurant/CartPage';
import { OrderDetailPage, OrdersPage } from './pages/restaurant/OrdersPage';
import { RfqDetailPage, RfqsPage } from './pages/restaurant/RfqsPage';
import { ParListsPage } from './pages/restaurant/ParListsPage';
import { InvoicesPage } from './pages/restaurant/InvoicesPage';
import { MessagesPage } from './pages/shared/MessagesPage';
import { NotificationsPage } from './pages/shared/NotificationsPage';

// Supplier pages
import { SupplierDashboardPage } from './pages/supplier/SupplierDashboardPage';
import { SupplierCatalogPage } from './pages/supplier/SupplierCatalogPage';
import { SupplierOrdersPage } from './pages/supplier/SupplierOrdersPage';
import { SupplierRfqsPage } from './pages/supplier/SupplierRfqsPage';
import { SupplierReviewsPage } from './pages/supplier/SupplierReviewsPage';
import { SupplierStorefrontPage } from './pages/supplier/SupplierStorefrontPage';

// Admin pages
import { AdminAnalyticsPage } from './pages/admin/AdminAnalyticsPage';
import { AdminOrganizationsPage } from './pages/admin/AdminOrganizationsPage';
import { AdminReviewsPage } from './pages/admin/AdminReviewsPage';
import { AdminSandboxPage } from './pages/admin/AdminSandboxPage';

export function App() {
  return (
    <ErrorBoundary>
      <ToastProvider>
        <AuthProvider>
          <CartProvider>
            <BrowserRouter>
              <Routes>
                {/* Public Routes */}
                <Route path="/" element={<PublicLayout><LandingPage /></PublicLayout>} />
                <Route path="/marketplace" element={<PublicLayout><MarketplacePage /></PublicLayout>} />
                <Route path="/suppliers" element={<PublicLayout><SuppliersPage /></PublicLayout>} />
                <Route path="/suppliers/:id" element={<PublicLayout><SupplierDetailPage /></PublicLayout>} />
                <Route path="/products/:id" element={<PublicLayout><ProductDetailPage /></PublicLayout>} />
                <Route path="/login" element={<PublicLayout><LoginPage /></PublicLayout>} />
                <Route path="/register" element={<PublicLayout><RegisterPage /></PublicLayout>} />

                {/* Shared Authenticated Routes */}
                <Route
                  path="/notifications"
                  element={
                    <RequireRole roles={['restaurant', 'supplier', 'admin']}>
                      <NotificationsPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="/orders/:id"
                  element={
                    <RequireRole roles={['restaurant', 'supplier', 'admin']}>
                      <OrderDetailPage />
                    </RequireRole>
                  }
                />

                {/* Restaurant Portal */}
                <Route path="/cart" element={<RequireRole roles={['restaurant']}><CartPage /></RequireRole>} />
                <Route path="/orders" element={<RequireRole roles={['restaurant']}><OrdersPage /></RequireRole>} />
                <Route path="/rfqs" element={<RequireRole roles={['restaurant']}><RfqsPage /></RequireRole>} />
                <Route path="/rfqs/:id" element={<RequireRole roles={['restaurant']}><RfqDetailPage /></RequireRole>} />
                <Route path="/par-lists" element={<RequireRole roles={['restaurant']}><ParListsPage /></RequireRole>} />
                <Route path="/invoices" element={<RequireRole roles={['restaurant']}><InvoicesPage /></RequireRole>} />
                <Route path="/messages" element={<RequireRole roles={['restaurant']}><MessagesPage /></RequireRole>} />

                {/* Supplier Portal */}
                <Route path="/supplier/dashboard" element={<RequireRole roles={['supplier']}><SupplierDashboardPage /></RequireRole>} />
                <Route path="/supplier/catalog" element={<RequireRole roles={['supplier']}><SupplierCatalogPage /></RequireRole>} />
                <Route path="/supplier/orders" element={<RequireRole roles={['supplier']}><SupplierOrdersPage /></RequireRole>} />
                <Route path="/supplier/rfqs" element={<RequireRole roles={['supplier']}><SupplierRfqsPage /></RequireRole>} />
                <Route path="/supplier/messages" element={<RequireRole roles={['supplier']}><MessagesPage /></RequireRole>} />
                <Route path="/supplier/reviews" element={<RequireRole roles={['supplier']}><SupplierReviewsPage /></RequireRole>} />
                <Route path="/supplier/storefront" element={<RequireRole roles={['supplier']}><SupplierStorefrontPage /></RequireRole>} />

                {/* Admin Portal */}
                <Route path="/admin/analytics" element={<RequireRole roles={['admin']}><AdminAnalyticsPage /></RequireRole>} />
                <Route path="/admin/organizations" element={<RequireRole roles={['admin']}><AdminOrganizationsPage /></RequireRole>} />
                <Route path="/admin/orders" element={<RequireRole roles={['admin']}><OrdersPage /></RequireRole>} />
                <Route path="/admin/reviews" element={<RequireRole roles={['admin']}><AdminReviewsPage /></RequireRole>} />
                <Route path="/admin/sandbox" element={<RequireRole roles={['admin']}><AdminSandboxPage /></RequireRole>} />

                {/* 404 */}
                <Route path="*" element={<PublicLayout><NotFoundPage /></PublicLayout>} />
              </Routes>
            </BrowserRouter>
          </CartProvider>
        </AuthProvider>
      </ToastProvider>
    </ErrorBoundary>
  );
}

export default App;
