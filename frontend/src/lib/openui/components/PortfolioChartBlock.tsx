"use client";

import { defineComponent } from "@openuidev/react-lang";
import { z } from "zod/v4";
import { PortfolioChart } from "@/components/dashboard/PortfolioChart";

/** The dashboard's portfolio chart, so chat answers and the dashboard show the same view. */
export const PortfolioChartBlock = defineComponent({
  name: "PortfolioChart",
  description:
    "Monthly portfolio chart from get_portfolio_stats, with a Олголт / Тоо / NPL switch and a table view. months are YYYY-MM; disbursedMln is disbursement in million MNT; counts is loans disbursed; nplPct is NPL in percent. All four arrays are the same length, oldest month first.",
  props: z.object({
    months: z.array(z.string()),
    disbursedMln: z.array(z.number()),
    counts: z.array(z.number()),
    nplPct: z.array(z.number()),
  }),
  component: ({ props }) => {
    // Arrays stream in element by element: chart only the months every series already has.
    const n = Math.min(
      ...[props.months, props.disbursedMln, props.counts, props.nplPct].map(
        (a) => (a ?? []).filter((v) => v != null).length,
      ),
    );
    if (!Number.isFinite(n) || n === 0) return null;
    return (
      <PortfolioChart
        data={{
          months: props.months.slice(0, n),
          disbursedMln: props.disbursedMln.slice(0, n),
          counts: props.counts.slice(0, n),
          nplPct: props.nplPct.slice(0, n),
        }}
      />
    );
  },
});
