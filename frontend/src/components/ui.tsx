import type { ReactNode } from 'react';
import { AlertTriangle, ChevronLeft, ChevronRight, Star } from 'lucide-react';
import { statusBadgeStyle } from '../lib/format';

export function StatusBadge({ status, labelOverride }: { status: string; labelOverride?: string }) {
  const s = statusBadgeStyle(status);
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${s.bg} ${s.text} ${s.border}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} aria-hidden="true" />
      {labelOverride ?? s.label}
    </span>
  );
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-4 border-b border-[#E4DFD5] pb-5 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && (
          <p className="mb-1 text-xs font-semibold tracking-[0.14em] text-[#C45A2C] uppercase">{eyebrow}</p>
        )}
        <h1 className="font-display text-2xl font-semibold tracking-tight text-[#1B241E] sm:text-3xl">{title}</h1>
        {description && <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-[#5A655D]">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
}

export function StatCard({
  label,
  value,
  subtext,
  icon,
  tone = 'default',
}: {
  label: string;
  value: string;
  subtext?: string;
  icon?: ReactNode;
  tone?: 'default' | 'herb' | 'terracotta' | 'saffron';
}) {
  const iconBg =
    tone === 'herb'
      ? 'bg-[#E8F1EC] text-[#1F5C42]'
      : tone === 'terracotta'
        ? 'bg-[#F9EDE6] text-[#C45A2C]'
        : tone === 'saffron'
          ? 'bg-[#FAF2DB] text-[#B8860B]'
          : 'bg-[#F2EFE8] text-[#1B241E]';

  return (
    <div className="editorial-card flex h-full flex-col p-5">
      <div className="flex min-h-[2.25rem] items-start justify-between gap-2">
        <p className="min-w-0 text-[11px] font-semibold tracking-[0.04em] text-[#5A655D] uppercase">{label}</p>
        {icon && <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${iconBg}`}>{icon}</div>}
      </div>
      <div className="mt-3">
        <p className="font-display tabular-nums text-2xl leading-none font-semibold text-[#1B241E] sm:text-[1.75rem]">
          {value}
        </p>
        {subtext && <p className="mt-1.5 text-xs text-[#5A655D]">{subtext}</p>}
      </div>
    </div>
  );
}

export function RatingStars({
  rating,
  count,
  size = 'sm',
}: {
  rating: number;
  count?: number;
  size?: 'sm' | 'md';
}) {
  const starSize = size === 'md' ? 'h-4 w-4' : 'h-3.5 w-3.5';
  const rounded = Math.round(rating);
  return (
    <span className="inline-flex items-center gap-1" aria-label={`${rating.toFixed(1)} out of 5 stars`}>
      <span className="inline-flex items-center gap-0.5 text-[#B8860B]">
        {[1, 2, 3, 4, 5].map((i) => (
          <Star key={i} className={starSize} fill={i <= rounded ? 'currentColor' : 'none'} />
        ))}
      </span>
      <span className="tabular-nums text-xs font-semibold text-[#1B241E]">{rating.toFixed(1)}</span>
      {typeof count === 'number' && <span className="tabular-nums text-xs text-[#5A655D]">({count})</span>}
    </span>
  );
}

export function ProgressBar({
  value,
  max,
  tone = 'herb',
  label,
}: {
  value: number;
  max: number;
  tone?: 'herb' | 'terracotta' | 'saffron';
  label?: string;
}) {
  const pct = max > 0 ? Math.min(100, Math.max(0, Math.round((value / max) * 100))) : 100;
  const barColor =
    tone === 'terracotta' ? 'bg-[#C45A2C]' : tone === 'saffron' ? 'bg-[#B8860B]' : 'bg-[#1F5C42]';
  return (
    <div
      className="h-2 w-full overflow-hidden rounded-full bg-[#ECE7DC]"
      role="progressbar"
      aria-valuenow={pct}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label}
    >
      <div className={`h-full rounded-full transition-all duration-500 ease-out ${barColor}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="editorial-card flex flex-col items-center justify-center px-6 py-14 text-center">
      {icon && (
        <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#F2EFE8] text-[#1F5C42]">
          {icon}
        </div>
      )}
      <h3 className="font-display text-lg font-semibold text-[#1B241E]">{title}</h3>
      <p className="mt-1.5 max-w-md text-sm leading-relaxed text-[#5A655D]">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title = 'Could not load data',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center rounded-2xl border border-[#E6C0BA] bg-[#FDF6F5] px-6 py-12 text-center"
    >
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-[#F7E8E6] text-[#B33A2B]">
        <AlertTriangle className="h-5 w-5" />
      </div>
      <h3 className="font-display text-lg font-semibold text-[#1B241E]">{title}</h3>
      <p className="mt-1 max-w-md text-sm text-[#6B4A45]">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-5 rounded-xl bg-[#1F5C42] px-4 py-2 text-sm font-medium text-[#FAF8F4] transition hover:bg-[#174732]"
        >
          Try again
        </button>
      )}
    </div>
  );
}

export function CardSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="editorial-card overflow-hidden p-4">
          <div className="h-36 animate-pulse rounded-xl bg-[#F2EFE8]" />
          <div className="mt-4 h-4 w-2/3 animate-pulse rounded bg-[#F2EFE8]" />
          <div className="mt-2 h-3 w-1/2 animate-pulse rounded bg-[#F2EFE8]" />
          <div className="mt-5 flex justify-between">
            <div className="h-5 w-16 animate-pulse rounded bg-[#F2EFE8]" />
            <div className="h-8 w-24 animate-pulse rounded-lg bg-[#F2EFE8]" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 5, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <div className="editorial-card overflow-hidden p-4">
      <div className="space-y-3">
        {Array.from({ length: rows }).map((_, r) => (
          <div key={r} className="grid gap-3" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
            {Array.from({ length: cols }).map((__, c) => (
              <div key={c} className="h-8 animate-pulse rounded-lg bg-[#F2EFE8]" />
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

export function Pagination({
  page,
  totalPages,
  total,
  onPageChange,
}: {
  page: number;
  totalPages: number;
  total?: number;
  onPageChange: (nextPage: number) => void;
}) {
  if (totalPages <= 1) return null;
  return (
    <nav aria-label="Pagination" className="mt-8 flex flex-wrap items-center justify-between gap-3 border-t border-[#E4DFD5] pt-5">
      <p className="tabular-nums text-xs text-[#5A655D]">
        Page <strong className="text-[#1B241E]">{page}</strong> of <strong className="text-[#1B241E]">{totalPages}</strong>
        {typeof total === 'number' ? ` • ${total} total` : ''}
      </p>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => onPageChange(page - 1)}
          disabled={page <= 1}
          className="inline-flex items-center gap-1 rounded-xl border border-[#E4DFD5] bg-white px-3 py-1.5 text-sm font-medium text-[#1B241E] transition hover:bg-[#F2EFE8] disabled:cursor-not-allowed disabled:opacity-45"
        >
          <ChevronLeft className="h-4 w-4" /> Prev
        </button>
        <button
          type="button"
          onClick={() => onPageChange(page + 1)}
          disabled={page >= totalPages}
          className="inline-flex items-center gap-1 rounded-xl border border-[#E4DFD5] bg-white px-3 py-1.5 text-sm font-medium text-[#1B241E] transition hover:bg-[#F2EFE8] disabled:cursor-not-allowed disabled:opacity-45"
        >
          Next <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </nav>
  );
}
