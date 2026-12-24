import type { NextConfig } from "next";

// Where FastAPI listens. The browser never talks to it directly: /api/* is rewritten (proxied)
// through this server, so the session cookie is first-party and no CORS is needed.
const apiOrigin = (process.env.API_ORIGIN ?? "http://localhost:8000").replace(/\/+$/, "");
if (!/^https?:\/\//.test(apiOrigin)) {
  throw new Error("API_ORIGIN must start with http:// or https://");
}

const nextConfig: NextConfig = {
  // The Docker image (web/Dockerfile) sets NEXT_OUTPUT=standalone; `npm run start` keeps the default.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  // The dark side rail owns the bottom-left corner; keep the dev badge clear of it.
  devIndicators: { position: "bottom-right" },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiOrigin}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "same-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default nextConfig;
