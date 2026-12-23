import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Indian Investment Research",
  description: "Private investment research workspace",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
