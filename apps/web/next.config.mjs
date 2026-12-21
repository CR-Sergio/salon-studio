/** @type {import('next').NextConfig} */
// DEC 12/11/2026 (Paso 0): la web llama a /api/v1 en su mismo origen y Next lo reenvía al core-api. Así la cookie de
// sesión es de primera parte (httpOnly + SameSite=Strict) y el navegador nunca ve el token.
const CORE_API_URL = process.env.CORE_API_URL || "http://127.0.0.1:8000";

// security-review 12/11/2026: sin incrustar el portal en otros sitios, sin adivinar tipos ni filtrar la URL completa.
// shortcut: falta la Content-Security-Policy con nonce (Next la necesita por petición); se agrega antes de producción.
const SECURITY_HEADERS = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

export default {
  reactStrictMode: true,
  // Las pruebas E2E usan otra carpeta de build para poder correr junto a `npm run dev`
  distDir: process.env.NEXT_DIST_DIR || ".next",
  // subir fotos y generar el PDF pueden tardar más que los 30 s por defecto; el core-api acepta fotos de 25 MB y PhotoBank rechaza las más pesadas antes de subirlas
  experimental: { proxyTimeout: 120_000, middlewareClientMaxBodySize: "30mb" },
  async headers() {
    return [
      { source: "/:path*", headers: SECURITY_HEADERS },
      // Páginas de enlace firmado: ni siquiera el origen sale en el Referer (Next usa el último valor de la misma cabecera)
      ...["/propuesta/:token", "/anfitrion/acceso/:token"].map((source) => ({ source, headers: [{ key: "Referrer-Policy", value: "no-referrer" }] })),
    ];
  },
  async rewrites() {
    return [
      // /api/v1/internal es solo entre servicios (ai-pipeline → core-api): no se publica por la web
      { source: "/api/v1/internal/:path*", destination: "/404" },
      { source: "/api/v1/:path*", destination: `${CORE_API_URL}/api/v1/:path*` },
    ];
  },
};
