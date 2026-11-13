"use client";

import {
  ThemeProvider,
  useThemeModePreference,
  type ThemeMode,
  type ThemeModePreference,
} from "@openuidev/react-ui";
import { createContext, useContext, useLayoutEffect } from "react";

interface ThemeCtx {
  preference: ThemeModePreference;
  setPreference: (next: ThemeModePreference) => void;
  mode: ThemeMode;
}
const Ctx = createContext<ThemeCtx | null>(null);
export const useTheme = () => useContext(Ctx);

export function Providers({ children }: { children: React.ReactNode }) {
  // OpenUI's own hook: saves Light / Dark / System and keeps its token sheet in step.
  const theme = useThemeModePreference();
  // Our shadcn tokens key off `.dark` on <html> (see globals.css). Set before paint.
  useLayoutEffect(() => {
    document.documentElement.classList.toggle("dark", theme.mode === "dark");
  }, [theme.mode]);

  return (
    <Ctx.Provider value={theme}>
      <ThemeProvider mode={theme.mode}>{children}</ThemeProvider>
    </Ctx.Provider>
  );
}
