import type { NextConfig } from "next";

const isStaticReplay = process.env.NEXT_PUBLIC_REPLAY_MODE === "true";
const backendOrigin =
  process.env.NEXT_PUBLIC_API_URL?.trim().replace(/\/+$/, "") ||
  "http://localhost:8000";

const nextConfig: NextConfig = {
  output: isStaticReplay ? "export" : undefined,
  // Keep static replay builds separate so they never clobber the running `npm run dev` cache
  distDir: isStaticReplay ? ".next-replay" : ".next",
  images: {
    unoptimized: true,
  },
  ...(isStaticReplay
    ? {}
    : {
        async rewrites() {
          return [
            {
              source: "/backend/:path*",
              destination: `${backendOrigin}/:path*`,
            },
          ];
        },
      }),
};

export default nextConfig;
