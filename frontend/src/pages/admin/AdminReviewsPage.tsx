import { useCallback, useEffect, useState } from 'react';
import { Eye, EyeOff, ShieldCheck } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { PaginatedResponse, Review } from '../../types/api';
import { formatDate } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, RatingStars, StatusBadge, TableSkeleton } from '../../components/ui';
import { useToast } from '../../context/ToastContext';

export function AdminReviewsPage() {
  const toast = useToast();
  const [reviews, setReviews] = useState<Review[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get<Review[] | PaginatedResponse<Review>>('/admin/reviews');
      setReviews(Array.isArray(res) ? res : res.items ?? []);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const toggleHide = async (rev: Review) => {
    setBusyId(rev.id);
    const nextHidden = !rev.is_hidden;
    try {
      await api.patch(`/admin/reviews/${rev.id}/moderation`, {
        is_hidden: nextHidden,
        moderation_note: nextHidden ? 'Hidden by admin moderation.' : 'Restored by admin.',
      });
      toast.success(nextHidden ? 'Review hidden' : 'Review restored');
      await load();
    } catch (err) {
      toast.error('Moderation update failed', errorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Trust & Safety"
        title="Review Moderation"
        description="Hide abusive or off-topic verified reviews, or restore previously hidden entries."
      />

      {loading ? (
        <TableSkeleton rows={5} cols={4} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : reviews.length === 0 ? (
        <EmptyState icon={<ShieldCheck className="h-6 w-6" />} title="No reviews to moderate" description="Verified delivery reviews will appear here." />
      ) : (
        <div className="space-y-4">
          {reviews.map((rev) => {
            const hidden = Boolean(rev.is_hidden);
            return (
              <article key={rev.id} className={`editorial-card p-5 ${hidden ? 'opacity-75 bg-[#FAF8F4]' : ''}`}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="font-semibold text-[#1B241E]">
                        {rev.restaurant_name || 'Buyer'} → {rev.supplier_name || 'Supplier'}
                      </p>
                      <StatusBadge status={hidden ? 'cancelled' : 'verified'} labelOverride={hidden ? 'Hidden' : 'Visible'} />
                    </div>
                    <p className="mt-0.5 text-xs text-[#5A655D]">{formatDate(rev.created_at)}</p>
                  </div>

                  <div className="flex items-center gap-3">
                    <RatingStars rating={rev.rating} />
                    <button
                      type="button"
                      disabled={busyId === rev.id}
                      onClick={() => void toggleHide(rev)}
                      className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold ${
                        hidden
                          ? 'border-[#B5D6C1] bg-[#E3F1E8] text-[#174732]'
                          : 'border-[#E6C0BA] bg-white text-[#8F2D22] hover:bg-[#FDF6F5]'
                      }`}
                    >
                      {hidden ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
                      {hidden ? 'Restore' : 'Hide Review'}
                    </button>
                  </div>
                </div>
                <p className="mt-3 text-sm text-[#2C372F]">{rev.comment || 'No written comment.'}</p>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
