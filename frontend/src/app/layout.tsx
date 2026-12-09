import type { ReactNode } from "react";
import "./globals.css";

export const metadata = {
  title: "EquityEngine: give where it's needed most",
  description: "Find the public schools near you with the most kids in need and plan your donation.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
