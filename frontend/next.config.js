/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Set only by build-pages.sh, for GitHub Pages
  ...(process.env.NEXT_PUBLIC_STATIC && { output: 'export', basePath: process.env.PAGES_BASE_PATH || '' }),
}
module.exports = nextConfig
