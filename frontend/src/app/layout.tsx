import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VERITY — Evidence-First Claim Verification & Source Reader",
  description:
    "Traceable, verifiable AI claim auditing with exact character-offset provenance, counter-evidence retrieval, deterministic gates, and calibrated NLI verdicts.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,500;0,8..60,600;1,8..60,400&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="min-h-screen bg-light-surface text-light-on-surface font-body antialiased selection:bg-ios-blue-tint selection:text-ios-blue-text">
        {children}
      </body>
    </html>
  );
}
