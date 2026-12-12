import type { Metadata } from "next";
import "./globals.css";
import { LunarisQueryProvider } from "@/lib/api/queryClient";

export const metadata: Metadata = {
  title: "LUNARIS V3.1 — Lunar Boulder Hazard Mapper & Mission Control",
  description:
    "Interactive planetary mission-control workstation for Lunar boulder segmentation, metric hazard intelligence, and IAU_2015:30100 terrain analysis.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning>
      <body className="min-h-screen overflow-x-hidden bg-[var(--bg-canvas)] text-[var(--text-primary)]">
        <LunarisQueryProvider>{children}</LunarisQueryProvider>
      </body>
    </html>
  );
}
