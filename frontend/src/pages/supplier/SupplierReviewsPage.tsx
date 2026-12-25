import { useCallback, useEffect, useState } from 'react';
import { Star } from 'lucide-react';
import { api, errorMessage } from '../../lib/api';
import type { Review, SupplierDetailResponse } from '../../types/api';
import { formatDate } from '../../lib/format';
import { EmptyState, ErrorState, PageHeader, RatingStars, TableSkeleton } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';

export function SupplierReviewsPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [reviews, setReviews] = useState<Review[]>([]);
  const [avgRating, setAvgRating] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [draftReplies, setDraftReplies] = useState<Record<number, string>>({});
  const [sendingId, setSendingId] = useState<number | null>(null);

  const load = useCallback(async () => {
    const supplierId = user?.supplier?.id;
    if (!supplierId) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.get<SupplierDetailResponse>(`/suppliers/${supplierId}`);
      setReviews(res.reviews ?? []);
      setAvgRating(res.supplier?.avg_rating ?? 0);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [user?.supplier?.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleReply = async (rev: Review) => {
    const text = (draftReplies[rev.id] || '').trim();
    if (!text) return;
    setSendingId(rev.id);
    try {
      await api.post(`/reviews/${rev.id}/reply`, { reply: text });
      toast.success('Official reply posted');
      await load();
    } catch (err) {
      toast.error('Could not post reply', errorMessage(err));
    } finally {
      setSendingId(null);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Reputation"
        title="Verified Kitchen Reviews"
        description="Read feedback tied to delivered purchase orders and publish a single official supplier response."
        actions={
          reviews.length > 0 && (
            <div className="rounded-xl border border-[#E4DFD5] bg-white px-4 py-2">
              <RatingStars rating={avgRating} count={reviews.length} size="md" />
            </div>
          )
        }
      />

      {loading ? (
        <TableSkeleton rows={4} cols={3} />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : reviews.length === 0 ? (
        <EmptyState
          icon={<Star className="h-6 w-6" />}
          title="No reviews yet"
          description="Restaurants can leave a verified review after confirming delivery on a purchase order."
        />
      ) : (
        <div className="space-y-4">
          {reviews.map((rev) => (
            <article key={rev.id} className="editorial-card p-5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="font-semibold text-[#1B241E]">{rev.restaurant_name || 'Verified Buyer'}</p>
                  <p className="text-xs text-[#5A655D]">
                    {rev.po_number ? `${rev.po_number} · ` : ''}
                    {formatDate(rev.created_at)}
                  </p>
                </div>
                <RatingStars rating={rev.rating} size="md" />
              </div>
              <p className="mt-3 text-sm leading-relaxed text-[#2C372F]">{rev.comment || 'No written comment.'}</p>

              {rev.supplier_reply ? (
                <div className="mt-4 rounded-xl border border-[#E4DFD5] bg-[#FAF8F4] p-3.5 text-xs">
                  <p className="font-semibold text-[#1F5C42]">Your official reply</p>
                  <p className="mt-1 leading-relaxed text-[#5A655D]">{rev.supplier_reply}</p>
                </div>
              ) : (
                <div className="mt-4 flex flex-col gap-2 sm:flex-row">
                  <input
                    value={draftReplies[rev.id] || ''}
                    onChange={(e) => setDraftReplies((prev) => ({ ...prev, [rev.id]: e.target.value }))}
                    placeholder="Write a single official reply…"
                    aria-label="Reply to review"
                    className="flex-1 rounded-xl border border-[#DDD6C7] bg-[#FAF8F4] px-3.5 py-2 text-sm focus:border-[#1F5C42] focus:bg-white focus:outline-none"
                  />
                  <button
                    type="button"
                    disabled={sendingId === rev.id || !(draftReplies[rev.id] || '').trim()}
                    onClick={() => void handleReply(rev)}
                    className="rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-semibold text-white hover:bg-[#174732] disabled:opacity-45"
                  >
                    {sendingId === rev.id ? 'Posting…' : 'Post Reply'}
                  </button>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
