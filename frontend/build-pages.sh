#!/bin/sh
# Builds the product page alone as static files in out/. Works on a copy, because
# the signed-in pages need the API and can't be exported.
set -e
cd "$(dirname "$0")"
rm -rf .pages out
mkdir -p .pages/app
cp -R components lib styles types ./*.js ./*.json next-env.d.ts .pages/
cp app/page.tsx app/layout.tsx app/icon.svg .pages/app/
ln -s ../node_modules .pages/node_modules
(cd .pages && NEXT_PUBLIC_STATIC=1 NEXT_TELEMETRY_DISABLED=1 npx next build)
mv .pages/out out
rm -rf .pages
