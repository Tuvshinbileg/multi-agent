import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { Providers } from "./providers";
import "./globals.css";

const inter = Inter({ variable: "--font-inter", subsets: ["latin", "cyrillic"] });

export const metadata: Metadata = {
  title: "LOS · Зээлийн туслах",
  description: "Зээлийн хүсэлтийн chat-based demo (OpenUI)",
};

// Applies the saved theme before first paint (no light flash on a dark preference). Mirrors
// OpenUI's useThemeModePreference: JSON value under "openui-theme-mode", unset means "system".
const THEME_SCRIPT = `(function(){try{var r=document.documentElement,p=JSON.parse(localStorage.getItem("openui-theme-mode")||"null"),d=p==="dark"||(p!=="light"&&matchMedia("(prefers-color-scheme: dark)").matches);r.classList.toggle("dark",d);if(p==="light"||p==="dark")r.setAttribute("data-openui-theme",p);r.style.colorScheme=d?"dark":"light"}catch(e){}})()`;

// Dev only: OpenUI devtools (auto-mounted by @openuidev/react-lang in development, absent from production
// builds) pops a one-time "deploy to Vercel" card over the chat composer. The Inspect widget stays.
const DEV_SCRIPT =
  process.env.NODE_ENV === "development"
    ? `try{localStorage.getItem("openui:deploy-hint:v1")||localStorage.setItem("openui:deploy-hint:v1","seen")}catch(e){}`
    : "";

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // The theme script edits <html> before hydration, so its class/style differ from the server render.
    <html lang="mn" className={`${inter.variable} h-full font-sans antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        {DEV_SCRIPT && <script dangerouslySetInnerHTML={{ __html: DEV_SCRIPT }} />}
      </head>
      <body className="min-h-full">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
