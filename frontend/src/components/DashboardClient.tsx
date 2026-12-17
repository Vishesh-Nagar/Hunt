"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Briefcase,
  Building2,
  ExternalLink,
  Filter,
  RefreshCw,
  Search,
  Users,
  X,
} from "lucide-react";
import {
  fetchConnections,
  fetchJobs,
  fetchScrapeStatus,
  triggerScrape,
  updateJobStatus,
} from "@/lib/api";
import type {
  Bucket,
  ConnectionInfo,
  Job,
  JobsResponse,
  ScrapeStatus,
  UserStatus,
} from "@/lib/types";

const ROLE_OPTIONS = [
  "SDE",
  "SE",
  "AI Eng",
  "Backend",
  "Frontend",
  "Fullstack",
  "Java Backend",
];

const STATUS_OPTIONS: { value: UserStatus; label: string }[] = [
  { value: "new", label: "New" },
  { value: "saved", label: "Saved" },
  { value: "asked_referral", label: "Asked Referral" },
  { value: "applied", label: "Applied" },
  { value: "ignored", label: "Ignored" },
];

const BUCKET_META: { key: Bucket; label: string; badgeClass: string }[] = [
  {
    key: "relevant",
    label: "Relevant",
    badgeClass: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  },
  {
    key: "on_the_border",
    label: "On the Border",
    badgeClass: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  },
  {
    key: "out_of_range",
    label: "Out of Range",
    badgeClass: "bg-zinc-500/15 text-zinc-400 border-zinc-600/40",
  },
];

interface Props {
  initialJobs: JobsResponse;
  initialConnections: ConnectionInfo[];
  initialStatus: ScrapeStatus | null;
  initialError?: string | null;
}

