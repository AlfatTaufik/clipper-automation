import { JobStatus } from "@/lib/api";

const LABEL: Record<JobStatus, string> = {
  queued: "Antre",
  downloading: "Download",
  transcribing: "Transkripsi",
  analyzing: "Analisis AI",
  rendering: "Render",
  completed: "Selesai",
  failed: "Gagal",
};

export default function StatusBadge({ status }: { status: JobStatus }) {
  const color =
    status === "completed"
      ? "bg-green-500/15 text-green-600 dark:text-green-400"
      : status === "failed"
        ? "bg-red-500/15 text-red-600 dark:text-red-400"
        : "bg-accent/15 text-accent";
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${color}`}>{LABEL[status]}</span>;
}
