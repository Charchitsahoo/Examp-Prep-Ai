import type { NextConfig } from "next";

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // The proxy truncates bodies at 10 MB by default. Keep this above MAX_UPLOAD_MB.
  // A chat answer can wait on several model calls.
  experimental: { proxyClientMaxBodySize: "27mb", proxyTimeout: 300_000 },
  // Proxy the API through this origin so the session cookie stays first-party.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/:path*` }];
  },
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
};

export default nextConfig;
