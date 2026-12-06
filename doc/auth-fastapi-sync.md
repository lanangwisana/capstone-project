# Sinkronisasi Autentikasi Frontend (Next.js) dengan Backend Analitik (FastAPI)

Dokumen ini merangkum kondisi sistem autentikasi pada repositori Frontend Next.js (`Becraft`) sebagai acuan sinkronisasi dengan Backend Analitik terpisah (FastAPI).

## Ringkasan Kondisi Saat Ini

**Aplikasi ini belum menggunakan JWT.** Autentikasi memakai **Better Auth (`better-auth` v1.7.27)** dengan **database session** di PostgreSQL dan **HTTP-only cookie**, bukan NextAuth/Auth.js, Supabase, maupun JWT stateless.

---

## 1. Sumber Pembuat Autentikasi & Sesi

- **Library:** Better Auth (`better-auth` v1.7.27) dengan adapter Prisma (`prismaAdapter(db, { provider: "postgresql" })`).
- **Konfigurasi server:** `src/lib/auth.ts` (memakai plugin `emailOTP()` dan `nextCookies()`). Plugin `jwt()` dari Better Auth maupun `session.cookieCache` tidak diaktifkan.
- **Penyimpanan sesi:** Tabel `sessions` di PostgreSQL (`prisma/schema.prisma`).
- **Endpoint Auth:** `src/app/api/auth/[...all]/route.ts`, yang hanya membuka path berikut:
  - `GET`: `/api/auth/callback/*`, `/api/auth/reset-password/*`, `/api/auth/error`, `/api/auth/get-session`
  - `POST`: `/api/auth/sign-in/social`, `/api/auth/callback/*`

---

## 2. Konfigurasi Tanda Tangan & Environment Variable

- **Algoritma JWT:** Belum ada (`HS256`/`RS256` tidak dikonfigurasi karena JWT belum diaktifkan).
- **Environment variable secret:** `BETTER_AUTH_SECRET` (minimal 32 karakter, divalidasi di `src/lib/env.ts` dan dicontohkan di `.env.example`). Secret ini dipakai Better Auth untuk menandatangani/mengenkripsi cookie sesi dan token internalnya.
- **Catatan API integrasi internal (`/api/v1/*`):** Route di bawah `src/app/api/v1/*` (`src/lib/api/client.ts`, `src/lib/api/api-key.ts`) menggunakan `Authorization: Bearer <API key>` berawalan `bu_` dengan hash SHA-256 di tabel `api_clients` untuk integrasi machine-to-machine, bukan JWT user.

---

## 3. Struktur Data User & Nilai Role

Karena belum ada JWT, tidak ada payload token yang di-decode. Di server Next.js, identitas dan hak akses user dibaca dari PostgreSQL pada setiap request melalui `getCurrentUser()` (`src/lib/session.ts`) dan dihitung oleh `resolveAccess()` (`src/lib/rbac.ts`).

### Nilai Persis Role

Semua nilai role menggunakan **huruf kapital** (`src/lib/rbac.ts` dan `enum MemberRole` di `prisma/schema.prisma`):

| Peran                       | Nilai `role`      | Keterangan                                                                          |
| --------------------------- | ----------------- | ----------------------------------------------------------------------------------- |
| Admin Platform (global)     | `"ADMINISTRATOR"` | Berasal dari `user.isAdministrator === true`                                        |
| Guru                        | `"GURU"`          | `MemberRole.GURU` dengan membership `ACTIVE` & organisasi `APPROVED`                |
| Asesor                      | `"ASESOR"`        | `MemberRole.ASESOR` dengan membership `ACTIVE` & organisasi `APPROVED`              |
| Trainer                     | `"TRAINER"`       | `MemberRole.TRAINER` dengan membership `ACTIVE` & organisasi `APPROVED`             |
| Peserta                     | `"PESERTA"`       | User tanpa membership aktif atau organisasinya belum `APPROVED`                     |

