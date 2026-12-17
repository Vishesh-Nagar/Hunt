import type {
  Bucket,
  ConnectionInfo,
  Job,
  JobsResponse,
  ScrapeStatus,
  UserStatus,
} from "./types";

const getBaseUrl = () => {
  if (typeof window === "undefined") {
    return process.env.INTERNAL_API_URL || "http://127.0.0.1:8000";
  }
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
};

export interface JobQueryParams {
  bucket?: Bucket;
  role_tag?: string;
  company?: string;
  connection?: string;
  location?: string;
  user_status?: UserStatus | "";
  q?: string;
}

export async function fetchJobs(params: JobQueryParams = {}): Promise<JobsResponse> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value) qs.set(key, value);
  });
  const url = `${getBaseUrl()}/api/jobs${qs.toString() ? `?${qs.toString()}` : ""}`;
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to fetch jobs: ${res.status}`);
  }
  return res.json();
}

export async function fetchConnections(): Promise<ConnectionInfo[]> {
  const res = await fetch(`${getBaseUrl()}/api/connections`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to fetch connections: ${res.status}`);
  }
  return res.json();
}

export async function fetchScrapeStatus(): Promise<ScrapeStatus> {
  const res = await fetch(`${getBaseUrl()}/api/scrape/status`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to fetch scrape status: ${res.status}`);
  }
  return res.json();
}

export async function updateJobStatus(jobId: number, user_status: UserStatus): Promise<Job> {
  const res = await fetch(`${getBaseUrl()}/api/jobs/${jobId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_status }),
  });
  if (!res.ok) {
    throw new Error(`Failed to update status: ${res.status}`);
  }
  return res.json();
}

export async function triggerScrape(): Promise<{ status: string }> {
  const res = await fetch(`${getBaseUrl()}/api/scrape/run`, { method: "POST" });
  if (!res.ok) {
    throw new Error(`Failed to trigger scrape: ${res.status}`);
  }
  return res.json();
}
