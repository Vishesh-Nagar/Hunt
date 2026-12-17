export type Bucket = "relevant" | "on_the_border" | "out_of_range";

export type UserStatus =
  | "new"
  | "saved"
  | "asked_referral"
  | "applied"
  | "ignored";

export interface JobConnection {
  name: string;
  relation: string;
  notes: string;
}

export interface Job {
  id: number;
  company_id: number;
  company_name: string;
  title: string;
  job_url: string;
  location: string;
  role_tags: string[];
  bucket: Bucket;
  classification_reason: string;
  posted_at: string | null;
  first_seen_at: string;
  user_status: UserStatus;
  connections: JobConnection[];
}

export interface JobsResponse {
  items: Job[];
  total: number;
  counts: Record<Bucket, number>;
}

export interface ConnectionInfo {
  id: number;
  name: string;
  relation: string;
  company_id: number;
  company_name: string;
  portal_url: string;
  ats_type: string;
  notes: string;
  last_scraped_at: string | null;
  last_status: string;
  last_error: string | null;
}

export interface ScrapeStatus {
  is_running: boolean;
  last_run: {
    id: number;
    started_at: string;
    finished_at: string | null;
    companies_checked: number;
    new_jobs_found: number;
    errors_count: number;
  } | null;
  companies_count: number;
  connections_count: number;
}
