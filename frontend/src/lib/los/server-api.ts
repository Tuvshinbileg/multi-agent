// Reads for server components. With NEXT_PUBLIC_API_BASE_URL set they call the FastAPI backend through
// api.ts; in mock mode there is no origin to fetch the relative /api/mock URLs from, so they call the
// same functions the mock routes serve (lib/mock/applications.ts), returning the identical shapes.
// Server-only: importing this from a client component would pull the fixtures into the bundle.
import * as api from "./api";
import type { ApplicationDetail, ApplicationList, ApplicationQuery, Portfolio } from "./domain";

const mock = () => import("@/lib/mock/applications");

export async function listApplications(query: ApplicationQuery = {}): Promise<ApplicationList> {
  return api.USE_MOCK ? (await mock()).searchApplications(query) : api.listApplications(query);
}

export async function getApplication(id: number): Promise<ApplicationDetail | null> {
  return api.USE_MOCK ? (await mock()).getApplicationDetail(id) : api.getApplication(id);
}

export async function getPortfolio(months = 6): Promise<Portfolio> {
  return api.USE_MOCK ? (await mock()).getPortfolio(months) : api.getPortfolio(months);
}
