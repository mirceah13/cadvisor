/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: 'standalone',

  // Next.js would otherwise write an AGENTS.md into the project on every start
  agentRules: false,
  experimental: {
    agentUpgrade: false,
  },

  env: {
    NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL,
    NEXT_PUBLIC_APP_NAME: process.env.NEXT_PUBLIC_APP_NAME,
    NEXT_PUBLIC_APP_URL: process.env.NEXT_PUBLIC_APP_URL,
  },
  
  // Removed rewrites - we call the API directly with dynamic URL resolution
  // This prevents build-time URL hardcoding issues with Docker networking
};

module.exports = nextConfig;
