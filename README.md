# Smartbell — IoT Visitor Monitoring System

Website dashboard monitoring pengunjung berbasis **Python Flask**, **SQLite**, **Jinja2**, **Chart.js**, dan **Lucide Icons** untuk perangkat bel pintu pintar **ESP32-CAM**.

---

## 1. Arsitektur dan Alur Kerja Sistem

### Arsitektur Sistem

Sistem terdiri dari empat komponen utama:
1. **Perangkat IoT (ESP32-CAM)**:
   - Push button pada `GPIO12`, buzzer pada `GPIO13` (berbunyi 3 detik saat ditekan).
   - Mengambil foto QVGA (`320×240`) RGB565 lalu dikonversi ke JPEG (`frame2jpg()`).
   - Mengirimkan foto raw binary JPEG ke server utama melalui `POST /api/upload` dan heartbeat berkala setiap 30 detik melalui `POST /api/heartbeat`.
   - Mengirim frame live camera melalui **Secure WebSocket (WSS)** ke **Streaming Relay Server (`smartbell-live`)**.
2. **Web Server & REST API (Python Flask — Port 5000)**:
   - Memvalidasi API Key (`X-API-Key`) dan `X-Device-ID` dari ESP32-CAM.
   - Menyimpan file JPEG secara aman ke folder `storage/uploads/` (tidak dapat diakses publik tanpa login).
   - Menyimpan metadata foto, data perangkat, admin, pengaturan auto-delete, dan log pembersihan pada SQLite (`instance/smartbell.db`) dengan timestamp UTC yang ditampilkan dalam zona waktu `Asia/Jakarta` (WIB).
   - Menerbitkan token akses streaming sementara bertanda tangan **HMAC-SHA256** (`GET /api/live/token`) hanya setelah administrator berhasil login.
   - Menyajikan dashboard interaktif dengan pembaruan otomatis (polling Fetch API setiap 2,5 detik) serta proteksi session + CSRF untuk administrator.
3. **Streaming Relay Server (`smartbell-live` — Project Terpisah)**:
   - Menerima frame dari ESP32-CAM melalui WSS dan menyajikannya sebagai MJPEG stream melalui HTTPS/HTTP (`GET /stream?token=...`), status kamera (`GET /status?token=...`), dan health check (`GET /health`).
   - Browser administrator memuat MJPEG stream langsung dari relay server menggunakan `<img>` tanpa melewati Flask.
4. **Background Scheduler (`scheduler.py`)**:
   - Berjalan terpisah dari web server menggunakan `APScheduler`.
   - Mengecek dan menghapus foto kedaluwarsa beserta metadata SQLite saat pertama kali dijalankan dan setiap pukul `00:00 WIB`.

### Alur Kerja Sistem

1. Pengunjung menekan push button pada Smartbell (`GPIO12`).
2. Buzzer (`GPIO13`) berbunyi selama 3 detik.
3. ESP32-CAM mengambil foto dan mengonversinya menjadi JPEG.
4. ESP32-CAM mengirim `POST /api/upload` dengan body raw binary JPEG ke Flask.
5. Flask memvalidasi API Key, Device ID, header `Content-Type: image/jpeg`, magic bytes JPEG, dan ukuran maksimal 2 MB.
6. Foto disimpan di `storage/uploads/` dengan nama unik, dan metadata dicatat di SQLite (HTTP `201 Created`).
7. Dashboard melakukan polling ke `/api/statistics` setiap 2,5 detik sehingga foto terbaru, statistik, dan riwayat pengunjung tampil otomatis tanpa refresh halaman.
8. Foto masuk ke halaman **Riwayat Pengunjung**.
9. Background scheduler menghapus foto yang melewati masa retensi (default 7 hari) setiap pukul `00:00 WIB`.

---

## 2. Struktur Folder dan Fungsi File

