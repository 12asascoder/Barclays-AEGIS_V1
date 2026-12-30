/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  ...(!process.env.NEXT_PUBLIC_STATIC && {
    headers: async () => [{ source: '/:path*', headers: [
      { key: 'X-Frame-Options', value: 'DENY' }, { key: 'X-Content-Type-Options', value: 'nosniff' }, { key: 'Referrer-Policy', value: 'no-referrer' },
    ] }],
  }),
  // Set only by build-pages.sh, for GitHub Pages
  ...(process.env.NEXT_PUBLIC_STATIC && { output: 'export', basePath: process.env.PAGES_BASE_PATH || '' }),
}
module.exports = nextConfig
