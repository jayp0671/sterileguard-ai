import type { MetadataRoute } from "next";

/**
 * SG-34 bug bash: /robots.txt used to redirect to sign-in (no file, and the route guard is
 * default-deny). An academic prototype should not be indexed, so every crawler is told to stay
 * out. The Trust Center stays reachable by link.
 */
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", disallow: "/" } };
}