export default function DashboardClient({
  initialJobs,
  initialConnections,
  initialStatus,
  initialError = null,
}: Props) {
  const [bucket, setBucket] = useState<Bucket>("relevant");
  const [jobsData, setJobsData] = useState<JobsResponse>(initialJobs);
  const [connections, setConnections] = useState<ConnectionInfo[]>(initialConnections);
  const [scrapeStatus, setScrapeStatus] = useState<ScrapeStatus | null>(initialStatus);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(initialError);

  const [roleTag, setRoleTag] = useState("");
  const [company, setCompany] = useState("");
  const [connectionFilter, setConnectionFilter] = useState("");
  const [location, setLocation] = useState("");
  const [userStatusFilter, setUserStatusFilter] = useState<UserStatus | "">("");
  const [search, setSearch] = useState("");
  const [showConnectionsDrawer, setShowConnectionsDrawer] = useState(false);

  const loadJobs = useCallback(
    async (targetBucket: Bucket = bucket) => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetchJobs({
          bucket: targetBucket,
          role_tag: roleTag || undefined,
          company: company || undefined,
          connection: connectionFilter || undefined,
          location: location || undefined,
          user_status: userStatusFilter || undefined,
          q: search || undefined,
        });
        setJobsData(res);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load jobs");
      } finally {
        setLoading(false);
      }
    },
    [bucket, roleTag, company, connectionFilter, location, userStatusFilter, search]
  );

  useEffect(() => {
    const timer = setTimeout(() => {
      loadJobs(bucket);
    }, 180);
    return () => clearTimeout(timer);
  }, [bucket, roleTag, company, connectionFilter, location, userStatusFilter, search, loadJobs]);

  const handleRefreshScrape = async () => {
    try {
      await triggerScrape();
      const status = await fetchScrapeStatus();
      setScrapeStatus(status);
      // Poll briefly until scrape completes
      const interval = setInterval(async () => {
        try {
          const next = await fetchScrapeStatus();
          setScrapeStatus(next);
          if (!next.is_running) {
            clearInterval(interval);
            await loadJobs(bucket);
            setConnections(await fetchConnections());
          }
        } catch {
          clearInterval(interval);
        }
      }, 2500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start scrape");
    }
  };

  const handleStatusChange = async (job: Job, nextStatus: UserStatus) => {
    try {
      const updated = await updateJobStatus(job.id, nextStatus);
      setJobsData((prev) => ({
        ...prev,
        items: prev.items.map((item) => (item.id === updated.id ? updated : item)),
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status");
    }
  };

  const formatDate = (iso: string | null) => {
    if (!iso) return "Recently seen";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
      timeZone: "UTC",
    });
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
      {/* Header */}
      <header className="flex flex-col gap-4 border-b border-zinc-800 pb-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="flex items-center gap-2.5 text-2xl font-semibold tracking-tight text-white">
            <Briefcase className="h-6 w-6 text-emerald-400" />
            Referral Job Hunter
          </h1>
          <p className="mt-1 text-sm text-zinc-400">
            0–2 YoE Software Roles across{" "}
            <span className="text-zinc-200">{scrapeStatus?.companies_count ?? 0}</span> companies &{" "}
            <span className="text-zinc-200">{scrapeStatus?.connections_count ?? 0}</span> connections
            {scrapeStatus?.last_run?.finished_at && (
              <> · Last sync {formatDate(scrapeStatus.last_run.finished_at)}</>
            )}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setShowConnectionsDrawer(true)}
            className="inline-flex items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-900 px-3.5 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-800"
          >
            <Users className="h-4 w-4 text-zinc-400" />
            Connections ({connections.length})
          </button>

          <button
            type="button"
            onClick={handleRefreshScrape}
            disabled={scrapeStatus?.is_running}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${scrapeStatus?.is_running ? "animate-spin" : ""}`} />
            {scrapeStatus?.is_running ? "Scraping..." : "Refresh Jobs"}
          </button>
        </div>
      </header>

      {error && (
        <div className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      {/* Bucket Tabs */}
      <div className="mt-5 flex flex-wrap items-center gap-2">
        {BUCKET_META.map((tab) => {
          const active = bucket === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              onClick={() => setBucket(tab.key)}
              className={`inline-flex items-center gap-2 rounded-lg border px-4 py-2 text-sm font-medium transition ${
                active
                  ? "border-zinc-500 bg-zinc-800 text-white"
                  : "border-zinc-800 bg-zinc-900/60 text-zinc-400 hover:border-zinc-700 hover:text-zinc-200"
              }`}
            >
              <span>{tab.label}</span>
              <span className={`rounded-full border px-2 py-0.5 text-xs ${tab.badgeClass}`}>
                {jobsData.counts[tab.key] ?? 0}
              </span>
            </button>
          );
        })}
      </div>

      {/* Filters */}
      <div className="mt-4 grid grid-cols-1 gap-3 rounded-xl border border-zinc-800 bg-zinc-900/50 p-4 sm:grid-cols-2 lg:grid-cols-6">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search title, company, reason..."
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 py-2 pl-9 pr-3 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-emerald-500 focus:outline-none"
          />
        </div>

        <select
          value={roleTag}
          onChange={(e) => setRoleTag(e.target.value)}
          className="rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
        >
          <option value="">All Roles</option>
          {ROLE_OPTIONS.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>

        <input
          type="text"
          value={company}
          onChange={(e) => setCompany(e.target.value)}
          placeholder="Company..."
          className="rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-emerald-500 focus:outline-none"
        />

        <input
          type="text"
          value={connectionFilter}
          onChange={(e) => setConnectionFilter(e.target.value)}
          placeholder="Connection name..."
          className="rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-emerald-500 focus:outline-none"
        />

        <div className="flex gap-2">
          <select
            value={userStatusFilter}
            onChange={(e) => setUserStatusFilter(e.target.value as UserStatus | "")}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
          >
            <option value="">All Statuses</option>
            {STATUS_OPTIONS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>

          {(roleTag || company || connectionFilter || location || userStatusFilter || search) && (
            <button
              type="button"
              onClick={() => {
                setRoleTag("");
                setCompany("");
                setConnectionFilter("");
                setLocation("");
                setUserStatusFilter("");
                setSearch("");
              }}
              title="Clear filters"
              className="rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 text-zinc-400 hover:text-white"
            >
              <Filter className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Job List */}
      <div className="mt-5 space-y-3">
        {loading && jobsData.items.length === 0 ? (
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-10 text-center text-sm text-zinc-400">
            Loading openings...
          </div>
        ) : jobsData.items.length === 0 ? (
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-10 text-center text-sm text-zinc-400">
            No jobs in this bucket match your filters. Click <strong>Refresh Jobs</strong> to scrape{" "}
            <code className="rounded bg-zinc-800 px-1.5 py-0.5 text-zinc-200">
              data/connections.csv
            </code>
            .
          </div>
        ) : (
          jobsData.items.map((job) => (
            <div
              key={job.id}
              className="flex flex-col justify-between gap-4 rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 transition hover:border-zinc-700 sm:flex-row sm:items-center"
            >
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <a
                    href={job.job_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 text-base font-medium text-white hover:text-emerald-400"
                  >
                    {job.title}
                    <ExternalLink className="h-3.5 w-3.5 text-zinc-500" />
                  </a>
                  {job.role_tags.map((tag) => (
                    <span
                      key={tag}
                      className="rounded-md bg-zinc-800 px-2 py-0.5 text-xs font-medium text-zinc-300"
                    >
                      {tag}
                    </span>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-zinc-400">
                  <span className="inline-flex items-center gap-1 font-medium text-zinc-200">
                    <Building2 className="h-3.5 w-3.5 text-zinc-500" />
                    {job.company_name}
                  </span>
                  {job.location && <span>{job.location}</span>}
                  <span>Posted: {formatDate(job.posted_at || job.first_seen_at)}</span>
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  {job.connections.map((c, idx) => (
                    <span
                      key={`${c.name}-${idx}`}
                      title={c.notes || c.relation}
                      className="inline-flex items-center gap-1 rounded-full border border-sky-500/30 bg-sky-500/10 px-2.5 py-0.5 text-xs text-sky-300"
                    >
                      <Users className="h-3 w-3" />
                      {c.name} ({c.relation})
                    </span>
                  ))}
                  {job.classification_reason && (
                    <span className="text-xs text-zinc-500">· {job.classification_reason}</span>
                  )}
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-2.5">
                <select
                  value={job.user_status}
                  onChange={(e) => handleStatusChange(job, e.target.value as UserStatus)}
                  className="rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs font-medium text-zinc-200 focus:border-emerald-500 focus:outline-none"
                >
                  {STATUS_OPTIONS.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </select>

                <a
                  href={job.job_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20"
                >
                  Open Job
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Connections Drawer */}
      {showConnectionsDrawer && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs">
          <div className="flex h-full w-full max-w-lg flex-col border-l border-zinc-800 bg-zinc-950 p-6">
            <div className="flex items-center justify-between border-b border-zinc-800 pb-4">
              <div>
                <h2 className="text-lg font-semibold text-white">Connections & Portals</h2>
                <p className="text-xs text-zinc-400">Synced from data/connections.csv</p>
              </div>
              <button
                type="button"
                onClick={() => setShowConnectionsDrawer(false)}
                className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="mt-4 flex-1 space-y-3 overflow-y-auto pr-1">
              {connections.map((c) => (
                <div
                  key={c.id}
                  className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-3.5 text-sm"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-white">
                      {c.name}{" "}
                      <span className="text-xs font-normal text-zinc-400">({c.relation})</span>
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs ${
                        c.last_status === "ok"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : c.last_status === "error"
                          ? "bg-red-500/15 text-red-300"
                          : "bg-zinc-800 text-zinc-400"
                      }`}
                    >
                      {c.last_status} ({c.ats_type})
                    </span>
                  </div>
                  <div className="mt-1 text-xs text-zinc-300">{c.company_name}</div>
                  <a
                    href={c.portal_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-flex items-center gap-1 text-xs text-emerald-400 hover:underline"
                  >
                    {c.portal_url}
                    <ExternalLink className="h-3 w-3" />
                  </a>
                  {c.notes && <p className="mt-1.5 text-xs text-zinc-400">{c.notes}</p>}
                  {c.last_error && (
                    <p className="mt-1.5 text-xs text-red-400">Error: {c.last_error}</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
