# Clipper frontend (Next.js)

```bash
cp .env.example .env.local   # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev                  # http://localhost:3000
```
Halaman: `/` (input link YouTube / upload + pengaturan, daftar job) dan `/jobs/[id]` (progres real-time via SSE, galeri klip, preview, download).