```text
smartbell-web/
├── app/
│   ├── __init__.py              # App factory Flask, registrasi blueprint, filter Jinja2 (WIB, filesize)
│   ├── models.py                # Inisialisasi skema SQLite, koneksi per-request, helper UTC/WIB
│   ├── routes/
│   │   ├── auth.py              # Blueprint autentikasi (/login, /logout)
│   │   ├── dashboard.py         # Blueprint halaman web & serving foto terproteksi login
│   │   └── api.py               # Blueprint REST API (/api/upload, /api/heartbeat, /api/photos, dll.)
│   ├── services/
│   │   ├── auth_service.py      # Hashing password, session login, CSRF, validasi API Key perangkat
│   │   ├── device_service.py    # Pencatatan heartbeat, status online/offline (>90s), pengaturan perangkat
│   │   ├── photo_service.py     # Validasi JPEG, simpan/hapus foto, filter/pagination, statistik 7 hari
│   │   └── storage_service.py   # Informasi kapasitas disk, pengaturan auto-delete, eksekusi cleanup
│   ├── templates/               # Template Jinja2 (base, login, dashboard, live, history, storage, settings)
│   └── static/
│       ├── css/style.css        # Desain UI modern (Navy/White/Slate/Blue) dengan Light & Dark Mode
│       └── js/                  # Script Fetch API polling, Chart.js, LiveStreamAdapter, modal & toast
├── storage/uploads/             # Penyimpanan file JPEG pengunjung (terproteksi autentikasi)
├── instance/smartbell.db        # Database SQLite (otomatis dibuat saat startup)
├── tests/test_smartbell.py      # Pengujian otomatis (pytest)
├── config.py                    # Konfigurasi aplikasi dari environment variable
├── run.py                       # Entry point web server & CLI manajemen admin
├── scheduler.py                 # Background scheduler auto-delete (00:00 WIB & startup)
├── requirements.txt             # Daftar dependensi Python
├── .env.example                 # Contoh konfigurasi environment variable
└── README.md                    # Dokumentasi proyek
```

---

## 3. Cara Instalasi Dependencies

Pastikan Python 3.10+ sudah terpasang, lalu jalankan perintah berikut di dalam folder `smartbell-web`:

```bash
# 1. Buat virtual environment
python -m venv venv

# 2. Aktifkan virtual environment
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Linux / macOS:
# source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## 4. Cara Konfigurasi Environment Variable

Salin file `.env.example` menjadi `.env`, lalu sesuaikan nilainya:

```bash
# Windows (PowerShell)
Copy-Item .env.example .env

# Linux / macOS
cp .env.example .env
```

Variabel penting di dalam `.env`:
- `SECRET_KEY`: Kunci rahasia Flask untuk menandatangani cookie session (isi dengan string acak yang panjang).
- `DEVICE_ID`: ID perangkat ESP32-CAM default (misalnya `smartbell-001`).
- `DEVICE_API_KEY`: API Key rahasia yang harus dikirim ESP32-CAM pada header `X-API-Key`.
- `LIVE_SERVER_URL`: Alamat Streaming Relay Server `smartbell-live` (misalnya `http://localhost:5001` untuk lokal atau `https://live.domainanda.com` untuk produksi).
- `LIVE_SERVER_SECRET`: Secret bersama antara Flask dan `smartbell-live` untuk menandatangani token akses streaming HMAC-SHA256 (jangan pernah diekspos ke frontend).
- `LIVE_TOKEN_TTL_SECONDS`: Masa berlaku token streaming dalam detik (default `120`).
- `ADMIN_USERNAME` & `ADMIN_PASSWORD`: Akun admin awal yang otomatis dibuat jika database masih kosong.

---

## 5. Cara Menjalankan Website Secara Lokal

Jalankan web server Flask:

```bash
python run.py
```

Server akan berjalan di `http://0.0.0.0:5000` (dapat diakses dari browser melalui `http://127.0.0.1:5000` atau melalui IP LAN komputer Anda oleh ESP32-CAM).

Untuk menjalankan background scheduler auto-delete secara terpisah (buka terminal baru dengan venv aktif):

```bash
python scheduler.py
```

### Alternatif: Menjalankan dengan Docker Compose (Disarankan untuk Server Debian)

Pastikan file `.env` sudah dibuat di dalam folder `smartbell-web/`, lalu jalankan:

```bash
docker compose up -d --build
```

Perintah tersebut akan menjalankan dua container sekaligus:
- `smartbell-web` (Gunicorn + Flask pada port `5000`)
- `smartbell-scheduler` (Auto-delete scheduler setiap pukul `00:00 WIB` & saat startup)

Database (`instance/`) dan foto pengunjung (`storage/`) otomatis tersimpan persisten di host melalui volume Docker. Untuk membuat/mengubah akun admin di dalam container:

```bash
docker compose exec web python run.py create-admin --username admin --password PasswordKuat123
```

---

## 6. Cara Membuat Akun Administrator

Saat pertama kali dijalankan, aplikasi otomatis membuat akun admin default berdasarkan `ADMIN_USERNAME` dan `ADMIN_PASSWORD` di `.env`.

Untuk membuat akun admin baru atau mengganti password admin melalui CLI:

```bash
python run.py create-admin --username admin --password PasswordKuat123
```

Atau jalankan `python run.py create-admin` tanpa argumen untuk pengisian interaktif.

---

## 7. Format Pengiriman Foto & Komunikasi ESP32-CAM

Endpoint perangkat dilindungi oleh header `X-API-Key` dan `X-Device-ID`:

