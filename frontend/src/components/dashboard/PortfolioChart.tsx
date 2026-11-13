"use client";

import { useEffect, useRef, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

/** Dot rows per column. Tick counts of 2/3/4 all land on a row boundary. */
const ROWS = 12;
/** Dots per column row: as many ~12px dots as fit (4–10), so the matrix reads at any width. */
const DOT_PX = 12;
const COLS_MIN = 4;
const COLS_MAX = 10;

function useDotCols(columns: number) {
  const ref = useRef<HTMLDivElement>(null);
  const [cols, setCols] = useState(COLS_MAX);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => {
      const perColumn = entry.contentRect.width / columns - 16; // minus the column's side padding
      setCols(Math.max(COLS_MIN, Math.min(COLS_MAX, Math.floor(perColumn / DOT_PX))));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [columns]);
  return [ref, cols] as const;
}

export interface PortfolioSeries {
  months: string[];
  disbursedMln: number[];
  counts: number[];
  nplPct: number[];
}

// Magnitudes (volume, count) read as zero-based dot columns; NPL is a rate whose story is the
// trend over a narrow band, so it gets a line on a non-zero axis instead of near-identical columns.
const MEASURES = {
  disbursed: { label: "Олголт", title: "Сарын олголт", unit: "сая₮", key: "disbursedMln", digits: 0, form: "dots" },
  count: { label: "Тоо", title: "Олгосон зээлийн тоо", unit: "ш", key: "counts", digits: 0, form: "dots" },
  npl: { label: "NPL", title: "NPL түвшин", unit: "%", key: "nplPct", digits: 1, form: "line" },
} as const;
type Measure = keyof typeof MEASURES;
const MEASURE_KEYS = Object.keys(MEASURES) as Measure[];

const fmt = (v: number, digits: number) => v.toLocaleString("mn-MN", { maximumFractionDigits: digits });
const monthLabel = (ym: string) => `${Number(ym.slice(5))}-р сар`;

/** Nice step (1/2/2.5/5 × 10^k) giving 2–4 ticks over [lo, max]. */
function niceScale(max: number, min = 0) {
  const raw = (max - min) / 4;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw)!;
  const lo = Math.floor(min / step) * step;
  const n = Math.max(2, Math.ceil((max - lo) / step));
  return { lo, hi: lo + step * n, ticks: Array.from({ length: n + 1 }, (_, i) => lo + i * step) };
}

function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-lg border bg-muted/50 p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            "h-6 rounded-md px-2.5 text-xs font-medium transition-colors",
            value === o.value
              ? "bg-background text-foreground shadow-xs ring-1 ring-border"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function Tooltip({ top, value, caption }: { top: number; value: string; caption: string }) {
  return (
    <span
      role="tooltip"
      className="pointer-events-none absolute left-1/2 z-10 flex -translate-x-1/2 -translate-y-[calc(100%+8px)] flex-col items-center rounded-md border bg-popover px-2.5 py-1.5 text-center whitespace-nowrap shadow-md"
      style={{ top: `max(${top}%, 3.25rem)` }}
    >
      <span className="text-sm font-semibold tabular-nums">{value}</span>
      <span className="text-[11px] text-muted-foreground">{caption}</span>
    </span>
  );
}

interface PlotProps {
  months: string[];
  values: number[];
  unit: string;
  digits: number;
  hover: number | null;
  setHover: (i: number | null) => void;
}

/** One hover/focus target per month; the hit area is the whole column, not the painted marks. */
function columnProps(i: number, p: PlotProps) {
  return {
    type: "button" as const,
    "aria-label": `${p.months[i]}: ${fmt(p.values[i], p.digits)} ${p.unit}`,
    onPointerEnter: () => p.setHover(i),
    onPointerLeave: () => p.setHover(null),
    onFocus: () => p.setHover(i),
    onBlur: () => p.setHover(null),
    className: "relative rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring/60",
  };
}

