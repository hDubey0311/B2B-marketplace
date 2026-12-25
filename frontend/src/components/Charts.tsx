import { useId, useState } from 'react';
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
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const [focusedIdx, setFocusedIdx] = useState<number | null>(null);
  const tooltipId = useId();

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

  const activeIdx = hoveredIdx ?? focusedIdx;
  const activePoint = activeIdx !== null ? data[activeIdx] : null;
  const activeCenterPct =
    activeIdx !== null ? ((padLeft + activeIdx * slotW + slotW / 2) / width) * 100 : 50;
  const clampedLeftPct = Math.min(84, Math.max(16, activeCenterPct));
  const activeTopPct =
    activePoint && activePoint.valueCents > 0
      ? ((padTop + plotH - Math.max(4, (activePoint.valueCents / maxVal) * plotH)) / height) * 100
      : ((padTop + plotH - 2) / height) * 100;
  const placeBelow = activeTopPct < 30;

  return (
    <div className="w-full overflow-x-auto">
      <div
        className="relative min-w-[440px]"
        onMouseLeave={() => setHoveredIdx(null)}
        onKeyDown={(e) => {
          if (e.key === 'Escape') {
            setHoveredIdx(null);
            setFocusedIdx(null);
          }
        }}
      >
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-auto w-full"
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
              (i % labelStep === 0 && data.length - 1 - i >= labelStep);
            const isActive = activeIdx === i;
            const opacity =
              activeIdx !== null
                ? isActive
                  ? 0.96
                  : 0.42
                : hasValue
                  ? 0.92
                  : 0.8;

            return (
              <g key={`${d.label}-${i}`}>
                <rect
                  x={x}
                  y={y}
                  width={barW}
                  height={barH}
                  rx={barRadius}
                  fill={hasValue ? barColor : '#E4DFD5'}
                  opacity={opacity}
                  tabIndex={0}
                  aria-describedby={isActive ? tooltipId : undefined}
                  onMouseEnter={() => setHoveredIdx(i)}
                  onMouseLeave={() => setHoveredIdx((prev) => (prev === i ? null : prev))}
                  onFocus={() => setFocusedIdx(i)}
                  onBlur={() => setFocusedIdx((prev) => (prev === i ? null : prev))}
                  onKeyDown={(e) => {
                    if (e.key === 'Escape') {
                      setHoveredIdx(null);
                      setFocusedIdx(null);
                    }
                  }}
                  className="cursor-pointer transition-opacity duration-150 focus-visible:stroke-[#1B241E] focus-visible:stroke-2"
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
                    fill={isActive ? '#1B241E' : '#5A655D'}
                    fontWeight={isActive ? 600 : 400}
                    className="tabular-nums"
                  >
                    {d.label.length > 9 ? d.label.slice(-5) : d.label}
                  </text>
                )}
              </g>
            );
          })}
        </svg>

        {activePoint && (
          <div
            id={tooltipId}
            role="tooltip"
            className={`pointer-events-none absolute z-10 -translate-x-1/2 rounded-xl bg-[#1B241E] px-3 py-2 text-xs text-[#FAF8F4] shadow-lg transition-all duration-100 ${
              placeBelow ? '' : '-translate-y-full'
            }`}
            style={{
              left: `${clampedLeftPct}%`,
              top: placeBelow ? `${activeTopPct + 4}%` : `${activeTopPct - 2}%`,
            }}
          >
            <p className="font-medium text-[#D8D1C2] whitespace-nowrap">{activePoint.label}</p>
            <p className="tabular-nums mt-0.5 font-semibold whitespace-nowrap">
              {formatMoney(activePoint.valueCents)}
            </p>
            {typeof activePoint.count === 'number' && (
              <p className="tabular-nums text-[11px] text-[#DCE8E0] whitespace-nowrap">
                {activePoint.count} order{activePoint.count === 1 ? '' : 's'}
              </p>
            )}
          </div>
        )}
      </div>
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
