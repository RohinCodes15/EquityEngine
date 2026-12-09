import type { ReactNode } from "react";
import "./globals.css";

export const metadata = {
  title: "EquityEngine",
  description: "Share surplus school equipment fairly, so every district that asks gets something.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