/** Plot frame shared by both forms: y tick labels on the left, month labels under each column. */
function Frame({
  ticks,
  pos,
  digits,
  months,
  hover,
  children,
}: {
  ticks: number[];
  pos: (v: number) => number;
  digits: number;
  months: string[];
  hover: number | null;
  children: React.ReactNode;
}) {
  return (
    <div className="flex gap-3 pt-2">
      <div className="relative w-10 shrink-0 text-right text-[11px] text-muted-foreground tabular-nums">
        <div className="absolute inset-x-0 top-0 bottom-6">
          {ticks.map((t) => (
            <span key={t} className="absolute right-0 -translate-y-1/2" style={{ top: `${pos(t)}%` }}>
              {fmt(t, digits)}
            </span>
          ))}
        </div>
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        {children}
        <div className="grid" style={{ gridTemplateColumns: `repeat(${months.length}, 1fr)` }}>
          {months.map((m, i) => (
            <span
              key={m}
              className={cn(
                "h-4 text-center text-[11px] text-muted-foreground",
                hover === i && "font-medium text-foreground",
              )}
            >
              {monthLabel(m)}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

function DotPlot(p: PlotProps) {
  const [gridRef, cols] = useDotCols(p.values.length);
  const { hi, ticks } = niceScale(Math.max(...p.values));
  const last = p.values.length - 1;
  return (
    <Frame ticks={ticks} pos={(t) => (1 - t / hi) * 100} digits={p.digits} months={p.months} hover={p.hover}>
      <div ref={gridRef} className="grid" style={{ gridTemplateColumns: `repeat(${p.values.length}, 1fr)` }}>
        {p.values.map((v, i) => {
          const filled = Math.max(v > 0 ? 1 : 0, Math.round((v / hi) * ROWS));
          const top = (1 - filled / ROWS) * 100;
          return (
            <button key={p.months[i]} {...columnProps(i, p)}>
              {p.hover === i && <Tooltip top={top} value={`${fmt(v, p.digits)} ${p.unit}`} caption={p.months[i]} />}
              {/* Selective direct label: the latest month only. */}
              {i === last && p.hover === null && (
                <span
                  className="pointer-events-none absolute left-1/2 -translate-x-1/2 -translate-y-full pb-1 text-xs font-medium tabular-nums"
                  style={{ top: `${top}%` }}
                >
                  {fmt(v, p.digits)}
                </span>
              )}
              <span
                className={cn("grid gap-[3px] px-1.5 transition-opacity sm:px-2", p.hover !== null && p.hover !== i && "opacity-45")}
                style={{ gridTemplateColumns: `repeat(${cols}, 1fr)` }}
              >
                {Array.from({ length: ROWS * cols }, (_, d) => (
                  <span
                    key={d}
                    className={cn(
                      "aspect-square rounded-[1.5px]",
                      ROWS - 1 - Math.floor(d / cols) < filled ? "bg-viz-1" : "bg-viz-grid/55",
                    )}
                  />
                ))}
              </span>
            </button>
          );
        })}
      </div>
    </Frame>
  );
}

function LinePlot(p: PlotProps) {
  const { lo, hi, ticks } = niceScale(Math.max(...p.values), Math.min(...p.values));
  const n = p.values.length;
  const x = (i: number) => ((i + 0.5) / n) * 100;
  const y = (v: number) => (1 - (v - lo) / (hi - lo)) * 100;
  const last = n - 1;
  return (
    <Frame ticks={ticks} pos={y} digits={p.digits} months={p.months} hover={p.hover}>
      <div className="relative h-52">
        {ticks.map((t) => (
          <div key={t} className="absolute inset-x-0 border-t border-viz-grid" style={{ top: `${y(t)}%` }} />
        ))}
        {p.hover !== null && (
          <div className="absolute inset-y-0 border-l border-viz-axis" style={{ left: `${x(p.hover)}%` }} />
        )}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible">
          <polyline
            points={p.values.map((v, i) => `${x(i)},${y(v)}`).join(" ")}
            fill="none"
            stroke="var(--viz-1)"
            strokeWidth={2}
            strokeLinejoin="round"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        {p.values.map((v, i) => (
          <span
            key={p.months[i]}
            className={cn(
              "absolute size-2 -translate-1/2 rounded-full bg-viz-1 ring-2 ring-card transition-transform",
              p.hover === i && "scale-150",
            )}
            style={{ left: `${x(i)}%`, top: `${y(v)}%` }}
          />
        ))}
        {p.hover === null && (
          <span
            className="pointer-events-none absolute -translate-x-1/2 -translate-y-[calc(100%+8px)] text-xs font-medium tabular-nums"
            style={{ left: `${x(last)}%`, top: `${y(p.values[last])}%` }}
          >
            {fmt(p.values[last], p.digits)}
            {p.unit}
          </span>
        )}
        <div className="absolute inset-0 grid" style={{ gridTemplateColumns: `repeat(${n}, 1fr)` }}>
          {p.values.map((v, i) => (
            <button key={p.months[i]} {...columnProps(i, p)}>
              {p.hover === i && <Tooltip top={y(v)} value={`${fmt(v, p.digits)}${p.unit}`} caption={p.months[i]} />}
            </button>
          ))}
        </div>
      </div>
    </Frame>
  );
}

export function PortfolioChart({ data }: { data: PortfolioSeries }) {
  const [measure, setMeasure] = useState<Measure>("disbursed");
  const [view, setView] = useState<"chart" | "table">("chart");
  const [hover, setHover] = useState<number | null>(null);
  const m = MEASURES[measure];
  const plot: PlotProps = { months: data.months, values: data[m.key], unit: m.unit, digits: m.digits, hover, setHover };

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle>
          {view === "table" ? "Сарын үзүүлэлт" : m.title}{" "}
          {view === "chart" && <span className="font-normal text-muted-foreground">({m.unit})</span>}
        </CardTitle>
        <div className="flex flex-wrap items-center gap-2">
          {view === "chart" && (
            <Segmented
              label="Үзүүлэлт"
              value={measure}
              onChange={(v) => {
                setMeasure(v);
                setHover(null);
              }}
              options={MEASURE_KEYS.map((k) => ({ value: k, label: MEASURES[k].label }))}
            />
          )}
          <Segmented
            label="Харагдац"
            value={view}
            onChange={setView}
            options={[
              { value: "chart", label: "График" },
              { value: "table", label: "Хүснэгт" },
            ]}
          />
        </div>
      </CardHeader>

      <CardContent>
        {view === "table" ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Сар</TableHead>
                {MEASURE_KEYS.map((k) => (
                  <TableHead key={k} className="text-right">
                    {MEASURES[k].label} ({MEASURES[k].unit})
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.months.map((mo, i) => (
                <TableRow key={mo}>
                  <TableCell className="tabular-nums">{mo}</TableCell>
                  {MEASURE_KEYS.map((k) => (
                    <TableCell key={k} className="text-right tabular-nums">
                      {fmt(data[MEASURES[k].key][i], MEASURES[k].digits)}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : m.form === "line" ? (
          <LinePlot {...plot} />
        ) : (
          <DotPlot {...plot} />
        )}
      </CardContent>
    </Card>
  );
}
