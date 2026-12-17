"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { API_URL, Campaign, Captions, Clip, fmtTime, getClips, Job, packageUrl, STAGES, watchJob } from "@/lib/api";
import StatusBadge from "@/components/StatusBadge";

export default function JobPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [job, setJob] = useState<Job | null>(null);
  const [clips, setClips] = useState<Clip[]>([]);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    return watchJob(id, (j) => setJob(j), () => setNotFound(true));
  }, [id]);

  useEffect(() => {
    if (job?.status === "completed") getClips(id).then(setClips).catch(() => setClips([]));
  }, [id, job?.status]);

  if (notFound) return <p>Job tidak ditemukan. <Link className="text-accent" href="/">Kembali</Link></p>;
  if (!job) return <p className="text-muted">Memuat…</p>;
  const campaign = (job.options?.campaign as Campaign | null) ?? null;

  return (
    <div className="space-y-8">
      <div className="space-y-1">
        <Link href="/" className="text-sm text-muted hover:text-foreground">← Job baru</Link>
        <div className="flex items-center gap-3">
          <h1 className="truncate text-2xl font-bold">{job.source}</h1>
          <StatusBadge status={job.status} />
        </div>
      </div>

      {campaign && <CampaignInfo campaign={campaign} />}

      {job.status !== "completed" && <Progress job={job} />}

      {job.warnings?.length > 0 && (
        <div className="rounded-lg bg-amber-500/10 px-3 py-2 text-sm text-amber-600">
          {job.warnings.map((w) => <p key={w}>{w}</p>)}
        </div>
      )}

      {job.status === "completed" && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold">{clips.length} klip, diurutkan dari hook terkuat</h2>
            <a href={packageUrl(id)}
              className="rounded-lg border border-accent px-3 py-2 text-sm font-semibold text-accent hover:bg-accent hover:text-white">
              Unduh paket ZIP (klip + caption)
            </a>
          </div>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {clips.map((c) => <ClipCard key={c.id} clip={c} />)}
          </div>
        </section>
      )}
    </div>
  );
}

function Progress({ job }: { job: Job }) {
  const current = STAGES.findIndex((s) => s.key === job.status);
  const failed = job.status === "failed";
  return (
    <section className="space-y-5 rounded-2xl border border-border bg-surface p-5">
      <ol className="grid grid-cols-6 gap-2">
        {STAGES.map((s, i) => {
          const done = !failed && i < current;
          const active = !failed && i === current;
          return (
            <li key={s.key} className="space-y-2">
              <div className="h-1.5 overflow-hidden rounded-full bg-border">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${failed ? "bg-red-500" : "bg-accent"}`}
                  style={{ width: done ? "100%" : active ? `${Math.max(job.progress * 100, 8)}%` : "0%" }}
                />
              </div>
              <p className={`text-xs ${active ? "font-semibold" : "text-muted"}`}>{s.label}</p>
            </li>
          );
        })}
      </ol>
      {failed ? (
        <div className="rounded-lg bg-red-500/10 px-3 py-2 text-sm text-red-500">
          <p className="font-medium">Proses gagal</p>
          <p className="whitespace-pre-wrap">{job.error}</p>
        </div>
      ) : (
        <p className="text-sm text-muted">{job.message || "Menunggu giliran…"}</p>
      )}
    </section>
  );
}

function ClipCard({ clip }: { clip: Clip }) {
  const score = clip.hook_score;
  const scoreColor = score >= 75 ? "bg-green-500" : score >= 50 ? "bg-amber-500" : "bg-zinc-500";
  return (
    <article className="overflow-hidden rounded-2xl border border-border bg-surface">
      <div className="relative bg-black">
        <video
          src={`${API_URL}${clip.video_url}`}
          controls
          preload="metadata"
          playsInline
          className="aspect-[9/16] w-full object-contain"
        />
        <span className={`absolute left-2 top-2 rounded-full px-2 py-0.5 text-xs font-bold text-white ${scoreColor}`}>
          🔥 {score}
        </span>
      </div>
      <div className="space-y-2 p-4">
        <h3 className="font-semibold leading-snug">{clip.title}</h3>
        <p className="text-xs text-muted">
          {fmtTime(clip.start_time)}–{fmtTime(clip.end_time)} · {Math.round(clip.duration)} detik
        </p>
        <p className="text-sm text-muted">{clip.reason}</p>
        {clip.captions && <CaptionBox captions={clip.captions} />}
        <a
          href={`${API_URL}${clip.download_url}`}
          className="block rounded-lg bg-accent px-3 py-2 text-center text-sm font-semibold text-white hover:opacity-90"
        >
          Download MP4
        </a>
      </div>
    </article>
  );
}

function CampaignInfo({ campaign }: { campaign: Campaign }) {
  return (
    <section className="space-y-1 rounded-2xl border border-border bg-surface p-4 text-sm">
      <p className="font-semibold">Kampanye: {campaign.name || "tanpa nama"}</p>
      <p className="text-muted">
        Label &quot;{campaign.disclosure}&quot;{" "}
        {campaign.disclosure_seconds > 0 ? `${campaign.disclosure_seconds} detik pertama` : "sepanjang klip"}
        {campaign.hashtags.length > 0 && ` · wajib: ${campaign.hashtags.join(" ")}`}
      </p>
      {campaign.min_views ? (
        <p className="font-medium">
          Target: minimal {campaign.min_views.toLocaleString("id-ID")} views per klip supaya dibayar.
        </p>
      ) : null}
      <p className="text-muted">
        Setelah posting, kirim link ke halaman kampanye secepatnya (banyak kampanye membatasi 30 menit).
      </p>
    </section>
  );
}

const PLATFORMS: { key: keyof Captions; label: string }[] = [
  { key: "tiktok", label: "TikTok" },
  { key: "reels", label: "Reels" },
  { key: "shorts_title", label: "Shorts judul" },
  { key: "shorts_description", label: "Shorts deskripsi" },
  { key: "x", label: "X" },
];

function CaptionBox({ captions }: { captions: Captions }) {
  const [tab, setTab] = useState<keyof Captions>("tiktok");
  const [copied, setCopied] = useState(false);
  const text = captions[tab];
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {}
  }
  return (
    <div className="space-y-2 rounded-lg border border-border p-2">
      <div className="flex flex-wrap gap-1">
        {PLATFORMS.map((p) => (
          <button key={p.key} type="button" onClick={() => setTab(p.key)}
            className={`rounded-md px-2 py-0.5 text-xs ${tab === p.key ? "bg-accent text-white" : "text-muted hover:text-foreground"}`}>
            {p.label}
          </button>
        ))}
      </div>
      <p className="whitespace-pre-wrap text-sm">{text}</p>
      <button type="button" onClick={copy} className="text-xs font-semibold text-accent">
        {copied ? "Tersalin" : "Salin caption"}
      </button>
    </div>
  );
}
