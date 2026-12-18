import type { Metadata, Viewport } from "next";
import "./globals.css";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#FAF9F6",
};

export const metadata: Metadata = {
  metadataBase: new URL("https://verity-alpha-wheat.vercel.app"),
  title: "verity — Editorial Study & Writing Workspace",
  description:
    "Ask notes, take source-locked practice quizzes, flip spaced-repetition flashcards, grade recall with Feynman mode, and refine drafts in a quiet editorial workspace.",
  openGraph: {
    title: "verity — Editorial Study & Writing Workspace",
    description:
      "Every answer, practice quiz, and flashcard grounded in your exact class readings.",
    images: ["/email-hero.jpg"],
  },
  twitter: {
    card: "summary_large_image",
    title: "verity — Editorial Study & Writing Workspace",
    description:
      "Every answer, practice quiz, and flashcard grounded in your exact class readings.",
    images: ["/email-hero.jpg"],
  },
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
