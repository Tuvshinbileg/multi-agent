import { cn } from "@/lib/utils";

/** Shared semantic tones. Tinted with alpha so the same classes read in light and dark themes. */
const TONES = {
  info: { pill: "border-blue-500/20 bg-blue-500/8 text-blue-700 dark:text-blue-400", dot: "bg-blue-500" },
  warning: { pill: "border-amber-500/25 bg-amber-500/10 text-amber-800 dark:text-amber-400", dot: "bg-amber-500" },
  success: {
    pill: "border-emerald-500/20 bg-emerald-500/8 text-emerald-700 dark:text-emerald-400",
    dot: "bg-emerald-500",
  },
  danger: { pill: "border-red-500/20 bg-red-500/8 text-red-700 dark:text-red-400", dot: "bg-red-500" },
  neutral: { pill: "border-border bg-muted text-muted-foreground", dot: "bg-muted-foreground/60" },
} as const;
export type Tone = keyof typeof TONES;

/** Compact "● Label" status chip. */
export function StatusPill({
  tone,
  dot = true,
  className,
  children,
}: {
  tone: Tone;
  dot?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center gap-1.5 rounded-md border px-1.5 text-[11px] leading-none font-medium whitespace-nowrap",
        TONES[tone].pill,
        className,
      )}
    >
      {dot && <span aria-hidden className={cn("size-1.5 rounded-full", TONES[tone].dot)} />}
      {children}
    </span>
  );
}
