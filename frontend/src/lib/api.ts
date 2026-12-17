export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type JobStatus =
  | "queued"
  | "downloading"
  | "transcribing"
  | "analyzing"
  | "rendering"
  | "completed"
  | "failed";

export interface Job {
  id: string;
  source: string;
  status: JobStatus;
  progress: number;
  message: string;
  error: string | null;
  options: Record<string, unknown>;
  created_at: string;
  clip_count: number;
  warnings: string[];
}

export interface Captions {
  tiktok: string;
  reels: string;
  shorts_title: string;
  shorts_description: string;
  x: string;
}

export interface Campaign {
  name: string;
  brief: string;
  disclosure: string;
  disclosure_seconds: number;
  hashtags: string[];
  clip_count: number;
  rate_per_1k?: number;
  min_payout?: number;
  min_views?: number;
}

export interface Clip {
  id: number;
  index: number;
  start_time: number;
  end_time: number;
  duration: number;
  title: string;
  hook_score: number;
  reason: string;
  video_url: string;
  download_url: string;
  captions: Captions | null;
}

export const STAGES: { key: JobStatus; label: string }[] = [
  { key: "queued", label: "Antre" },
  { key: "downloading", label: "Download" },
  { key: "transcribing", label: "Transkripsi" },
  { key: "analyzing", label: "Analisis AI" },
  { key: "rendering", label: "Render" },
  { key: "completed", label: "Selesai" },
];

export const FINAL: JobStatus[] = ["completed", "failed"];

async function parse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join(", ");
    } catch {}
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function createJob(form: FormData): Promise<Job> {
  return parse(await fetch(`${API_URL}/api/jobs`, { method: "POST", body: form }));
}

export async function getJob(id: string): Promise<Job> {
  return parse(await fetch(`${API_URL}/api/jobs/${id}`, { cache: "no-store" }));
}

export async function listJobs(): Promise<Job[]> {
  return parse(await fetch(`${API_URL}/api/jobs?limit=10`, { cache: "no-store" }));
}

export async function getClips(id: string): Promise<Clip[]> {
  return parse(await fetch(`${API_URL}/api/jobs/${id}/clips`, { cache: "no-store" }));
}

/** Ikuti progres lewat SSE; fallback ke polling kalau SSE gagal. Kembalikan fungsi untuk berhenti. */
export function watchJob(id: string, onUpdate: (job: Job) => void, onMissing?: () => void): () => void {
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const poll = async () => {
    if (stopped) return;
    try {
      const job = await getJob(id);
      onUpdate(job);
      if (FINAL.includes(job.status)) return;
    } catch (err) {
      if (err instanceof Error && err.message.includes("tidak ditemukan")) {
        onMissing?.();
        return;
      }
    }
    timer = setTimeout(poll, 1500);
  };

  if (typeof EventSource === "undefined") {
    poll();
    return () => { stopped = true; clearTimeout(timer); };
  }
  const es = new EventSource(`${API_URL}/api/jobs/${id}/events`);
  es.addEventListener("status", (e) => onUpdate(JSON.parse((e as MessageEvent).data)));
  es.addEventListener("end", () => es.close());
  es.onerror = () => {
    es.close();
    if (!stopped) poll();
  };
  return () => { stopped = true; es.close(); clearTimeout(timer); };
}

export function packageUrl(id: string): string {
  return `${API_URL}/api/jobs/${id}/package`;
}

export function fmtTime(s: number): string {
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, "0")}`;
}
