import { startMock } from "./mock-backend";

/** Start the mock Supabase and API for the run; Playwright calls the returned teardown. */
export default async function globalSetup() {
  return startMock();
}
