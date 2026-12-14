import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "verity — Editorial Study & Writing Workspace",
  description:
    "Ask notes, take source-locked practice quizzes, flip flashcards, build exam study sheets, and refine drafts in a quiet, editorial workspace.",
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
          href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@500;600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="min-h-screen bg-canvas text-ink font-body antialiased selection:bg-sage-soft selection:text-ink">
        {children}
      </body>
    </html>
  );
}
