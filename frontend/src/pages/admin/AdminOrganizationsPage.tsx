import { useCallback, useEffect, useState } from 'react';
import { api, errorMessage } from '../../lib/api';
import type { RestaurantProfile, SupplierProfile, VerificationStatus } from '../../types/api';
import { ErrorState, PageHeader, StatusBadge, TableSkeleton } from '../../components/ui';
import { useToast } from '../../context/ToastContext';

interface OrgsPayload {
  suppliers: SupplierProfile[];
  restaurants: RestaurantProfile[];
}

export function AdminOrganizationsPage() {
  const toast = useToast();
  const [tab, setTab] = useState<'suppliers' | 'restaurants'>('suppliers');
  const [data, setData] = useState<OrgsPayload>({ suppliers: [], restaurants: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get<OrgsPayload>('/admin/organizations');
      setData({ suppliers: res.suppliers ?? [], restaurants: res.restaurants ?? [] });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const updateVerification = async (
    kind: 'suppliers' | 'restaurants',
    id: number,
    status: VerificationStatus,
  ) => {
    const key = `${kind}-${id}`;
    setBusyKey(key);
    try {
      await api.patch(`/admin/${kind}/${id}/verification`, { verification_status: status });
      toast.success('Verification updated', `Status changed to ${status}.`);
      await load();
    } catch (err) {
      toast.error('Update failed', errorMessage(err));
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Admin Console"
        title="Organizations & Verification"
        description="Verify legitimate wholesale suppliers and restaurant buyers, place pending accounts under review, or suspend policy violators."
      />

      <div className="mb-5 flex gap-2">
        <button
          type="button"
          onClick={() => setTab('suppliers')}
          className={`rounded-full border px-4 py-1.5 text-xs font-semibold ${
            tab === 'suppliers' ? 'border-[#1F5C42] bg-[#1F5C42] text-white' : 'border-[#E4DFD5] bg-white text-[#5A655D]'
          }`}
        >
          Suppliers ({data.suppliers.length})
        </button>
        <button
          type="button"
          onClick={() => setTab('restaurants')}
          className={`rounded-full border px-4 py-1.5 text-xs font-semibold ${
            tab === 'restaurants' ? 'border-[#1F5C42] bg-[#1F5C42] text-white' : 'border-[#E4DFD5] bg-white text-[#5A655D]'
          }`}
        >
          Restaurants ({data.restaurants.length})
        </button>
      </div>

      {loading ? (
        <TableSkeleton rows={5} cols={5} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : tab === 'suppliers' ? (
        <div className="editorial-card overflow-x-auto">
          <table className="w-full min-w-[700px] text-left text-sm">
            <thead className="border-b border-[#E4DFD5] bg-[#FAF8F4] text-xs font-semibold text-[#5A655D] uppercase">
              <tr>
                <th className="px-4 py-3">Business</th>
                <th className="px-4 py-3">Specialty</th>
                <th className="px-4 py-3">Location</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Moderation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ECE7DC]">
              {data.suppliers.map((s) => (
                <tr key={s.id} className="hover:bg-[#FAF8F4]">
                  <td className="px-4 py-3.5 font-semibold text-[#1B241E]">{s.business_name}</td>
                  <td className="px-4 py-3.5 text-xs text-[#5A655D]">{s.specialty}</td>
                  <td className="px-4 py-3.5 text-xs text-[#5A655D]">{s.city}, {s.state}</td>
                  <td className="px-4 py-3.5"><StatusBadge status={s.verification_status} /></td>
                  <td className="px-4 py-3.5 text-right">
                    <div className="inline-flex gap-1.5">
                      {(['verified', 'pending', 'suspended'] as VerificationStatus[]).map((st) => (
                        <button
                          key={st}
                          type="button"
                          disabled={busyKey === `suppliers-${s.id}` || s.verification_status === st}
                          onClick={() => void updateVerification('suppliers', s.id, st)}
                          className={`rounded-lg border px-2.5 py-1 text-xs font-medium capitalize transition disabled:opacity-40 ${
                            st === 'verified'
                              ? 'border-[#B5D6C1] bg-[#E3F1E8] text-[#174732]'
                              : st === 'suspended'
                                ? 'border-[#E6C0BA] bg-[#FDF6F5] text-[#8F2D22]'
                                : 'border-[#E4DFD5] bg-white text-[#5A655D]'
                          }`}
                        >
                          {st === 'verified' ? 'Verify' : st === 'suspended' ? 'Suspend' : 'Pending'}
                        </button>
                      ))}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="editorial-card overflow-x-auto">
          <table className="w-full min-w-[700px] text-left text-sm">
            <thead className="border-b border-[#E4DFD5] bg-[#FAF8F4] text-xs font-semibold text-[#5A655D] uppercase">
              <tr>
                <th className="px-4 py-3">Restaurant</th>
                <th className="px-4 py-3">Cuisine</th>
                <th className="px-4 py-3">Location</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Moderation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ECE7DC]">
              {data.restaurants.map((r) => (
                <tr key={r.id} className="hover:bg-[#FAF8F4]">
                  <td className="px-4 py-3.5 font-semibold text-[#1B241E]">{r.business_name}</td>
                  <td className="px-4 py-3.5 text-xs text-[#5A655D]">{r.cuisine_type}</td>
                  <td className="px-4 py-3.5 text-xs text-[#5A655D]">{r.city}, {r.state}</td>
                  <td className="px-4 py-3.5"><StatusBadge status={r.verification_status} /></td>
                  <td className="px-4 py-3.5 text-right">
                    <div className="inline-flex gap-1.5">
                      {(['verified', 'pending', 'suspended'] as VerificationStatus[]).map((st) => (
                        <button
                          key={st}
                          type="button"
                          disabled={busyKey === `restaurants-${r.id}` || r.verification_status === st}
                          onClick={() => void updateVerification('restaurants', r.id, st)}
                          className={`rounded-lg border px-2.5 py-1 text-xs font-medium capitalize transition disabled:opacity-40 ${
                            st === 'verified'
                              ? 'border-[#B5D6C1] bg-[#E3F1E8] text-[#174732]'
                              : st === 'suspended'
                                ? 'border-[#E6C0BA] bg-[#FDF6F5] text-[#8F2D22]'
                                : 'border-[#E4DFD5] bg-white text-[#5A655D]'
                          }`}
                        >
                          {st === 'verified' ? 'Verify' : st === 'suspended' ? 'Suspend' : 'Pending'}
                        </button>
                      ))}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
