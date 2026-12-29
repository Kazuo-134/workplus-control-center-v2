# Workplus Control Center v2

Aplikasi kontrol performa dan pemantauan suhu/daya khusus **Advan Workplus (AMD Ryzen 5 6600H)** di Windows 10/11 64-bit, berbasis Python + WebView2 dan `ryzenadj.exe`.

> **Peringatan:** Khusus Advan Workplus R5 6600H. Jangan digunakan pada laptop atau seri prosesor lain karena batas daya (watt) dan perilaku EC firmware berbeda.

## Fitur Utama
- Monitoring real-time suhu CPU & iGPU (ADL2), STAPM, PPT Fast, dan PPT Slow
- Preset cepat (**ECO**, **SILENT**, **BALANCE**, **TURBO**) dan kontrol watt kustom
- Auto-Eco saat charger dicabut (dengan jeda stabilisasi AC/DC & retry otomatis)
- Auto-Lock limit dan aturan profil per aplikasi/game
- Minimize ke System Tray & dukungan auto-start via Task Scheduler
<img width="959" height="543" alt="image" src="https://github.com/user-attachments/assets/598ad8e7-a009-4323-bd27-e11dd8cfd109" />
<img width="959" height="546" alt="image" src="https://github.com/user-attachments/assets/45f043a8-5fac-4707-9989-6c785ffe923d" />



## Cara Download & Instal
1. Unduh `WorkplusControlCenterV2_AdvanR5_6600H.zip` di tab **Releases** (bukan tombol *Code*).
2. Klik kanan file `.zip` -> **Extract All...** (jangan dijalankan dari preview ZIP).
3. Klik dua kali `INSTALL.bat`, pilih **Yes** pada prompt Administrator (UAC), lalu ikuti instruksi di layar (atau baca `PANDUAN_INSTALASI.txt`).

## Catatan Antivirus & Dependensi
- Paket Release menyertakan file dari [RyzenAdj](https://github.com/FlyGoat/RyzenAdj) (`ryzenadj.exe`, `libryzenadj.dll`, `inpoutx64.dll`, `WinRing0x64.dll`, `WinRing0x64.sys`).
- `WinRing0x64.sys` dan executable hasil PyInstaller sering terdeteksi *false positive* oleh Windows Defender/antivirus. Tambahkan `C:\RyzenAdj` ke *Exclusions* jika terblokir.
- Membutuhkan **Microsoft Edge WebView2 Runtime** (umumnya sudah bawaan Windows 11).
