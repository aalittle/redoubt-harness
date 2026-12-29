import type { ReactNode } from "react";
import "@fontsource-variable/hanken-grotesk";
import "@fontsource-variable/newsreader/opsz.css"; // drawn for its size, so large words are finer
import "./globals.css";

export const metadata = { title: "Redoubt" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
