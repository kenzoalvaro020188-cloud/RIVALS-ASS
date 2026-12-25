# 🔴 RIVALS-ASS
### VIOR77 | Network Stress Testing & DDoS Defense Laboratory

![Version](https://img.shields.io/badge/version-1.0-red)
![Python](https://img.shields.io/badge/python-3.x-blue)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Kali%20Linux-purple)
![License](https://img.shields.io/badge/license-Personal-orange)
![Status](https://img.shields.io/badge/status-Development-yellow)

**RIVALS-ASS** adalah aplikasi berbasis Python CLI untuk melakukan pengujian beban jaringan secara terkendali, simulasi trafik lokal, pemantauan respons server, dan evaluasi mekanisme perlindungan terhadap trafik berlebihan.

Dirancang untuk membantu developer, administrator jaringan, dan pembelajar cybersecurity memahami performa serta ketahanan layanan.

---

## ⚡ FEATURES

- **HTTP Load Testing** — Pengujian respons HTTP dengan batas trafik.
- **DDoS Simulation** — Simulasi pola trafik secara lokal.
- **Rate Limit Testing** — Pemeriksaan mekanisme pembatasan request.
- **Server Response Monitor** — Pemantauan status dan waktu respons.
- **Request Status** — Informasi BERHASIL atau GAGAL untuk setiap request.
- **Performance Metrics** — Pengukuran response time dan RPS.
- **Report Generator** — Pembuatan laporan JSON dan HTML.
- **Cross Platform** — Mendukung Windows dan Kali Linux.

## 🖥️ TERMINAL INTERFACE

```text
██████╗ ██╗██╗   ██╗ █████╗ ██╗     ███████╗
██╔══██╗██║██║   ██║██╔══██╗██║     ██╔════╝
██████╔╝██║██║   ██║███████║██║     ███████╗
██╔══██╗██║╚██╗ ██╔╝██╔══██║██║     ╚════██║
██║  ██║██║ ╚████╔╝ ██║  ██║███████╗███████║
╚═╝  ╚═╝╚═╝  ╚═══╝  ╚═╝  ╚═╝╚══════╝╚══════╝

                 RIVALS-ASS
          VIOR77 NETWORK LABORATORY

[1] HTTP Load Test
[2] Local DDoS Simulation
[3] Rate Limit Tester
[4] Server Response Monitor
[5] Generate Report
[0] Exit
```

## 📋 REQUIREMENTS

- Python 3.10 atau lebih baru.
- Windows 10/11 atau Kali Linux.
- Terminal / PowerShell.
- Koneksi internet hanya untuk pengujian target yang diizinkan.
- Tidak membutuhkan API berbayar.

## 📥 INSTALLATION

### Kali Linux

```bash
git clone https://github.com/kenzoalvaro020188-cloud/RIVALS-ASS.git
cd RIVALS-ASS
python3 rivals-ass.py
```

### Windows

```powershell
git clone https://github.com/kenzoalvaro020188-cloud/RIVALS-ASS.git
cd RIVALS-ASS
venv\Scripts\activate
python rivals_ass.py
```

## 🎯 REQUEST STATUS

| Status | Description |
|---|---|
| BERHASIL | Server memberikan respons |
| GAGAL | Request gagal atau timeout |
| HTTP 429 | Request dibatasi server |
| HTTP 403 | Akses ditolak server |
| TIMEOUT | Server tidak merespons sesuai batas waktu |

## 📊 TESTING LIMITS

Konfigurasi default yang direncanakan:

| Parameter | Maximum |
|---|---:|
| Request rate | 2 requests/second |
| Concurrent connections | 5 |
| Test duration | 30 seconds |
| Total requests | 50 |

Batas tersebut harus diterapkan oleh aplikasi, bukan hanya dokumentasi.

## 📁 PROJECT STRUCTURE

```text
RIVALS-ASS/
│
├── rivals.py
├── requirements.txt
├── README.md
│
├── reports/
│   ├── report.json
│   └── report.html
│
└── LICENSE
```

## 🔐 SECURITY & RESPONSIBLE USE

RIVALS-ASS dikembangkan untuk pembelajaran, pengujian performa, dan evaluasi pertahanan jaringan.

Ketentuan penggunaan:

- Hanya lakukan pengujian pada sistem milik sendiri atau sistem yang telah memberikan izin.
- Simulasi DDoS hanya berjalan di lingkungan lokal.
- Jangan menggunakan aplikasi untuk melumpuhkan layanan publik.
- Jangan menggunakan botnet, IP spoofing, atau distributed flooding.
- Hentikan pengujian jika layanan menunjukkan gangguan.

Pengguna bertanggung jawab atas penggunaan aplikasi dan wajib mematuhi hukum yang berlaku.

## 👨‍💻 DEVELOPER

**VIOR77**

Project: RIVALS-ASS  
Category: Cybersecurity / Network Testing  
License: VIOR77 PERSONAL LICENSE

---

<p align="center">
  <b>RIVALS-ASS</b><br>
  <i>CONTROL THE TRAFFIC. UNDERSTAND THE DEFENSE.</i><br>
  © 2026 VIOR77
</p>
