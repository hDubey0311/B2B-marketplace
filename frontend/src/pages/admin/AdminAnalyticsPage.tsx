import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, ClipboardList, DollarSign, Download, TrendingUp } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { AdminAnalytics } from '../../types/api';
import { formatMoney } from '../../lib/format';
import { ErrorState, PageHeader, RatingStars, StatCard, StatusBadge, TableSkeleton } from '../../components/ui';
import { CategoryMixBars, RevenueBarChart } from '../../components/Charts';

export function AdminAnalyticsPage() {
  const [data, setData] = useState<AdminAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get<AdminAnalytics>('/admin/analytics');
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
  if (error || !data) return <ErrorState message={error || 'Analytics unavailable.'} onRetry={load} />;

  const k = data.kpis as typeof data.kpis & {
    fulfillment_rate_pct?: number;
    paid_volume_cents?: number;
  };
  const gmvPoints = (data.gmv_series ?? []).map((p) => ({
    label: p.label || p.period || p.date || '',
    valueCents: p.gmv_cents ?? p.revenue_cents ?? 0,
    count: p.order_count,
  }));
  const mixItems = (data.category_mix ?? []).map((c) => ({
    label: c.category_name || c.name || c.slug || 'Other',
    valueCents:
      (c as unknown as { volume_cents?: number }).volume_cents ?? c.gmv_cents ?? c.revenue_cents ?? 0,
    orderCount: c.order_count,
    sharePct: c.share_pct,
  }));

  const rawRate = k.fulfillment_rate_pct ?? k.fulfillment_rate ?? 0;
  const fulfillmentPct = rawRate.toFixed(1);
  const paidCents = k.paid_volume_cents ?? k.paid_revenue_cents;

  return (
    <div>
      <PageHeader
        eyebrow="Admin Console"
        title="Platform Analytics & GMV"
        description="Executive snapshot of wholesale gross merchandise value, order fulfillment, category velocity, and top-performing suppliers."
        actions={
          <a
            href="/api/admin/export/orders.csv"
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#1F5C42] px-4 py-2 text-xs font-semibold text-[#FAF8F4] hover:bg-[#174732]"
          >
            <Download className="h-4 w-4" /> Export Orders CSV
          </a>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Gross Merch Volume"
          value={formatMoney(k.gmv_cents, true)}
          subtext={paidCents !== undefined ? `${formatMoney(paidCents, true)} settled` : undefined}
          icon={<DollarSign className="h-5 w-5" />}
          tone="herb"
        />
        <StatCard
          label="Average Order Value"
          value={formatMoney(k.aov_cents)}
          subtext="Across active & delivered POs"
          icon={<TrendingUp className="h-5 w-5" />}
          tone="terracotta"
        />
        <StatCard
          label="Total Orders"
          value={String(k.total_orders)}
          subtext={k.delivered_orders !== undefined ? `${k.delivered_orders} delivered` : undefined}
          icon={<ClipboardList className="h-5 w-5" />}
          tone="saffron"
        />
        <StatCard
          label="Fulfillment Rate"
          value={`${fulfillmentPct}%`}
          subtext={k.paid_invoices !== undefined ? `${k.paid_invoices} paid invoices` : undefined}
          icon={<CheckCircle2 className="h-5 w-5" />}
        />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="editorial-card p-5 lg:col-span-7">
          <h2 className="font-display mb-4 text-lg font-semibold text-[#1B241E]">GMV by Period</h2>
          <RevenueBarChart data={gmvPoints} barColor="#1F5C42" emptyText="No GMV periods recorded yet." />
        </section>

        <section className="editorial-card p-5 lg:col-span-5">
          <h2 className="font-display mb-4 text-lg font-semibold text-[#1B241E]">Category Mix</h2>
          <CategoryMixBars items={mixItems} />
        </section>
      </div>

      <section className="editorial-card mt-6 overflow-hidden">
        <div className="border-b border-[#E4DFD5] bg-[#FAF8F4] px-5 py-3.5">
          <h2 className="font-display text-lg font-semibold text-[#1B241E]">Top Suppliers</h2>
        </div>
        {(data.top_suppliers ?? []).length === 0 ? (
          <p className="p-6 text-center text-sm text-[#5A655D]">No supplier volume recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-sm">
              <thead className="border-b border-[#ECE7DC] text-xs font-semibold text-[#5A655D] uppercase">
                <tr>
                  <th className="px-5 py-3">Supplier</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Rating</th>
                  <th className="px-4 py-3 text-right">Orders</th>
                  <th className="px-5 py-3 text-right">GMV</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ECE7DC]">
                {data.top_suppliers.map((s, idx) => (
                  <tr key={s.supplier_id ?? s.id ?? idx} className="hover:bg-[#FAF8F4]">
                    <td className="px-5 py-3.5 font-semibold text-[#1B241E]">{s.business_name || s.name}</td>
                    <td className="px-4 py-3.5">
                      {s.verification_status ? <StatusBadge status={s.verification_status} /> : '—'}
                    </td>
                    <td className="px-4 py-3.5">
                      {!s.avg_rating || s.avg_rating === 0 ? (
                        <span className="text-xs text-[#869087]">Unrated</span>
                      ) : (
                        <RatingStars rating={s.avg_rating} />
                      )}
                    </td>
                    <td className="tabular-nums px-4 py-3.5 text-right">{s.order_count ?? 0}</td>
                    <td className="tabular-nums px-5 py-3.5 text-right font-semibold text-[#1F5C42]">
                      {formatMoney(s.gmv_cents ?? s.revenue_cents ?? 0)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
