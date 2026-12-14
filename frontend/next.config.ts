import type { NextConfig } from "next";

const isStaticReplay = process.env.NEXT_PUBLIC_REPLAY_MODE === "true";

const nextConfig: NextConfig = {
  output: isStaticReplay ? "export" : undefined,
  // Keep static replay builds separate so they never clobber the running `npm run dev` cache
  distDir: isStaticReplay ? ".next-replay" : ".next",
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
