/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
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
