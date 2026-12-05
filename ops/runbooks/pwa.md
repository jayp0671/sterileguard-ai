# Offline PWA (SG-32 Part B)

SterileGuard installs as an app and has an offline page and an offline queue for shift logs.
It does **not** work fully offline: forecasts, plans and shifts are department data and are
never stored in a browser cache.

## What is where

| Piece | File |
|---|---|
| Manifest (start `/app`, `display: standalone`, icons) | `apps/web/public/manifest.webmanifest` |
| Service worker source | `apps/web/src/sw/sw.ts` (own `tsconfig.json`, webworker types) |
| Service worker build | `apps/web/serwist.config.mjs`; `pnpm build` runs `next build && serwist build serwist.config.mjs` |
| Built worker (gitignored) | `apps/web/public/sw.js` |
| Registration (production only) | `apps/web/src/components/service-worker.tsx` |
| Offline page | `apps/web/src/app/offline/page.tsx` (`/offline`) |
| Shift outbox (IndexedDB, idb-keyval) | `apps/web/src/lib/offline-outbox.ts` |
| Sync and "Offline, will sync" badge | `apps/web/src/components/shell/offline-sync.tsx` |
| Install app (user menu) | `apps/web/src/hooks/use-install-prompt.ts` |
| Tests | `offline-outbox.test.ts`, `offline-sync.test.tsx`, `e2e/visual/pwa.spec.ts` |

## Caching rules

- Precached: hashed `/_next/static` files, icons and `/offline`. Prerendered pages are left out
  (`precachePrerendered: false`).
- Pages are network-only. If a page cannot load, the `/offline` page is shown.
- Requests to the API, Supabase and every other origin match no route, so the browser sends
  them straight to the network. `e2e/visual/pwa.spec.ts` checks that no cached URL is
  cross-origin or under `/app`.
- The CSP allows `worker-src 'self'` and `manifest-src 'self'`. Without them,
  `'strict-dynamic'` blocks the worker once `CSP_MODE=enforce`.

## Offline shift logs

1. The form keeps every change in `localStorage`, as before (SG-20).
2. If a server save fails on the network, the latest version is queued in IndexedDB
   (`sterileguard` / `shift-outbox`), one entry per department, with a new
   `Idempotency-Key`.
3. `OfflineSync` in the app bar sends the queue in three cases: on load, on the `online`
   event, and every minute. A lost response is retried with the same key, so the API replays
   its stored answer instead of creating a second shift. A problem response (4xx) is final:
   the entry is dropped and a toast tells the person to check the form.
4. While anything waits, or the device is offline, the app bar shows "Offline, will sync".

Submitting for approval still needs a connection.

## Check it by hand

1. `pnpm --filter @sg/web build && pnpm --filter @sg/web start`, then open http://localhost:3000.
2. In DevTools, open Application, then Service workers: `sw.js` should be activated. Open
   Manifest: there should be no errors.
3. In DevTools, open Network and tick Offline, then open any page: you should see the offline page.
4. Signed in, open Log a shift, go offline and enter an overtime value. The app bar should show
   "Offline, will sync". Go back online: within a few seconds a "Synced" toast appears and the
   draft is in Shift history.

## Turning it off

Delete the `<ServiceWorkerRegister />` line in `apps/web/src/app/layout.tsx` and redeploy.
Browsers that already installed the worker keep it until it is replaced. To remove it at once,
ship a `sw.ts` that calls `self.registration.unregister()`.
