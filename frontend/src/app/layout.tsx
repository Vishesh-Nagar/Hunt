import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Referral Job Hunter",
  description: "Track software openings across your connections' companies",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen antialiased" suppressHydrationWarning>
        {children}
      </body>
    </html>
  );
}
