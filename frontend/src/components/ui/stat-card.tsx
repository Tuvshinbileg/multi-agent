import { cn } from "@/lib/utils";

/**
 * KPI tile: icon + label, a large number, and one line of context
 * (period or comparison, with the key part emphasised).
 */
export function StatCard({
  icon: Icon,
  label,
  value,
  context,
  tone = "default",
  size = "default",
  className,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: React.ReactNode;
  context?: React.ReactNode;
  tone?: "default" | "danger";
  size?: "default" | "sm";
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col gap-3 rounded-xl bg-card p-4 text-card-foreground ring-1 ring-foreground/10", className)}>
      <div className="flex items-center gap-2 text-sm font-medium">
        <span
          className={cn(
            "flex size-7 items-center justify-center rounded-lg",
            tone === "danger" ? "bg-red-500/10 text-red-600 dark:text-red-400" : "bg-blue-500/10 text-blue-600 dark:text-blue-400",
          )}
        >
          <Icon className="size-4" />
        </span>
        <span className="truncate">{label}</span>
      </div>
      <div
        className={cn(
          "font-semibold tracking-tight tabular-nums",
          size === "sm" ? "text-2xl" : "text-3xl",
          tone === "danger" && "text-destructive",
        )}
      >
        {value}
      </div>
      {context && <p className="text-xs text-muted-foreground [&_b]:font-medium [&_b]:text-foreground">{context}</p>}
    </div>
  );
}

/** Signed change with a colour that says whether the move is good. */
export function Delta({ value, unit = "%", goodWhen }: { value: number; unit?: string; goodWhen: "up" | "down" }) {
  const good = value === 0 ? null : (value > 0) === (goodWhen === "up");
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return (
    <b
      className={cn(
        "tabular-nums",
        good === true && "text-emerald-600! dark:text-emerald-400!",
        good === false && "text-red-600! dark:text-red-400!",
      )}
    >
      {sign}
      {Math.abs(value).toLocaleString("mn-MN", { maximumFractionDigits: 1 })}
      {unit}
    </b>
  );
}
