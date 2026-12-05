// @ts-check
// SG-32 Part B: the service worker is built after `next build` (Serwist configurator mode,
// which works with Turbopack). Only static assets and the offline page are precached:
// prerendered pages are left out so nothing a signed-in person saw is kept on the device.
import { spawnSync } from "node:child_process";
import { serwist } from "@serwist/next/config";

const revision =
  spawnSync("git", ["rev-parse", "HEAD"], { encoding: "utf-8" }).stdout?.trim() ||
  crypto.randomUUID();

export default serwist({
  swSrc: "src/sw/sw.ts",
  swDest: "public/sw.js",
  precachePrerendered: false,
  additionalPrecacheEntries: [{ url: "/offline", revision }],
});
