import type { PriceTier } from '../types/api';

const usdFormatter = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const usdWholeFormatter = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
});

export function formatMoney(cents: number | null | undefined, compact = false): string {
  const safe = typeof cents === 'number' && Number.isFinite(cents) ? cents : 0;
  return compact ? usdWholeFormatter.format(safe / 100) : usdFormatter.format(safe / 100);
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const parsed = new Date(iso.length === 10 ? `${iso}T12:00:00Z` : iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return '';
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return '';
  const diffSec = Math.round((Date.now() - ts) / 1000);
  if (diffSec < 60) return 'Just now';
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  if (diffSec < 604800) return `${Math.floor(diffSec / 86400)}d ago`;
  return formatDate(iso);
}

export function formatDistance(miles: number | null | undefined): string {
  if (miles === null || miles === undefined || !Number.isFinite(miles)) return 'Local delivery';
  if (miles < 1) return '< 1 mi';
  return `${miles.toFixed(1)} mi`;
}

export function parseTags(tags: string | string[] | null | undefined): string[] {
  if (!tags) return [];
  if (Array.isArray(tags)) return tags.map((t) => t.trim()).filter(Boolean);
  return tags
    .split(',')
    .map((t) => t.trim())
    .filter(Boolean);
}

export function getCategoryIllustration(slugOrName?: string | null): string {
  const key = (slugOrName || '').toLowerCase();
  if (key.includes('produce') || key.includes('farm') || key.includes('veg') || key.includes('fruit')) {
    return '/illustrations/cat-produce.svg';
  }
  if (key.includes('seafood') || key.includes('fish') || key.includes('ocean') || key.includes('shell')) {
    return '/illustrations/cat-seafood.svg';
  }
  if (key.includes('butcher') || key.includes('meat') || key.includes('poultry') || key.includes('beef')) {
    return '/illustrations/cat-butcher.svg';
  }
  if (key.includes('dairy') || key.includes('cheese') || key.includes('egg') || key.includes('milk')) {
    return '/illustrations/cat-dairy.svg';
  }
  if (key.includes('baker') || key.includes('bread') || key.includes('pastry')) {
    return '/illustrations/cat-bakery.svg';
  }
  if (key.includes('suppl') || key.includes('pack') || key.includes('linen') || key.includes('paper')) {
    return '/illustrations/cat-supplies.svg';
  }
  if (key.includes('bever') || key.includes('coffee') || key.includes('drink') || key.includes('tea')) {
    return '/illustrations/cat-beverage.svg';
  }
  return '/illustrations/cat-pantry.svg';
}

export interface TierCalculation {
  unitPriceCents: number;
  appliedTier: PriceTier | null;
  lineSubtotalCents: number;
  baseSubtotalCents: number;
  savingsCents: number;
  savingsPct: number;
  nextTier: PriceTier | null;
  qtyToNextTier: number;
}

export function computeBestTier(baseCents: number, tiers: PriceTier[] | undefined, qty: number): TierCalculation {
  const safeQty = Math.max(0, Math.floor(qty));
  const sorted = [...(tiers || [])]
    .filter((t) => t.min_qty >= 2 && t.unit_price_cents > 0)
    .sort((a, b) => a.min_qty - b.min_qty);

  let appliedTier: PriceTier | null = null;
  let nextTier: PriceTier | null = null;
  for (const tier of sorted) {
    if (safeQty >= tier.min_qty) {
      if (!appliedTier || tier.unit_price_cents < appliedTier.unit_price_cents) {
        appliedTier = tier;
      }
    } else if (!nextTier) {
      nextTier = tier;
    }
  }

  const unitPriceCents = appliedTier ? appliedTier.unit_price_cents : baseCents;
  const lineSubtotalCents = unitPriceCents * safeQty;
  const baseSubtotalCents = baseCents * safeQty;
  const savingsCents = Math.max(0, baseSubtotalCents - lineSubtotalCents);
  const savingsPct = baseSubtotalCents > 0 ? Math.round((savingsCents / baseSubtotalCents) * 100) : 0;

  return {
    unitPriceCents,
    appliedTier,
    lineSubtotalCents,
    baseSubtotalCents,
    savingsCents,
    savingsPct,
    nextTier,
    qtyToNextTier: nextTier ? Math.max(0, nextTier.min_qty - safeQty) : 0,
  };
}

export interface StatusStyle {
  label: string;
  bg: string;
  text: string;
  border: string;
  dot: string;
}

const STATUS_STYLES: Record<string, StatusStyle> = {
  pending: { label: 'Pending', bg: 'bg-[#FAF2DB]', text: 'text-[#876207]', border: 'border-[#EBD391]', dot: 'bg-[#B8860B]' },
  confirmed: { label: 'Confirmed', bg: 'bg-[#E9F1F4]', text: 'text-[#235463]', border: 'border-[#C5DCE3]', dot: 'bg-[#2A5E6C]' },
  preparing: { label: 'Preparing', bg: 'bg-[#F9EDE6]', text: 'text-[#9A421C]', border: 'border-[#EAC9B8]', dot: 'bg-[#C45A2C]' },
  shipped: { label: 'Shipped', bg: 'bg-[#E6EFEA]', text: 'text-[#1B4F39]', border: 'border-[#C0DACB]', dot: 'bg-[#1F5C42]' },
  delivered: { label: 'Delivered', bg: 'bg-[#E3F1E8]', text: 'text-[#174732]', border: 'border-[#B5D6C1]', dot: 'bg-[#1F5C42]' },
  cancelled: { label: 'Cancelled', bg: 'bg-[#F7E8E6]', text: 'text-[#8F2D22]', border: 'border-[#E6C0BA]', dot: 'bg-[#B33A2B]' },
  paid: { label: 'Paid', bg: 'bg-[#E3F1E8]', text: 'text-[#174732]', border: 'border-[#B5D6C1]', dot: 'bg-[#1F5C42]' },
  unpaid: { label: 'Unpaid', bg: 'bg-[#FAF2DB]', text: 'text-[#876207]', border: 'border-[#EBD391]', dot: 'bg-[#B8860B]' },
  failed: { label: 'Failed', bg: 'bg-[#F7E8E6]', text: 'text-[#8F2D22]', border: 'border-[#E6C0BA]', dot: 'bg-[#B33A2B]' },
  void: { label: 'Void', bg: 'bg-[#F2EFE8]', text: 'text-[#5A655D]', border: 'border-[#DDD7CA]', dot: 'bg-[#869087]' },
  verified: { label: 'Verified', bg: 'bg-[#E3F1E8]', text: 'text-[#174732]', border: 'border-[#B5D6C1]', dot: 'bg-[#1F5C42]' },
  suspended: { label: 'Suspended', bg: 'bg-[#F7E8E6]', text: 'text-[#8F2D22]', border: 'border-[#E6C0BA]', dot: 'bg-[#B33A2B]' },
  open: { label: 'Open', bg: 'bg-[#E9F1F4]', text: 'text-[#235463]', border: 'border-[#C5DCE3]', dot: 'bg-[#2A5E6C]' },
  quoted: { label: 'Quoted', bg: 'bg-[#F9EDE6]', text: 'text-[#9A421C]', border: 'border-[#EAC9B8]', dot: 'bg-[#C45A2C]' },
  submitted: { label: 'Submitted', bg: 'bg-[#E9F1F4]', text: 'text-[#235463]', border: 'border-[#C5DCE3]', dot: 'bg-[#2A5E6C]' },
  accepted: { label: 'Accepted', bg: 'bg-[#E3F1E8]', text: 'text-[#174732]', border: 'border-[#B5D6C1]', dot: 'bg-[#1F5C42]' },
  rejected: { label: 'Declined', bg: 'bg-[#F2EFE8]', text: 'text-[#5A655D]', border: 'border-[#DDD7CA]', dot: 'bg-[#869087]' },
  withdrawn: { label: 'Withdrawn', bg: 'bg-[#F2EFE8]', text: 'text-[#5A655D]', border: 'border-[#DDD7CA]', dot: 'bg-[#869087]' },
  closed: { label: 'Closed', bg: 'bg-[#F2EFE8]', text: 'text-[#5A655D]', border: 'border-[#DDD7CA]', dot: 'bg-[#869087]' },
};

export function statusBadgeStyle(status: string | null | undefined): StatusStyle {
  const key = (status || '').toLowerCase();
  return (
    STATUS_STYLES[key] ?? {
      label: status ? status.replace(/_/g, ' ') : 'Unknown',
      bg: 'bg-[#F2EFE8]',
      text: 'text-[#5A655D]',
      border: 'border-[#DDD7CA]',
      dot: 'bg-[#869087]',
    }
  );
}

export function generateIdempotencyKey(prefix = 'chk'): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`;
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 12)}`;
}

export function dollarsInputToCents(val: string): number {
  const num = Number.parseFloat(val);
  if (!Number.isFinite(num) || num < 0) return 0;
  return Math.round(num * 100);
}

export function centsToDollarsInput(cents: number | null | undefined): string {
  if (cents === null || cents === undefined || !Number.isFinite(cents)) return '';
  return (cents / 100).toFixed(2);
}

export function safeInternalPath(path: string | null | undefined): string {
  if (!path || !path.startsWith('/') || path.startsWith('//')) return '/';
  return path;
}
