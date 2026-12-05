"use client";

import { useEffect } from "react";

/**
 * Registers /sw.js (SG-32 Part B) in production builds only: `next dev` serves no worker, and
 * a stale worker would get in the way of hot reload. The worker is built by `serwist build`.
 */
export function ServiceWorkerRegister() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {
      // No worker means no offline page; the app itself works the same.
    });
  }, []);
  return null;
}
