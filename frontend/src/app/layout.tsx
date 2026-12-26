import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import type { ReactNode } from "react";
import { AppShell } from "@/components/shell/AppShell";
import { S } from "@/lib/strings";
import { NO_FLASH_SCRIPT } from "@/lib/theme";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-inter" });
const mono = JetBrains_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-mono" });

const bars = [[3, 6, 16, 0.4], [8, 14, 8, 1], [13, 9, 13, 0.4], [18, 2, 20, 0.4]]
  .map(([x, y, h, o]) => `<rect x="${x}" y="${y}" width="3.5" height="${h}" rx="1" opacity="${o}"/>`).join("");
const favicon = `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect width="24" height="24" rx="4" fill="#0E1A22"/><g fill="#fff">${bars}</g></svg>`)}`;

export const metadata: Metadata = { title: S.product, description: S.subtitle, icons: { icon: favicon } };
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`dark ${inter.variable} ${mono.variable}`} suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: NO_FLASH_SCRIPT }} /></head>
      <body><AppShell>{children}</AppShell></body>
    </html>
  );
}
