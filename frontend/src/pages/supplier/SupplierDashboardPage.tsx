import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, ArrowRight, ClipboardList, DollarSign, Star } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { SupplierDashboard } from '../../types/api';
import { formatDate, formatMoney } from '../../lib/format';
import { ErrorState, PageHeader, StatCard, StatusBadge, TableSkeleton } from '../../components/ui';
import { RevenueBarChart } from '../../components/Charts';

export function SupplierDashboardPage() {
  const [data, setData] = useState<SupplierDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get<SupplierDashboard>('/suppliers/me/dashboard');
      setData(res);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) return <TableSkeleton rows={6} cols={4} />;
  if (error || !data) return <ErrorState message={error || 'Dashboard unavailable.'} onRetry={load} />;

  const kpis = data.kpis;
  const supMeta = (data as unknown as { supplier?: { avg_rating?: number; review_count?: number } }).supplier;
  const avgRating = supMeta?.avg_rating ?? kpis.avg_rating ?? 0;
  const reviewCount = supMeta?.review_count ?? kpis.review_count ?? 0;
  const chartData = (data.revenue_series ?? []).map((p) => ({
    label: p.label || p.period || p.date || '',
    valueCents: p.revenue_cents ?? 0,
    count: p.order_count,
  }));

  return (
    <div>
      <PageHeader
        eyebrow="Supplier Workbench"
        title="Overview & Daily Fulfillment"
        description="Track live purchase order demand, bulk revenue, low-stock alerts, and open restaurant quote requests."
        actions={
          <Link
            to="/supplier/catalog"
            className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-[#FAF8F4] hover:bg-[#174732]"
          >
            Manage Catalog
          </Link>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Wholesale Revenue"
          value={formatMoney(kpis.revenue_cents, true)}
          subtext={kpis.paid_revenue_cents !== undefined ? `${formatMoney(kpis.paid_revenue_cents, true)} settled` : undefined}
          icon={<DollarSign className="h-5 w-5" />}
          tone="herb"
        />
        <StatCard
          label="Active POs"
          value={String(kpis.active_orders)}
          subtext={kpis.pending_orders !== undefined ? `${kpis.pending_orders} awaiting confirmation` : undefined}
          icon={<ClipboardList className="h-5 w-5" />}
          tone="terracotta"
        />
        <StatCard
          label="Low Stock Alerts"
          value={String(kpis.low_stock_count)}
          subtext={kpis.active_products !== undefined ? `${kpis.active_products} active SKUs` : undefined}
          icon={<AlertTriangle className="h-5 w-5" />}
          tone="saffron"
        />
        <StatCard
          label="Kitchen Rating"
          value={reviewCount > 0 ? `${avgRating.toFixed(1)} / 5` : 'New'}
          subtext={`${reviewCount} verified review${reviewCount === 1 ? '' : 's'}`}
          icon={<Star className="h-5 w-5" />}
        />
      </div>

      {/* Revenue Chart + Open RFQs */}
      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="editorial-card p-5 lg:col-span-8">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-display text-lg font-semibold text-[#1B241E]">Revenue Trend</h2>
            <span className="text-xs text-[#5A655D]">Non-cancelled POs</span>
          </div>
          <RevenueBarChart data={chartData} barColor="#1F5C42" emptyText="Revenue bars will populate as orders arrive." />
        </section>

        <section className="editorial-card p-5 lg:col-span-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-display text-lg font-semibold text-[#1B241E]">Open RFQs</h2>
            <Link to="/supplier/rfqs" className="text-xs font-semibold text-[#1F5C42] hover:underline">
              View all
            </Link>
          </div>
          {(data.open_rfqs ?? []).length === 0 ? (
            <div className="py-8 text-center">
              <p className="font-display tabular-nums text-3xl font-semibold text-[#1F5C42]">
                {kpis.open_rfqs ?? 0}
              </p>
              <p className="mt-1 text-xs text-[#5A655D]">open quote request{(kpis.open_rfqs ?? 0) === 1 ? '' : 's'} ready to bid</p>
              {(kpis.open_rfqs ?? 0) > 0 && (
                <Link
                  to="/supplier/rfqs"
                  className="mt-4 inline-flex items-center gap-1 rounded-xl bg-[#E8F1EC] px-3.5 py-2 text-xs font-semibold text-[#1F5C42] hover:bg-[#D5E6DC]"
                >
                  Open RFQ Inbox <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              )}
            </div>
          ) : (
            <ul className="divide-y divide-[#ECE7DC]">
              {data.open_rfqs.slice(0, 4).map((rfq) => (
                <li key={rfq.id} className="py-3">
                  <Link to="/supplier/rfqs" className="block hover:text-[#1F5C42]">
                    <p className="truncate text-sm font-semibold text-[#1B241E]">{rfq.title}</p>
                    <p className="mt-0.5 text-xs text-[#5A655D]">
                      {rfq.restaurant_name || 'Kitchen'} · Due {formatDate(rfq.needed_by_date)}
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* Recent Orders + Low Stock */}
      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="editorial-card overflow-hidden lg:col-span-8">
          <div className="flex items-center justify-between border-b border-[#E4DFD5] bg-[#FAF8F4] px-5 py-3.5">
            <h2 className="font-display text-lg font-semibold text-[#1B241E]">Recent Orders</h2>
            <Link to="/supplier/orders" className="inline-flex items-center gap-1 text-xs font-semibold text-[#1F5C42]">
              Queue <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {(data.recent_orders ?? []).length === 0 ? (
            <p className="p-6 text-center text-sm text-[#5A655D]">No orders yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <tbody className="divide-y divide-[#ECE7DC]">
                  {data.recent_orders.slice(0, 6).map((po) => {
                    const buyerName =
                      (po as unknown as { restaurant_name?: string }).restaurant_name || po.restaurant_snapshot_name;
                    return (
                      <tr key={po.id} className="hover:bg-[#FAF8F4]">
                        <td className="whitespace-nowrap px-3 py-2.5 pl-5">
                          <Link to={`/orders/${po.id}`} className="tabular-nums whitespace-nowrap font-semibold text-[#1F5C42] hover:underline">
                            {po.po_number}
                          </Link>
                        </td>
                        <td className="max-w-[140px] truncate px-3 py-2.5 text-[#1B241E]" title={buyerName}>{buyerName}</td>
                        <td className="whitespace-nowrap px-3 py-2.5"><StatusBadge status={po.status} /></td>
                        <td className="tabular-nums whitespace-nowrap px-3 py-2.5 pr-5 text-right font-semibold">{formatMoney(po.total_cents)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="editorial-card overflow-hidden lg:col-span-4">
          <div className="flex items-center justify-between border-b border-[#E4DFD5] bg-[#FAF8F4] px-5 py-3.5">
            <h2 className="font-display text-lg font-semibold text-[#1B241E]">Low Stock Watch</h2>
            <Link to="/supplier/catalog" className="text-xs font-semibold text-[#C45A2C] hover:underline">
              Restock
            </Link>
          </div>
          {(data.low_stock_products ?? []).length === 0 ? (
            <p className="p-6 text-center text-sm text-[#5A655D]">All active products are well stocked.</p>
          ) : (
            <ul className="divide-y divide-[#ECE7DC]">
              {data.low_stock_products.slice(0, 6).map((p) => (
                <li key={p.id} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                  <div className="min-w-0">
                    <p className="truncate font-medium text-[#1B241E]">{p.name}</p>
                    <p className="tabular-nums text-xs text-[#5A655D]">{p.sku}</p>
                  </div>
                  <span className="tabular-nums shrink-0 rounded-full bg-[#FAF2DB] px-2.5 py-0.5 text-xs font-semibold text-[#876207]">
                    {p.stock_qty} {p.unit}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
