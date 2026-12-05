/// <reference lib="esnext" />
/// <reference lib="webworker" />
/**
 * Service worker (SG-32 Part B, plan §6.5).
 *
 * - Precached: built JS and CSS, fonts, icons and the /offline page.
 * - Pages always come from the network; when it is down, the /offline page is shown.
 * - API, Supabase and every other cross-origin call are never cached: no route matches them,
 *   so the browser sends them straight to the network. Forecasts, plans and shifts are
 *   department data and must not sit in a cache on a shared tablet.
 */
import type { PrecacheEntry, SerwistGlobalConfig } from "serwist";
import { CacheFirst, ExpirationPlugin, NetworkOnly, Serwist } from "serwist";

declare global {
  interface WorkerGlobalScope extends SerwistGlobalConfig {
    __SW_MANIFEST: (PrecacheEntry | string)[] | undefined;
  }
}

declare const self: ServiceWorkerGlobalScope;

const sameOrigin = (url: URL) => url.origin === self.location.origin;

const serwist = new Serwist({
  precacheEntries: self.__SW_MANIFEST,
  skipWaiting: true,
  clientsClaim: true,
  navigationPreload: false,
  runtimeCaching: [
    {
      // Hashed build output never changes under the same URL.
      matcher: ({ url }) => sameOrigin(url) && url.pathname.startsWith("/_next/static/"),
      handler: new CacheFirst({
        cacheName: "next-static",
        plugins: [new ExpirationPlugin({ maxEntries: 200, maxAgeSeconds: 30 * 24 * 60 * 60 })],
      }),
    },
    {
      matcher: ({ url }) =>
        sameOrigin(url) && /^\/(icons\/|icon\.svg$|favicon\.ico$)/.test(url.pathname),
      handler: new CacheFirst({
        cacheName: "icons",
        plugins: [new ExpirationPlugin({ maxEntries: 20 })],
      }),
    },
    {
      // Pages: network only, with the offline page as the fallback.
      matcher: ({ request, url }) => sameOrigin(url) && request.mode === "navigate",
      handler: new NetworkOnly(),
    },
  ],
  fallbacks: {
    entries: [
      {
        url: "/offline",
        matcher: ({ request }) => request.destination === "document",
      },
    ],
  },
});

serwist.addEventListeners();
