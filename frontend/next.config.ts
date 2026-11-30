import type { NextConfig } from "next";

import { buildCsp } from "./lib/csp";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // The Lab page merged into the home sandbox (D165); old links keep working.
  async redirects() {
    return [{ source: "/lab", destination: "/", permanent: false }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          {
            key: "Content-Security-Policy",
            value: buildCsp({
              apiBase: process.env.NEXT_PUBLIC_API_BASE,
              dev: process.env.NODE_ENV !== "production",
            }),
          },
        ],
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
