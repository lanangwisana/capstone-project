# Panduan Menjalankan & Deploy Backend Dalina (`esalab.tech`)

Dokumen ini berisi panduan singkat untuk lingkungan **Development (Laptop)** dan **Production (VPS Hostinger)**.

---

## 1. Lingkungan Development (Laptop)

1. Salin file `.env.example` menjadi `.env`:
   ```bash
   cp .env.example .env
   ```
2. Jalankan PostgreSQL dan Backend API via Docker Compose:
   ```bash
   docker compose up -d --build
   ```
   - API aktif di: `http://localhost:8000`
   - Swagger UI: `http://localhost:8000/docs`
   - PostgreSQL Dev terekspos di port `5433` (tidak bentrok dengan PostgreSQL lokal di port `5432`).
3. Login awal di `/docs` menggunakan `ADMIN_EMAIL` dan `ADMIN_PASSWORD` yang ada di `.env`.

---

## 2. Lingkungan Production (VPS Hostinger — untuk Adam)

### A. Persiapan Awal di VPS (Ubuntu/Debian)
1. Jika Docker & Docker Compose belum terpasang:
   ```bash
   curl -fsSL https://get.docker.com | sh
   sudo usermod -aG docker $USER
   ```
   *(Logout lalu login SSH kembali agar grup `docker` aktif, lalu cek dengan `docker compose version`.)*

2. Arahkan DNS domain di panel Hostinger:
   - Buat **A Record** untuk subdomain API, misalnya `api.esalab.tech` → IP publik VPS.

3. Clone repository dan masuk ke folder proyek:
   ```bash
   git clone <URL_REPO_GIT> BE-sistem-analitik
   cd BE-sistem-analitik
   ```

4. Buat file `.env` khusus Production:
   ```bash
   cp .env.example .env
   nano .env
   ```
   Pastikan mengubah bagian berikut dengan nilai Production yang kuat:
   - `POSTGRES_PASSWORD` & `DATABASE_URL` (gunakan password acak yang kuat)
   - `JWT_SECRET` (gunakan string acak minimal 32 karakter, mis. hasil `openssl rand -hex 32`)
   - `CORS_ORIGINS=https://esalab.tech,https://www.esalab.tech,https://<domain-vercel-anda>.vercel.app`
   - `ADMIN_EMAIL` & `ADMIN_PASSWORD` (password admin produksi yang kuat)

5. Jalankan container Production:
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   ```
   API akan berjalan di `127.0.0.1:8000` (tidak langsung dibuka ke publik sebelum lewat HTTPS), dan migrasi tabel database (`alembic upgrade head`) berjalan otomatis saat container menyala.

---

### B. Pasang HTTPS untuk `api.esalab.tech` (Reverse Proxy)

Karena frontend Next.js di Vercel memakai HTTPS, backend API **wajib** memakai HTTPS. Pilihan paling praktis adalah **Caddy** (otomatis mengurus sertifikat SSL Let's Encrypt):

1. Install Caddy di VPS:
   ```bash
   sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
   curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
   curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
   sudo apt update && sudo apt install -y caddy
   ```
2. Edit `/etc/caddy/Caddyfile`:
   ```caddyfile
   api.esalab.tech {
       reverse_proxy 127.0.0.1:8000
   }
   ```
3. Restart Caddy:
   ```bash
   sudo systemctl reload caddy
   ```
   Cek di browser: `https://api.esalab.tech/api/health`.

---

### C. Update Aplikasi Setelah Ada Perubahan Kode
```bash
cd BE-sistem-analitik
git pull origin main
docker compose -f docker-compose.prod.yml up -d --build
```

---

### D. Backup Harian Database PostgreSQL
Tambahkan cron job (`crontab -e`) untuk backup harian pukul 02.00 WIB:
```cron
0 2 * * * mkdir -p /root/backups && docker exec dalina_postgres_prod pg_dump -U dalina_user dalina_db | gzip > /root/backups/dalina_$(date +\%F).sql.gz
```
