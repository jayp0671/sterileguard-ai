import { z } from "zod";

/**
 * SG-28 (ADR-0013): Zod 4 compiles object parsers with Function() unless it is jitless. A CSP
 * without 'unsafe-eval' reports that (and blocks it once enforced). Import z from here, never
 * from "zod", so the setting is in place before the first parse.
 */
z.config({ jitless: true });

export { z };
