import type { Metadata } from "next";
import { FACTORY_TITLE } from "@/lib/brand";
import { Playfair_Display, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

// Tipografía de docs/IDENTIDAD_VISUAL.md
const playfair = Playfair_Display({ subsets: ["latin"], weight: ["600"], variable: "--font-playfair" });
const jakarta = Plus_Jakarta_Sans({ subsets: ["latin"], weight: ["400", "500", "600", "700"], variable: "--font-jakarta" });

// Va en una capa de CSS: sin ella, el `font-size: 24px` de Google le gana a `text-sm`, `text-base`… y todos los íconos salen de 24 px
const ICONS_CSS =
  "https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200&display=block";

export const metadata: Metadata = { title: FACTORY_TITLE };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={`${playfair.variable} ${jakarta.variable}`}>
      <head>
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <style dangerouslySetInnerHTML={{ __html: `@import url("${ICONS_CSS}") layer(icons);` }} />
      </head>
      <body className="lining-nums">{children}</body>
    </html>
  );
}
