import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Providers } from "@/components/providers";
import { NO_FLASH_SCRIPT } from "@/stores/ui";

export const metadata: Metadata = {
  title: { default: "Nagrik: public issues, together", template: "%s | Nagrik" },
  description: "Raise local issues, follow your representatives, and build public awareness across India.",
};
export const viewport: Viewport = { themeColor: [{ media: "(prefers-color-scheme: light)", color: "#f7f5f1" }, { media: "(prefers-color-scheme: dark)", color: "#111210" }] };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: NO_FLASH_SCRIPT }} />
      </head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
