import { formatMoney } from '../lib/format';

export interface RevenuePoint {
  label: string;
  valueCents: number;
  count?: number;
}

export function RevenueBarChart({
  data,
  height = 260,
  barColor = '#1F5C42',
  emptyText = 'No revenue data recorded yet.',
}: {
  data: RevenuePoint[];
  height?: number;
  barColor?: string;
  emptyText?: string;
}) {
  if (!data.length) {
    return (
      <div className="flex h-44 items-center justify-center rounded-xl border border-dashed border-[#E4DFD5] bg-[#FAF8F4] text-sm text-[#5A655D]">
        {emptyText}
      </div>
    );
  }

  const maxVal = Math.max(100, ...data.map((d) => d.valueCents));
  const width = 620;
  const padLeft = 58;
  const padRight = 16;
  const padTop = 18;
  const padBottom = 34;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;
  const slotW = plotW / data.length;
  const barW = Math.min(36, Math.max(6, slotW * 0.66));
  const barRadius = Math.min(5, barW / 3);
  const yTicks = [0, 0.5, 1];
  const labelStep = data.length > 10 ? Math.ceil(data.length / 8) : 1;

  return (
    <div className="w-full overflow-x-auto">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="h-auto w-full min-w-[440px]"
        role="img"
        aria-label="Revenue bar chart"
      >
        {yTicks.map((t) => {
          const y = padTop + plotH * (1 - t);
          return (
            <g key={t}>
              <line
                x1={padLeft}
                x2={width - padRight}
                y1={y}
                y2={y}
                stroke={t === 0 ? '#CFC7B8' : '#ECE7DC'}
                strokeDasharray={t === 0 ? undefined : '4 4'}
              />
              <text
                x={padLeft - 8}
                y={y + 4}
                textAnchor="end"
                fontSize="11"
                fill="#5A655D"
                className="tabular-nums"
              >
                {formatMoney(Math.round(maxVal * t), true)}
              </text>
            </g>
          );
        })}

        {data.map((d, i) => {
          const hasValue = d.valueCents > 0;
          const barH = hasValue ? Math.max(4, (d.valueCents / maxVal) * plotH) : 2;
          const x = padLeft + i * slotW + (slotW - barW) / 2;
          const y = padTop + plotH - barH;
          const isLast = i === data.length - 1;
          const showLabel =
            labelStep === 1 ||
            isLast ||
            (i % labelStep === 0 && data.length - 1 - i >= Math.ceil(labelStep / 2));
          return (
            <g key={`${d.label}-${i}`}>
              <rect
                x={x}
                y={y}
                width={barW}
                height={barH}
                rx={barRadius}
                fill={hasValue ? barColor : '#E4DFD5'}
                opacity={hasValue ? 0.92 : 0.8}
              >
                <title>
                  {d.label}: {formatMoney(d.valueCents)}
                  {typeof d.count === 'number' ? ` (${d.count} orders)` : ''}
                </title>
              </rect>
              {showLabel && (
                <text
                  x={x + barW / 2}
                  y={height - 12}
                  textAnchor="middle"
                  fontSize="11"
                  fill="#5A655D"
                  className="tabular-nums"
                >
                  {d.label.length > 9 ? d.label.slice(-5) : d.label}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export interface CategoryMixItem {
  label: string;
  valueCents: number;
  orderCount?: number;
  sharePct?: number;
}

const MIX_COLORS = ['#1F5C42', '#C45A2C', '#B8860B', '#2A5E6C', '#4B8E6E', '#9E5A45', '#6A7B6D', '#8C7A5B'];

export function CategoryMixBars({ items }: { items: CategoryMixItem[] }) {
  if (!items.length) {
    return (
      <div className="flex h-36 items-center justify-center rounded-xl border border-dashed border-[#E4DFD5] bg-[#FAF8F4] text-sm text-[#5A655D]">
        No category volume yet.
      </div>
    );
  }
  const total = Math.max(1, items.reduce((s, it) => s + it.valueCents, 0));

  return (
    <div className="space-y-3.5">
      {items.map((item, idx) => {
        const pct = item.sharePct !== undefined ? item.sharePct : (item.valueCents / total) * 100;
        const clamped = Math.min(100, Math.max(0, pct));
        const color = MIX_COLORS[idx % MIX_COLORS.length];
        return (
          <div key={item.label}>
            <div className="mb-1 flex items-baseline justify-between gap-2 text-sm">
              <span className="truncate font-medium text-[#1B241E]">{item.label}</span>
              <span className="tabular-nums shrink-0 text-xs text-[#5A655D]">
                <strong className="text-[#1B241E]">{formatMoney(item.valueCents)}</strong> ({clamped.toFixed(0)}%)
              </span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#F2EFE8]">
              <div
                className="h-full rounded-full transition-all duration-500"
                style={{ width: `${Math.max(2, clamped)}%`, backgroundColor: color }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