> **Catatan Admin Organisasi:** Admin Organisasi bukan nilai `role` tersendiri, melainkan flag boolean `isOrganizationAdmin: true` (`Membership.isAdmin`) di atas peran `GURU`, `ASESOR`, atau `TRAINER`.

### Contoh Struktur Data `CurrentUser` (Dummy)

Jika hasil `getCurrentUser()` dipetakan menjadi claims JWT untuk FastAPI, berikut struktur data yang tersedia di Next.js saat ini:

```json
{
  "id": "cm4x9abc0000108l2defg1234",
  "name": "Budi Santoso",
  "email": "budi.santoso@becraft.test",
  "isAdministrator": false,
  "status": "ACTIVE",
  "role": "GURU",
  "isOrganizationAdmin": false,
  "membership": {
    "role": "GURU",
    "isAdmin": false,
    "status": "ACTIVE",
    "organization": {
      "id": "cm4x9org0000108l2abcd5678",
      "name": "SMK Lugina Rancaekek",
      "status": "APPROVED"
    }
  }
}
```

Untuk **Admin Platform**, `"isAdministrator": true`, `"role": "ADMINISTRATOR"`, `"isOrganizationAdmin": false`, dan `"membership": null`.

---

## 4. Cara Pengiriman Token & Pengambilan di Client

- **Pemanggilan ke API eksternal:** Belum ada kode pemanggilan API ke Backend Analitik (FastAPI) dan belum ada pengiriman `Authorization: Bearer <token>` dari client.
- **Client-side (`src/lib/auth-client.ts`):** Hanya mengekspor `createAuthClient({ plugins: [emailOTPClient()] })` berbasis HTTP-only session cookie. Tidak ada token yang disimpan di `localStorage`.
- **Contoh `fetch()` di client saat ini (`src/lib/upload-client.ts`):** Hanya memanggil route same-origin Next.js sehingga browser mengirim cookie sesi secara otomatis:

```ts
const response = await fetch("/api/files", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    name: file.name,
    contentType: file.type,
    size: file.size,
  }),
});
```

- **Pemeriksaan sesi di server (`src/lib/session.ts`):**

```ts
export const getCurrentUser = cache(async () => {
  const session = await auth.api.getSession({ headers: await headers() });
  if (!session) return null;
  // Query user + membership dari Prisma lalu hitung resolveAccess(user)
});
```

---

## 5. Daftar Domain Frontend untuk Konfigurasi CORS FastAPI

- **Lokal:** `http://localhost:3000` (sesuai `BETTER_AUTH_URL` di `.env.example`).
- **Produksi / Vercel:** Repositori ini belum memuat konfigurasi deployment maupun domain produksi/Vercel (`README.md`). Gunakan nilai `BETTER_AUTH_URL` dari environment produksi/Vercel Anda pada daftar `allow_origins` CORS FastAPI.

---

## Opsi Sinkronisasi ke FastAPI

Karena Frontend saat ini memakai database session (cookie) dan belum menerbitkan JWT, pilih salah satu pendekatan berikut:

1. **BFF / Proxy melalui Route Handler Next.js (disarankan jika ingin minim perubahan auth):**
   - Client tetap memanggil Route Handler Next.js (misal `/api/analitik/*`) dengan cookie sesi.
   - Route Handler memverifikasi user memakai `requireUser()` dari `src/lib/session.ts`, lalu menandatangani JWT singkat (misal `HS256` dengan secret bersama antara Next.js dan FastAPI) atau meneruskan request ke FastAPI dari sisi server.
2. **Aktifkan plugin `jwt()` Better Auth:**
   - Tambahkan plugin `jwt` di `src/lib/auth.ts` dan `jwtClient()` di `src/lib/auth-client.ts`.
   - Buka path `/api/auth/token` dan `/api/auth/jwks` pada whitelist di `src/app/api/auth/[...all]/route.ts`.
   - Client mengambil JWT dari Better Auth lalu mengirimkannya ke FastAPI lewat header `Authorization: Bearer <token>`.
