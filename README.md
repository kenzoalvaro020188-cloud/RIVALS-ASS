# Rivals-ASS DDoS LAB

Aplikasi CLI Python 3 untuk **uji beban HTTP terkontrol** pada sistem milik
sendiri atau sistem yang telah memberi izin tertulis. Dibangun hanya dengan
Python standard library, berjalan di **Kali Linux** dan **Windows**.

> ⚠️ **Ini bukan alat serangan.** Semua fitur dibatasi secara keras di dalam
> kode (laju, jumlah koneksi, durasi, jumlah request) dan tidak mendukung
> *distributed flood*, *IP spoofing*, atau teknik apa pun yang dirancang
> untuk melumpuhkan server. Tujuannya murni edukasi dan pengujian kapasitas
> yang bertanggung jawab (mis. untuk materi ajar keamanan web).

## Fitur

1. **HTTP Load Test** — uji beban GET terkontrol ke URL target (maks 2
   request/detik).
2. **DDoS Traffic Simulation (localhost saja)** — menjalankan server uji
   HTTP lokal (`127.0.0.1`) lalu membebaninya; tidak pernah menyentuh
   jaringan luar.
3. **Rate Limit Tester** — menaikkan jumlah koneksi bersamaan secara
   bertahap (1 sampai batas maksimum) pada laju tetap, untuk melihat level
   berapa server mulai membalas `429 Too Many Requests` atau error `5xx`.
4. **Server Response Monitor** — mengirim satu request secara berkala
   (interval yang bisa diatur) untuk memantau status dan waktu respons
   server dari waktu ke waktu.
5. **JSON/HTML Report** — mengekspor hasil pengujian terakhir dalam sesi ke
   file `.json` (data mentah) dan `.html` (laporan yang bisa dibuka di
   browser).
6. **Exit** — keluar dari aplikasi.

Setiap kali masuk ke sebuah menu, terminal dibersihkan otomatis
(`cls`/`clear`). Setelah sebuah fitur selesai, tekan **ENTER** untuk kembali
ke menu utama.

## Batas Keselamatan (Hard Limit)

Nilai-nilai ini dipatok langsung di kode (`MAX_*` di bagian atas
`rivals_ass.py`) dan **tidak bisa dilampaui** lewat input menu:

| Batas                     | Nilai            |
|---------------------------|-------------------|
| Laju request              | 2 request/detik   |
| Koneksi bersamaan         | 5                 |
| Durasi pengujian          | 3600 detik        |
| Jumlah request per sesi   | 500               |
| Metode HTTP               | GET saja          |

Selain itu, aplikasi akan **menghentikan pengujian secara otomatis** jika:

- server membalas `429 Too Many Requests`,
- terjadi 3 kegagalan/`5xx` berturut-turut,
- terjadi 2 timeout berturut-turut, atau
- rasio kegagalan mencapai 40% dari minimal 6 sampel.

### Konfirmasi izin wajib

Sebelum setiap pengujian ke target non-localhost, aplikasi akan meminta
Anda mengetik ulang hostname target sebagai bentuk konfirmasi bahwa Anda
memiliki sistem tersebut atau memiliki izin tertulis untuk mengujinya.
Untuk target `localhost`/`127.0.0.1`, cukup ketik `YA`.

**Menguji sistem milik orang lain tanpa izin dapat melanggar hukum** (di
Indonesia diatur dalam UU ITE). Gunakan aplikasi ini hanya pada sistem yang
Anda kelola sendiri, lingkungan lab, atau dengan izin tertulis dari
pemiliknya.

## Instalasi

Tidak ada dependensi pihak ketiga — hanya perlu Python 3.8+.

```bash
# Kali Linux / Linux
python3 rivals_ass.py

# Windows (PowerShell / cmd)
python rivals_ass.py
```

(`requirements.txt` disediakan untuk kelengkapan, tetapi tidak berisi
paket apa pun yang perlu diunduh.)

## Cara Pakai

Jalankan skrip, lalu ikuti menu interaktif:

```
MENU UTAMA
  [1] HTTP Load Test
  [2] DDoS Traffic Simulation (localhost saja)
  [3] Rate Limit Tester
  [4] Server Response Monitor
  [5] JSON/HTML Report
  [6] Exit

Pilih menu (1-6):
```

Setiap request yang dikirim ditampilkan statusnya secara langsung:

```
--> Mengirim request #1...
[#1] [BERHASIL] HTTP 200 | 2 ms
--> Mengirim request #2...
[#2] [GAGAL] Connection Timeout | 5003 ms
```

Diakhiri ringkasan: total request, jumlah berhasil/gagal, distribusi status
code, RPS rata-rata, serta waktu respons min/avg/p95/max.

### Opsi baris perintah (opsional)

```
python3 rivals_ass.py [--output FOLDER] [--no-color]
```

| Opsi            | Keterangan                              |
|-----------------|------------------------------------------|
| `-o`, `--output`| Folder penyimpanan laporan (default: `reports`) |
| `--no-color`    | Matikan warna terminal                  |

## Contoh Alur: HTTP Load Test

1. Pilih menu `1`.
2. Masukkan URL target, mis. `http://server-lab-saya.local/`.
3. Ketik ulang hostname target untuk konfirmasi izin (atau `YA` untuk
   localhost).
4. Masukkan jumlah request, jumlah koneksi bersamaan, laju, durasi maksimum,
   dan timeout (atau tekan ENTER untuk nilai default).
5. Pengujian berjalan dan status tiap request ditampilkan secara real-time.
6. Ringkasan hasil ditampilkan, lalu Anda bisa langsung menyimpan laporan
   JSON/HTML.

## Struktur Laporan

**JSON** memuat seluruh data mentah (tiap request beserta status, kode HTTP,
waktu respons, error) dan ringkasan statistik — cocok untuk diproses lebih
lanjut.

**HTML** memuat tabel ringkasan dan tabel per-request yang bisa langsung
dibuka di browser, dengan tema gelap merah/ungu yang senada dengan tampilan
CLI.

## Berkas

| Berkas             | Keterangan                                  |
|--------------------|----------------------------------------------|
| `rivals_ass.py`    | Aplikasi utama                              |
| `requirements.txt` | Daftar dependensi (kosong — standard library)|
| `README.md`        | Dokumen ini                                 |

## Lisensi Penggunaan

Alat ini dibuat untuk tujuan edukasi dan pengujian yang sah. Pengguna
sepenuhnya bertanggung jawab untuk memastikan izin yang sah sebelum menguji
sistem apa pun selain miliknya sendiri.
