import { Suspense } from "react";
import { CommandMenuProvider } from "@/components/layout/CommandMenu";
import { Shell } from "@/components/layout/Shell";
import { NewCaseBadge, Sidebar } from "@/components/layout/Sidebar";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <CommandMenuProvider>
      <Shell>
        <Sidebar
          newBadge={
            <Suspense fallback={null}>
              <NewCaseBadge />
            </Suspense>
          }
        />
        {/* Content floats as one rounded panel on the shell background. */}
        <div className="my-2 mr-2 min-w-0 flex-1 overflow-hidden rounded-xl border bg-background shadow-xs">
          {children}
        </div>
      </Shell>
    </CommandMenuProvider>
  );
}
