import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";
import { withSentryConfig } from "@sentry/nextjs/config";

// next-intl résout la locale dynamiquement via `i18n/request.ts` (cookie + Accept-Language),
// pas via préfixe d'URL — l'app reste sur des routes sans `[locale]`.
const withNextIntl = createNextIntlPlugin("./i18n/request.ts");

const isProd = process.env.NODE_ENV === "production";

function buildCspDirectives(frameAncestors: string) {
  return [
    "default-src 'self'",
    // Next.js injecte du script inline pour l'hydratation. Sans nonce, 'unsafe-inline' est requis.
    // À l'avenir : migrer vers nonce via middleware si on durcit encore.
    // google.com + gstatic.com requis par reCAPTCHA v3 (badge + scoring).
    "script-src 'self' 'unsafe-inline' https://www.google.com https://www.gstatic.com",
    // Tailwind/shadcn injectent du style — 'unsafe-inline' nécessaire pour les styled-jsx Next.
    "style-src 'self' 'unsafe-inline'",
    // Médias servis via bucket S3 privé OVH (URLs signées HTTPS) + data:/blob: pour previews uploads.
    "img-src 'self' data: blob: https:",
    "font-src 'self' data:",
    // Le client ne parle qu'à son propre origin (proxies /api/*). Aucune fetch directe vers Django.
    // google.com requis par reCAPTCHA pour le scoring XHR.
    "connect-src 'self' https://www.google.com",
    // reCAPTCHA charge son iframe depuis google.com (badge + challenge éventuel).
    "frame-src https://www.google.com",
    `frame-ancestors ${frameAncestors}`,
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
  ];
}

const cspDirectives = buildCspDirectives("'none'");
// Les pages publiques /boutique/* peuvent être affichées en iframe par
// l'aperçu de l'éditeur (même origine uniquement).
const cspDirectivesBoutique = buildCspDirectives("'self'");

const securityHeaders = [
  // HSTS — force HTTPS pour 2 ans, inclut sous-domaines, éligible preload list.
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains; preload" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // Désactive caméra/micro/géoloc par défaut. Réactiver ponctuellement pour le module IA (V6).
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), interest-cohort=()",
  },
  { key: "X-DNS-Prefetch-Control", value: "off" },
];

if (isProd) {
  securityHeaders.push({
    key: "Content-Security-Policy",
    value: cspDirectives.join("; "),
  });
}

// Headers spécifiques aux routes /boutique/* : autorise l'embedding same-origin
// pour l'aperçu live dans l'éditeur de page.
const boutiqueHeaders = securityHeaders
  .filter((h) => h.key !== "X-Frame-Options" && h.key !== "Content-Security-Policy")
  .concat({ key: "X-Frame-Options", value: "SAMEORIGIN" });

if (isProd) {
  boutiqueHeaders.push({
    key: "Content-Security-Policy",
    value: cspDirectivesBoutique.join("; "),
  });
}

const nextConfig: NextConfig = {
  output: "standalone",
  // Masque l'en-tête `X-Powered-By: Next.js` (fingerprinting).
  poweredByHeader: false,
  // Typecheck et lint sont lancés en dev/CI avant chaque commit.
  // Les rejouer pendant `next build` sature la RAM du VPS et fait swap pendant ~45 min.
  typescript: { ignoreBuildErrors: true },
  // Serveur de dev uniquement : l'audit Playwright (service compose `e2e`) ouvre
  // le frontend sous le nom d'hôte « frontend » ; sans cela le rechargement à chaud est bloqué.
  allowedDevOrigins: ["frontend"],
  // Anciennes pages du stock (liens enregistrés) : la query string est transmise.
  async redirects() {
    return [
      { source: "/stock/add", destination: "/stock/entree", permanent: false },
      { source: "/stock/in", destination: "/stock/entree", permanent: false },
      { source: "/stock/out", destination: "/stock/sortie", permanent: false },
      { source: "/stock/import-invoice", destination: "/stock/entree?mode=facture", permanent: false },
    ];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: securityHeaders,
      },
      // Polices (publiques, empreinte dans le nom) : lisibles depuis l'aperçu de la vitrine,
      // une iframe sandboxée sans `allow-same-origin` dont l'origine est opaque (`null`).
      {
        source: "/_next/static/media/:path*",
        headers: [{ key: "Access-Control-Allow-Origin", value: "*" }],
      },
      // Plus spécifique en dernier : override les headers de frame pour autoriser
      // l'iframe same-origin (utilisé par l'aperçu de l'éditeur de vitrine).
      {
        source: "/boutique/:path*",
        headers: boutiqueHeaders,
      },
      // Lien de partage d'un document (lot 11) : le jeton est dans le chemin, aucun référent n'est transmis.
      {
        source: "/d/:token",
        headers: [{ key: "Referrer-Policy", value: "no-referrer" }],
      },
    ];
  },
};

// Sentry (instrumentation*.ts, lib/sentry.ts) : inactif sans NEXT_PUBLIC_SENTRY_DSN.
export default withSentryConfig(withNextIntl(nextConfig), {
  // Tunnel same-origin : les bloqueurs de publicité laissent passer les événements, la CSP
  // reste en connect-src 'self'. Route fixe, exclue de la matcher de proxy.ts.
  tunnelRoute: "/relais",
  // Pas d'envoi des source maps tant qu'aucun jeton Sentry n'est fourni au CI.
  sourcemaps: { disable: true },
  telemetry: false,
  silent: true,
});
