import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

/**
 * TEMPORARY (SG-28 B6): which CSP request headers reach the renderer on Vercel. Booleans only,
 * no header values. Remove once B6 is closed.
 */
export function GET(request: NextRequest) {
  const nonce = request.headers.get("x-nonce");
  const enforced = request.headers.get("content-security-policy");
  const reportOnly = request.headers.get("content-security-policy-report-only");
  return Response.json(
    {
      x_nonce: Boolean(nonce),
      csp_request_header: Boolean(enforced),
      csp_report_only_request_header: Boolean(reportOnly),
      csp_request_has_script_src: Boolean(enforced?.includes("script-src")),
      nonce_in_csp: Boolean(nonce && (enforced ?? reportOnly ?? "").includes(`'nonce-${nonce}'`)),
    },
    { headers: { "Cache-Control": "no-store" } },
  );
}
