"use client";

// Small dependency-free SVG/HTML charts for statement analysis.
// Specs: 2px lines, <=24px bars with a 4px rounded data end, 2px surface gaps, hairline grid,
// a hover tooltip on every plotted chart, text in text tokens (never the series color).
import { useEffect, useRef, useState } from "react";
import { formatMNT } from "@/lib/los/domain";
import { cn } from "@/lib/utils";

// Literal class names so Tailwind keeps the --viz-* tokens (unreferenced custom properties are dropped).
const SERIES = [
  { bg: "bg-viz-1", fill: "fill-viz-1", stroke: "stroke-viz-1" },
  { bg: "bg-viz-2", fill: "fill-viz-2", stroke: "stroke-viz-2" },
  { bg: "bg-viz-3", fill: "fill-viz-3", stroke: "stroke-viz-3" },
];

/** Compact MNT for axis ticks: 0, 500 мян, 1.5 сая. */
function compactMNT(v: number) {
  const abs = Math.abs(v);
  if (abs >= 1_000_000) return `${+(v / 1_000_000).toFixed(1)} сая`;
  if (abs >= 1_000) return `${Math.round(v / 1_000)} мян`;
  return String(v);
}

/** Clean tick values from 0 to a rounded max. */
function niceTicks(max: number, count = 4) {
  if (max <= 0) return [0, 1];
  const raw = max / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

/** Column with a 4px rounded top, square at the baseline. */
function columnPath(x: number, y: number, w: number, h: number) {
  const r = Math.min(4, w / 2, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}

export interface ChartTable {
  columns: string[];
  /** Cells as display strings; columns after the first are right-aligned numbers. */
  rows: string[][];
}

/**
 * Chart frame. With `table`, a График / Хүснэгт switch gives every plotted value a home that
 * needs no hovering (the tooltip enhances, it never gates).
 */
export function ChartCard({
  title,
  subtitle,
  table,
  children,
}: {
  title: string;
  subtitle?: string;
  table?: ChartTable;
  children: React.ReactNode;
}) {
  const [view, setView] = useState<"chart" | "table">("chart");
  return (
    <figure className="flex flex-col gap-2 rounded-lg border bg-card p-3">
      <figcaption className="flex items-start justify-between gap-2">
        <span className="flex min-w-0 flex-col">
          <span className="text-sm font-semibold">{title}</span>
          {subtitle && <span className="text-xs text-muted-foreground">{subtitle}</span>}
        </span>
        {table && (
          <span
            role="radiogroup"
            aria-label="Харагдац"
            className="inline-flex shrink-0 rounded-md border bg-muted/50 p-0.5"
          >
            {(["chart", "table"] as const).map((v) => (
              <button
                key={v}
                type="button"
                role="radio"
                aria-checked={view === v}
                onClick={() => setView(v)}
                className={cn(
                  "h-5 rounded px-2 text-[11px] font-medium transition-colors",
                  view === v
                    ? "bg-background text-foreground shadow-xs ring-1 ring-border"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {v === "chart" ? "График" : "Хүснэгт"}
              </button>
            ))}
          </span>
        )}
      </figcaption>
      {table && view === "table" ? (
        <div className="max-h-72 overflow-auto">
          <table className="w-full text-xs">
            <thead className="sticky top-0 bg-card">
              <tr>
                {table.columns.map((c, i) => (
                  <th
                    key={c}
                    className={cn(
                      "bg-muted/60 px-2 py-1.5 font-medium tracking-wider text-muted-foreground uppercase first:rounded-l-md last:rounded-r-md",
                      i === 0 ? "text-left" : "text-right",
                    )}
                  >
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((r, i) => (
                <tr key={i} className="border-b last:border-0">
                  {r.map((cell, j) => (
                    <td key={j} className={cn("px-2 py-1.5 tabular-nums", j > 0 && "text-right")}>
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        children
      )}
    </figure>
  );
}

function Tooltip({
  left,
  top,
  width,
  title,
  rows,
}: {
  left: number;
  top: number;
  width: number;
  title: string;
  rows: { label: string; value: string; color?: string }[];
}) {
  const w = 168;
  const x = Math.max(0, Math.min(width - w, left - w / 2));
  return (
    <div
      role="status"
      className="pointer-events-none absolute z-10 flex flex-col gap-1 rounded-md border bg-popover px-2.5 py-2 text-xs shadow-md"
      style={{ left: x, top, width: w }}
    >
      <span className="text-muted-foreground">{title}</span>
      {rows.map((r) => (
        <span key={r.label} className="flex items-center gap-1.5">
          {r.color && <span className={cn("h-0.5 w-3 shrink-0 rounded-full", r.color)} />}
          <b className="tabular-nums">{r.value}</b>
          <span className="truncate text-muted-foreground">{r.label}</span>
        </span>
      ))}
    </div>
  );
}

function Legend({ items }: { items: { label: string; color: string; shape?: "rect" | "line" }[] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {items.map((it) => (
        <span key={it.label} className="flex items-center gap-1.5">
          <span className={cn(it.shape === "line" ? "h-0.5 w-3 rounded-full" : "size-2.5 rounded-[3px]", it.color)} />
          {it.label}
        </span>
      ))}
    </div>
  );
}

const PAD = { top: 8, right: 8, bottom: 22, left: 48 };

/** Grouped columns: income vs spending per month. */
export function MonthlyFlowChart({ data }: { data: { month: string; inflow: number; outflow: number }[] }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const height = 200;
  const ticks = niceTicks(Math.max(...data.flatMap((d) => [d.inflow, d.outflow])));
  const yMax = ticks[ticks.length - 1];
  const plotW = Math.max(0, width - PAD.left - PAD.right);
  const plotH = height - PAD.top - PAD.bottom;
  const band = data.length ? plotW / data.length : 0;
  const barW = Math.max(4, Math.min(24, band * 0.3));
  const y = (v: number) => PAD.top + plotH - (v / yMax) * plotH;
  const h = hover != null ? data[hover] : null;

  return (
    <div className="flex flex-col gap-2">
      <Legend
        items={[
          { label: "Орлого", color: SERIES[0].bg },
          { label: "Зарлага", color: SERIES[1].bg },
        ]}
      />
      <div ref={ref} className="relative" onPointerLeave={() => setHover(null)}>
        {width > 0 && (
          <svg
            width={width}
            height={height}
            role="img"
            aria-label="Сар бүрийн орлого ба зарлага"
            className="block overflow-visible"
          >
            {ticks.map((t) => (
              <g key={t}>
                <line
                  x1={PAD.left}
                  x2={width - PAD.right}
                  y1={y(t)}
                  y2={y(t)}
                  className={t ? "stroke-viz-grid" : "stroke-viz-axis"}
                />
                <text
                  x={PAD.left - 6}
                  y={y(t)}
                  dy="0.32em"
                  textAnchor="end"
                  className="fill-muted-foreground text-[10px] tabular-nums"
                >
                  {compactMNT(t)}
                </text>
              </g>
            ))}
            {data.map((d, i) => {
              const cx = PAD.left + band * i + band / 2;
              return (
                <g key={d.month} opacity={hover == null || hover === i ? 1 : 0.55}>
                  <path
                    d={columnPath(cx - barW - 1, y(d.inflow), barW, y(0) - y(d.inflow))}
                    className={SERIES[0].fill}
                  />
                  <path d={columnPath(cx + 1, y(d.outflow), barW, y(0) - y(d.outflow))} className={SERIES[1].fill} />
                  <text
                    x={cx}
                    y={height - 6}
                    textAnchor="middle"
                    className="fill-muted-foreground text-[10px] tabular-nums"
                  >
                    {d.month.slice(5)}-р сар
                  </text>
                  <rect
                    x={PAD.left + band * i}
                    y={PAD.top}
                    width={band}
                    height={plotH}
                    fill="transparent"
                    tabIndex={0}
                    aria-label={`${d.month}: орлого ${formatMNT(d.inflow)}, зарлага ${formatMNT(d.outflow)}`}
                    onPointerEnter={() => setHover(i)}
                    onFocus={() => setHover(i)}
                    onBlur={() => setHover(null)}
                    className="outline-none"
                  />
                </g>
              );
            })}
          </svg>
        )}
        {h && hover != null && (
          <Tooltip
            left={PAD.left + band * hover + band / 2}
            top={PAD.top}
            width={width}
            title={h.month}
            rows={[
              { label: "Орлого", value: formatMNT(h.inflow), color: SERIES[0].bg },
              { label: "Зарлага", value: formatMNT(h.outflow), color: SERIES[1].bg },
              { label: "Цэвэр", value: formatMNT(h.inflow - h.outflow) },
            ]}
          />
        )}
      </div>
    </div>
  );
}

/** Balance over time: 2px line + 10% wash, crosshair tooltip, lowest point labelled. */
export function BalanceChart({ data }: { data: { date: string; balance: number }[] }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const height = 180;
  const ticks = niceTicks(Math.max(...data.map((d) => d.balance)));
  const yMax = ticks[ticks.length - 1];
  const plotW = Math.max(0, width - PAD.left - PAD.right);
  const plotH = height - PAD.top - PAD.bottom;
  const x = (i: number) => PAD.left + (data.length > 1 ? (i / (data.length - 1)) * plotW : plotW / 2);
  const y = (v: number) => PAD.top + plotH - (Math.max(0, v) / yMax) * plotH;
  const line = data.map((d, i) => `${i ? "L" : "M"}${x(i)},${y(d.balance)}`).join("");
  const area = data.length ? `${line}L${x(data.length - 1)},${y(0)}L${x(0)},${y(0)}Z` : "";
  const minIdx = data.reduce((m, d, i) => (d.balance < data[m].balance ? i : m), 0);
  // First point of each month gets an x tick.
  const monthTicks = data.flatMap((d, i) =>
    i === 0 || d.date.slice(5, 7) !== data[i - 1].date.slice(5, 7) ? [i] : [],
  );

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const t = (e.clientX - box.left) / box.width;
    setHover(Math.max(0, Math.min(data.length - 1, Math.round(t * (data.length - 1)))));
  };
  const h = hover != null ? data[hover] : null;
  const minLabelLeft = x(minIdx) > width - 90;
  // Below the minimum is empty plot area, unless the minimum sits on the baseline.
  const minLabelBelow = y(data[minIdx]?.balance ?? 0) + 18 < y(0);

  return (
    <div ref={ref} className="relative" onPointerLeave={() => setHover(null)}>
      {width > 0 && data.length > 0 && (
        <svg
          width={width}
          height={height}
          role="img"
          aria-label="Дансны үлдэгдлийн өөрчлөлт"
          className="block overflow-visible"
        >
          {ticks.map((t) => (
            <g key={t}>
              <line
                x1={PAD.left}
                x2={width - PAD.right}
                y1={y(t)}
                y2={y(t)}
                className={t ? "stroke-viz-grid" : "stroke-viz-axis"}
              />
              <text
                x={PAD.left - 6}
                y={y(t)}
                dy="0.32em"
                textAnchor="end"
                className="fill-muted-foreground text-[10px] tabular-nums"
              >
                {compactMNT(t)}
              </text>
            </g>
          ))}
          {monthTicks.map((i) => (
            <text
              key={i}
              x={x(i)}
              y={height - 6}
              textAnchor="start"
              className="fill-muted-foreground text-[10px] tabular-nums"
            >
              {data[i].date.slice(5, 7)}-р сар
            </text>
          ))}
          <path d={area} className={SERIES[0].fill} opacity={0.1} />
          <path
            d={line}
            fill="none"
            className={SERIES[0].stroke}
            strokeWidth={2}
            strokeLinejoin="round"
            strokeLinecap="round"
          />
          <circle
            cx={x(minIdx)}
            cy={y(data[minIdx].balance)}
            r={4}
            className={cn(SERIES[0].fill, "stroke-card")}
            strokeWidth={2}
          />
          <text
            x={x(minIdx) + (minLabelLeft ? -8 : 8)}
            y={y(data[minIdx].balance) + (minLabelBelow ? 16 : -8)}
            textAnchor={minLabelLeft ? "end" : "start"}
            className="fill-muted-foreground text-[10px]"
          >
            Хамгийн бага: {formatMNT(data[minIdx].balance)}
          </text>
          {h && hover != null && (
            <>
              <line x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={y(0)} className="stroke-viz-axis" />
              <circle
                cx={x(hover)}
                cy={y(h.balance)}
                r={4}
                className={cn(SERIES[0].fill, "stroke-card")}
                strokeWidth={2}
              />
            </>
          )}
          <rect
            x={PAD.left}
            y={PAD.top}
            width={plotW}
            height={plotH}
            fill="transparent"
            tabIndex={0}
            aria-label="Үлдэгдлийн график — сумаар долоо хоног солих"
            onPointerMove={onMove}
            onFocus={() => setHover(hover ?? data.length - 1)}
            onBlur={() => setHover(null)}
            onKeyDown={(e) => {
              if (e.key === "ArrowLeft") setHover((v) => Math.max(0, (v ?? 0) - 1));
              if (e.key === "ArrowRight") setHover((v) => Math.min(data.length - 1, (v ?? 0) + 1));
            }}
            className="outline-none"
          />
        </svg>
      )}
      {h && hover != null && (
        <Tooltip
          left={x(hover)}
          top={PAD.top}
          width={width}
          title={`${h.date} долоо хоног`}
          rows={[{ label: "Үлдэгдэл", value: formatMNT(h.balance), color: SERIES[0].bg }]}
        />
      )}
    </div>
  );
}

/** Ranked horizontal bars, one hue (magnitude). Value and share at the tip. */
export function CategoryBars({ data }: { data: { category: string; amount: number }[] }) {
  const total = data.reduce((t, d) => t + d.amount, 0) || 1;
  const max = Math.max(...data.map((d) => d.amount), 1);
  return (
    <ul className="flex flex-col gap-2.5">
      {data.map((d) => {
        const pct = Math.round((d.amount / total) * 100);
        return (
          <li key={d.category} className="flex flex-col gap-1">
            <span className="flex items-baseline justify-between gap-3 text-xs">
              <span className="truncate" title={d.category}>
                {d.category}
              </span>
              <span className="shrink-0 tabular-nums">
                {formatMNT(d.amount)} <span className="text-muted-foreground">· {pct}%</span>
              </span>
            </span>
            <span className="h-2.5">
              <span
                className={cn("block h-full rounded-r-[4px]", SERIES[0].bg)}
                style={{ width: `${(d.amount / max) * 100}%` }}
              />
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Part-to-whole as one 100% stacked bar (3 parts max, rest folded) with a legend that carries the values. */
export function CompositionBar({ data: raw }: { data: { source: string; amount: number }[] }) {
  // Three hues at most: past three parts, keep the two largest and fold the rest into "Бусад"
  // (never drop a part, never invent a 4th colour).
  const sorted = [...raw].sort((a, b) => b.amount - a.amount);
  const data =
    sorted.length > SERIES.length
      ? [
          ...sorted.slice(0, SERIES.length - 1),
          { source: "Бусад", amount: sorted.slice(SERIES.length - 1).reduce((t, d) => t + d.amount, 0) },
        ]
      : sorted;
  const total = data.reduce((t, d) => t + d.amount, 0) || 1;
  const [hover, setHover] = useState<number | null>(null);
  return (
    <div className="flex flex-col gap-2.5">
      <div className="flex h-4 w-full gap-[2px] overflow-hidden rounded-[4px]" onPointerLeave={() => setHover(null)}>
        {data.slice(0, SERIES.length).map((d, i) => (
          <span
            key={d.source}
            className={cn("h-full transition-opacity", SERIES[i].bg, hover != null && hover !== i && "opacity-55")}
            style={{ flexGrow: d.amount, flexBasis: 0 }}
            title={`${d.source}: ${formatMNT(d.amount)}`}
            onPointerEnter={() => setHover(i)}
          />
        ))}
      </div>
      <ul className="flex flex-col gap-1 text-xs">
        {data.slice(0, SERIES.length).map((d, i) => (
          <li key={d.source} className="flex items-center gap-2">
            <span className={cn("size-2.5 shrink-0 rounded-[3px]", SERIES[i].bg)} />
            <span className="flex-1 truncate text-muted-foreground">{d.source}</span>
            <b className="tabular-nums">{formatMNT(d.amount)}</b>
            <span className="w-9 text-right tabular-nums text-muted-foreground">
              {Math.round((d.amount / total) * 100)}%
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