### Upload Foto Pengunjung
- **Method & URL**: `POST /api/upload`
- **Headers**:
  - `Content-Type: image/jpeg`
  - `X-API-Key: <DEVICE_API_KEY>`
  - `X-Device-ID: smartbell-001`
- **Body**: Raw binary JPEG (bukan `multipart/form-data`), ukuran maksimal **2 MB**.
- **Response Sukses**: HTTP `201 Created` beserta JSON metadata foto.

### Heartbeat Perangkat (Setiap 30 Detik)
- **Method & URL**: `POST /api/heartbeat`
- **Headers**:
  - `X-API-Key: <DEVICE_API_KEY>`
  - `X-Device-ID: smartbell-001`
- **Response Sukses**: HTTP `200 OK`. Perangkat dianggap **Offline** apabila tidak mengirim heartbeat selama lebih dari **90 detik**.

---

## 8. Cara Menguji REST API dengan `curl`

### Uji Heartbeat
```bash
curl -X POST http://127.0.0.1:5000/api/heartbeat \
  -H "X-API-Key: ganti-dengan-api-key-perangkat-yang-aman" \
  -H "X-Device-ID: smartbell-001"
```

### Uji Upload Foto (Raw Binary JPEG)
```bash
curl -X POST http://127.0.0.1:5000/api/upload \
  -H "Content-Type: image/jpeg" \
  -H "X-API-Key: ganti-dengan-api-key-perangkat-yang-aman" \
  -H "X-Device-ID: smartbell-001" \
  --data-binary "@contoh_foto.jpg"
```

### Menjalankan Pengujian Otomatis (`pytest`)
```bash
pytest -v
```

---

## 9. Cara Kerja Live Streaming (Relay Server + Token HMAC-SHA256)

- Halaman **Live Camera** (`/live`) dan panel mini pada **Dashboard** menggunakan kelas `LiveRelayClient` di `app/static/js/live.js`.
- Setelah administrator login, frontend meminta token akses sementara ke `GET /api/live/token` di Flask.
- Flask menandatangani token menggunakan `LIVE_SERVER_SECRET` (HMAC-SHA256) dengan format:
  `base64url({"device_id": ..., "scope": "stream", "exp": ...}).base64url(HMAC_SHA256)` (tanpa padding `=`).
- Frontend memuat `<img src="{LIVE_SERVER_URL}/stream?token=...">` langsung dari relay server `smartbell-live` (tanpa meneruskan video melalui Flask), serta memantau `GET /health` dan `GET /status?token=...`.
- Token diperbarui otomatis sebelum masa berlakunya habis, dan koneksi akan melakukan *auto-reconnect* apabila stream terputus.
- Jika streaming relay server belum aktif, halaman tetap berjalan normal dan menampilkan status **Offline**.

---

## 10. Cara Kerja Auto-Delete

- Pengaturan default auto-delete aktif dengan masa retensi **7 hari** (dapat diubah menjadi **3, 7, 14, atau 30 hari** atau dinonaktifkan melalui menu **Storage Management**).
- Saat `python scheduler.py` dijalankan:
  1. Scheduler langsung menjalankan pengecekan foto kedaluwarsa satu kali (`trigger_source="startup"`).
  2. Scheduler menjadwalkan pembersihan rutin setiap pukul **00:00 WIB** (`Asia/Jakarta`).
- Setiap pembersihan menghapus file fisik JPEG di `storage/uploads/` sekaligus baris metadatanya di SQLite, lalu mencatat hasilnya ke tabel `cleanup_logs`.

---

## 11. Troubleshooting

1. **ESP32-CAM gagal upload (`Connection refused` / timeout)**:
   - Pastikan komputer server dan ESP32-CAM terhubung pada jaringan Wi-Fi/LAN yang sama.
   - Pastikan firewall Windows mengizinkan koneksi masuk ke port `5000`.
   - Gunakan IP LAN komputer (misalnya `192.168.1.10:5000`) pada ESP32-CAM, bukan `127.0.0.1`.
2. **Upload ditolak dengan status `401` atau `403`**:
   - Periksa kesamaan nilai `X-API-Key` dengan `DEVICE_API_KEY` di `.env`.
   - Periksa kesamaan nilai `X-Device-ID` dengan `Device ID` di halaman **Pengaturan Perangkat**.
3. **Live Camera menampilkan "Kamera Tidak Terhubung"**:
   - Pastikan URL MJPEG stream ESP32-CAM dapat dibuka langsung di browser pada perangkat yang sama.
   - Klik tombol **Reconnect** atau perbarui URL di halaman **Live Camera** / **Pengaturan Perangkat**.
4. **Status perangkat selalu Offline**:
   - Pastikan ESP32-CAM memanggil `POST /api/heartbeat` setiap 30 detik. Jika lebih dari 90 detik tidak ada heartbeat, status otomatis berubah menjadi Offline.
