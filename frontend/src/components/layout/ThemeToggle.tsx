"use client";

import { MonitorIcon, MoonIcon, SunIcon } from "lucide-react";
import type { ThemeModePreference } from "@openuidev/react-ui";
import { useTheme } from "@/app/providers";
import { cn } from "@/lib/utils";

const OPTIONS: { value: ThemeModePreference; label: string; icon: typeof SunIcon }[] = [
  { value: "light", label: "Цайвар", icon: SunIcon },
  { value: "dark", label: "Харанхуй", icon: MoonIcon },
  { value: "system", label: "Систем", icon: MonitorIcon },
];

/**
 * Expanded sidebar: a 3-way segmented control. Icon rail (and below md): one button that cycles.
 */
export function ThemeToggle() {
  const theme = useTheme();
  if (!theme) return null;
  const current = OPTIONS.find((o) => o.value === theme.preference) ?? OPTIONS[2];
  const next = OPTIONS[(OPTIONS.indexOf(current) + 1) % OPTIONS.length];

  return (
    <>
      <div
        role="radiogroup"
        aria-label="Өнгөний горим"
        className="hidden rounded-lg bg-sidebar-accent/70 p-0.5 md:flex md:rail:hidden"
      >
        {OPTIONS.map(({ value, label, icon: Icon }) => (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={theme.preference === value}
            title={label}
            onClick={() => theme.setPreference(value)}
            className={cn(
              "flex h-7 flex-1 items-center justify-center gap-1.5 rounded-md text-xs font-medium transition-colors",
              theme.preference === value
                ? "bg-background text-foreground shadow-xs ring-1 ring-border"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            <Icon className="size-3.5" />
            <span className="sr-only">{label}</span>
          </button>
        ))}
      </div>
      <button
        type="button"
        onClick={() => theme.setPreference(next.value)}
        title={`Өнгөний горим: ${current.label} (дарж ${next.label} болгох)`}
        aria-label={`Өнгөний горим: ${current.label}. ${next.label} болгох`}
        className="flex h-9 w-full items-center gap-3 rounded-lg px-2.5 text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground md:hidden md:rail:flex"
      >
        <current.icon className="size-4 shrink-0" />
      </button>
    </>
  );
}
