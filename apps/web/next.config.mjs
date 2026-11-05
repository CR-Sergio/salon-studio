/** @type {import('next').NextConfig} */
export default {
  reactStrictMode: true,
  // Las pruebas E2E usan otra carpeta de build para poder correr junto a `npm run dev`
  distDir: process.env.NEXT_DIST_DIR || ".next",
};
