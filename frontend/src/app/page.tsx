"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { createJob, Job, listJobs } from "@/lib/api";
import StatusBadge from "@/components/StatusBadge";

type Mode = "url" | "file";

const STYLES = [
  { value: "bold-yellow", label: "Bold kuning" },
  { value: "clean-white", label: "Putih bersih" },
  { value: "green-pop", label: "Hijau pop" },
];

export default function Home() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("url");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [language, setLanguage] = useState("auto");
  const [durMin, setDurMin] = useState(30);
  const [durMax, setDurMax] = useState(60);
  const [style, setStyle] = useState("bold-yellow");
  const [campaignOn, setCampaignOn] = useState(false);
  const [campaignName, setCampaignName] = useState("");
  const [brief, setBrief] = useState("");
  const [hashtags, setHashtags] = useState("");
  const [disclosure, setDisclosure] = useState("Iklan");
  const [disclosureSec, setDisclosureSec] = useState(3);
  const [clipCount, setClipCount] = useState(8);
  const [rate, setRate] = useState(1);
  const [minPayout, setMinPayout] = useState(2);
  const minViews = rate > 0 ? Math.round((minPayout / rate) * 1000) : 0;
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);

  useEffect(() => {
    listJobs().then(setJobs).catch(() => setJobs([]));
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (mode === "url" && !url.trim()) return setError("Tempel link YouTube dulu.");
    if (mode === "file" && !file) return setError("Pilih file video dulu.");
    if (durMin >= durMax) return setError("Durasi minimal harus lebih kecil dari maksimal.");
    const form = new FormData();
    if (mode === "url") form.append("url", url.trim());
    else form.append("file", file as File);
    form.append("language", language);
    form.append("dur_min", String(durMin));
    form.append("dur_max", String(durMax));
    form.append("style", style);
    if (campaignOn) {
      if (!brief.trim()) return setError("Tempel brief kampanye dulu.");
      form.append("mode", "campaign");
      form.append("campaign_name", campaignName);
      form.append("campaign_brief", brief);
      form.append("hashtags", hashtags);
      form.append("disclosure", disclosure);
      form.append("disclosure_seconds", String(disclosureSec));
      form.append("clip_count", String(clipCount));
      form.append("rate_per_1k", String(rate));
      form.append("min_payout", String(minPayout));
    }
    setSubmitting(true);
    try {
      const job = await createJob(form);
      router.push(`/jobs/${job.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuat job");
      setSubmitting(false);
    }
  }

  const tab = (m: Mode, label: string) => (
    <button
      type="button"
      onClick={() => setMode(m)}
      className={`flex-1 rounded-lg px-4 py-2 text-sm font-medium transition ${
        mode === m ? "bg-accent text-white" : "text-muted hover:text-foreground"
      }`}
    >
      {label}
    </button>
  );

  return (
    <div className="space-y-10">
      <section className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Buat klip viral dari video panjang</h1>
        <p className="text-muted">
          AI mencari momen paling menarik, memotongnya jadi 9:16, mengikuti wajah, dan menambahkan subtitle per kata.
        </p>
      </section>

      <form onSubmit={submit} className="space-y-5 rounded-2xl border border-border bg-surface p-5 shadow-sm">
        <div className="flex gap-1 rounded-xl border border-border p-1">
          {tab("url", "Link YouTube")}
          {tab("file", "Upload video")}
        </div>

        {mode === "url" ? (
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://www.youtube.com/watch?v=..."
            className="w-full rounded-xl border border-border bg-background px-4 py-3 outline-none focus:border-accent"
          />
        ) : (
          <label className="flex cursor-pointer flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-border bg-background px-4 py-8 text-center hover:border-accent">
            <span className="font-medium">{file ? file.name : "Klik untuk memilih video"}</span>
            <span className="text-sm text-muted">
              {file ? `${(file.size / 1024 / 1024).toFixed(1)} MB` : "MP4, MOV, MKV, atau WEBM"}
            </span>
            <input
              type="file"
              accept="video/*"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </label>
        )}

        <div className="grid gap-4 sm:grid-cols-4">
          <Field label="Bahasa">
            <select value={language} onChange={(e) => setLanguage(e.target.value)} className="input">
              <option value="auto">Deteksi otomatis</option>
              <option value="id">Indonesia</option>
              <option value="en">Inggris</option>
            </select>
          </Field>
          <Field label="Durasi min (detik)">
            <input type="number" min={5} max={170} value={durMin}
              onChange={(e) => setDurMin(Number(e.target.value))} className="input" />
          </Field>
          <Field label="Durasi maks (detik)">
            <input type="number" min={10} max={180} value={durMax}
              onChange={(e) => setDurMax(Number(e.target.value))} className="input" />
          </Field>
          <Field label="Gaya subtitle">
            <select value={style} onChange={(e) => setStyle(e.target.value)} className="input">
              {STYLES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
            </select>
          </Field>
        </div>

        <div className="space-y-4 rounded-xl border border-border p-4">
          <label className="flex cursor-pointer items-center gap-3">
            <input type="checkbox" checked={campaignOn} onChange={(e) => setCampaignOn(e.target.checked)}
              className="h-4 w-4 accent-[var(--accent)]" />
            <span className="font-medium">Mode kampanye clipping</span>
            <span className="text-sm text-muted">untuk Content Rewards, Vyro, AyoKlip, dan sejenisnya</span>
          </label>
          {campaignOn && (
            <div className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Nama kampanye">
                  <input value={campaignName} onChange={(e) => setCampaignName(e.target.value)}
                    placeholder="mis. Samsung SEA Galaxy" className="input" />
                </Field>
                <Field label="Hashtag / mention wajib">
                  <input value={hashtags} onChange={(e) => setHashtags(e.target.value)}
                    placeholder="#GalaxyAI @samsung" className="input" />
                </Field>
              </div>
              <Field label="Brief kampanye (salin dari halaman kampanye)">
                <textarea value={brief} onChange={(e) => setBrief(e.target.value)} rows={5}
                  placeholder="Pesan utama, momen yang diminta, larangan, aturan tanda iklan…" className="input" />
              </Field>
              <div className="grid gap-4 sm:grid-cols-3">
                <Field label="Teks tanda iklan">
                  <input value={disclosure} onChange={(e) => setDisclosure(e.target.value)} className="input" />
                </Field>
                <Field label="Tampil selama (detik, 0 = penuh)">
                  <input type="number" min={0} max={60} value={disclosureSec}
                    onChange={(e) => setDisclosureSec(Number(e.target.value))} className="input" />
                </Field>
                <Field label="Jumlah klip">
                  <input type="number" min={1} max={15} value={clipCount}
                    onChange={(e) => setClipCount(Number(e.target.value))} className="input" />
                </Field>
              </div>
              <div className="grid gap-4 sm:grid-cols-3">
                <Field label="Bayaran per 1.000 views ($)">
                  <input type="number" min={0} step={0.05} value={rate}
                    onChange={(e) => setRate(Number(e.target.value))} className="input" />
                </Field>
                <Field label="Minimum payout per klip ($)">
                  <input type="number" min={0} step={0.5} value={minPayout}
                    onChange={(e) => setMinPayout(Number(e.target.value))} className="input" />
                </Field>
                <div className="flex flex-col justify-end text-sm">
                  <span className="text-muted">Target views per klip</span>
                  <span className="text-lg font-semibold">{minViews.toLocaleString("id-ID")}</span>
                </div>
              </div>
              <p className="text-xs text-muted">
                Klip di bawah target views tidak dibayar. Lihat angka bayaran dan minimum payout di halaman kampanye.
              </p>
              <p className="text-xs text-muted">
                Pakai materi resmi dari kampanye. Mengunggah dan mengirim link ke kampanye tetap kamu lakukan sendiri.
              </p>
            </div>
          )}
        </div>

        {error && <p className="rounded-lg bg-red-500/10 px-3 py-2 text-sm text-red-500">{error}</p>}

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-xl bg-accent px-4 py-3 font-semibold text-white transition hover:opacity-90 disabled:opacity-50"
        >
          {submitting ? (mode === "file" ? "Mengunggah…" : "Membuat job…") : "Buat klip"}
        </button>
      </form>

      {jobs.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-semibold">Job terbaru</h2>
          <ul className="divide-y divide-border overflow-hidden rounded-2xl border border-border bg-surface">
            {jobs.map((j) => (
              <li key={j.id}>
                <Link href={`/jobs/${j.id}`} className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-background">
                  <span className="truncate text-sm">{j.source}</span>
                  <span className="flex shrink-0 items-center gap-3 text-sm text-muted">
                    {j.status === "completed" && <span>{j.clip_count} klip</span>}
                    <StatusBadge status={j.status} />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-muted">{label}</span>
      {children}
    </label>
  );
}
