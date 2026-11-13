// Small presentational helpers shared by the LOS components, built on shadcn/ui.
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { StatusPill, type Tone } from "@/components/ui/status-pill";

export type { Tone };

export function Panel({ children }: { children: React.ReactNode }) {
  return <Card className="@container w-full gap-4 px-(--card-spacing)">{children}</Card>;
}

/**
 * Title row of every LOS panel: optional icon tile (same look as the dashboard KPI tiles),
 * title + subtitle, and an actions slot on the right (status pill, buttons).
 */
export function PanelHeader({
  title,
  subtitle,
  icon: Icon,
  actions,
}: {
  title: string;
  subtitle?: string;
  icon?: React.ComponentType<{ className?: string }>;
  actions?: React.ReactNode;
}) {
  return (
    <header className="flex items-start gap-3">
      {Icon && (
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-blue-500/10 text-blue-600 dark:text-blue-400">
          <Icon className="size-4" />
        </span>
      )}
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <CardTitle className="font-semibold">{title}</CardTitle>
        {subtitle && <CardDescription>{subtitle}</CardDescription>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center justify-end gap-2">{actions}</div>}
    </header>
  );
}

/** Placeholder while the assistant is still streaming a panel's props: same frame, pulsing bars. */
export function PanelSkeleton({ title, lines = 3 }: { title: string; lines?: number }) {
  return (
    <Panel>
      <div aria-busy className="flex animate-pulse flex-col gap-3">
        <div className="flex items-center gap-3">
          <span className="size-8 rounded-lg bg-muted" />
          <div className="flex flex-col gap-1.5">
            <span className="text-sm font-semibold text-muted-foreground">{title}</span>
            <span className="h-2.5 w-24 rounded bg-muted" />
          </div>
        </div>
        {Array.from({ length: lines }, (_, i) => (
          <span key={i} className="h-3 rounded bg-muted" style={{ width: `${90 - i * 18}%` }} />
        ))}
      </div>
    </Panel>
  );
}

export function Badge({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return <StatusPill tone={tone}>{children}</StatusPill>;
}

export function KeyValue({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex flex-col">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm font-medium">{value}</dd>
    </div>
  );
}
