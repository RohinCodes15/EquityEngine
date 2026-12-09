import type { ReactNode } from "react";

export const metadata = {
  title: "EquityEngine",
  description: "School resource redistribution and procurement optimization",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
