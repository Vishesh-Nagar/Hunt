import DashboardClient from "@/components/DashboardClient";
import { fetchConnections, fetchJobs, fetchScrapeStatus } from "@/lib/api";
import type { ConnectionInfo, JobsResponse, ScrapeStatus } from "@/lib/types";

export const dynamic = "force-dynamic";

const EMPTY_JOBS: JobsResponse = {
  items: [],
  total: 0,
  counts: { relevant: 0, on_the_border: 0, out_of_range: 0 },
};

export default async function HomePage() {
  let initialJobs = EMPTY_JOBS;
  let initialConnections: ConnectionInfo[] = [];
  let initialStatus: ScrapeStatus | null = null;
  let initialError: string | null = null;

  try {
    const [jobsRes, connsRes, statusRes] = await Promise.all([
      fetchJobs({ bucket: "relevant" }),
      fetchConnections(),
      fetchScrapeStatus(),
    ]);
    initialJobs = jobsRes;
    initialConnections = connsRes;
    initialStatus = statusRes;
  } catch {
    initialError =
      "Backend API unreachable at http://127.0.0.1:8000. Start FastAPI server to load live jobs.";
  }

  return (
    <main className="min-h-screen bg-zinc-950 text-zinc-100">
      <DashboardClient
        initialJobs={initialJobs}
        initialConnections={initialConnections}
        initialStatus={initialStatus}
        initialError={initialError}
      />
    </main>
  );
}
