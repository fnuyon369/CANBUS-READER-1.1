# BMS Analyzer

Aplikasi desktop Windows untuk menganalisis log **CAN Recorder (CSV)** dari BMS: membaca file besar,
mendekode dengan **DBC**, menampilkan **grafik waktu** (pilih maks. 3 data), dan **ekspor ke Excel/CSV**.

## Fitur
- Buka satu atau beberapa file CSV (atau seret ke jendela). File yang bersambung (Index menyambung, jeda < 5 dtk) otomatis digabung jadi satu rekaman.
- Decode memakai `definitions/bms_batt_pack.dbc` (bisa diganti lewat **Muat DBC…**).
- Grafik: checklist **Vpack, Current, Power, Remain Cap, FullCharge, SOC, SOH, Temperature Max**, **maksimal 3 centang**.
  Tiap data punya sumbu Y sendiri (angka dan satuan tampil), sumbu X = waktu. Timeframe: Semua / 1 jam / 15 mnt / 5 mnt + geser.
  Kursor menampilkan nilai tiap data, kartu ringkasan, dan tegangan 23 sel.
- Celah waktu (> 5 detik) ditandai dan garis tidak disambung.
- Tab **Celah** dan **ID mentah** (ID CAN yang belum ada di DBC tetap tercatat, belum didekode).
- Ekspor `.xlsx` (Ringkasan + Hasil Decode + Statistik ID) atau `.csv`.

## Menjalankan dari source (Windows / Python 3.10+)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run_app.py                 # atau: python run_app.py "C:\data\file1.csv" "C:\data\file2.csv"
```
Uji dari baris perintah tanpa GUI: `python -m bms_analyzer.cli info FILE.csv --dbc definitions/bms_batt_pack.dbc`

## Tes
```powershell
pip install -r requirements-dev.txt
python -m pytest -q                       # memakai data CSV sintetis, tidak perlu file asli
$env:BMS_SAMPLE_DIR="C:\data"; python -m pytest -q   # opsional: ikut uji file asli 2025_11_22_*.csv
```
`python run_app.py --selftest` memuat data sintetis dan membangun jendela, dipakai CI untuk memastikan .exe bisa jalan.

## Build .exe di komputer sendiri
```powershell
pip install -r requirements-build.txt
pyinstaller BMSAnalyzer.spec --noconfirm --clean
# hasil: dist\BMSAnalyzer\BMSAnalyzer.exe  (folder lengkap, jalankan dari dalam folder itu)
# satu file saja: $env:BMS_ONEFILE="1"; pyinstaller BMSAnalyzer.spec --noconfirm --clean
```

## Build otomatis di GitHub
1. Buat repository baru di GitHub, lalu dari folder proyek ini:
   ```bash
   git init && git add . && git commit -m "BMS Analyzer v0.1.0"
   git branch -M main
   git remote add origin https://github.com/<akun>/<repo>.git
   git push -u origin main
   ```
2. Tab **Actions** otomatis menjalankan `.github/workflows/build-windows.yml`: **test** -> **build** (PyInstaller di `windows-latest`) -> selftest .exe -> ZIP.
   ZIP ada di bagian **Artifacts** pada halaman run (nama `BMSAnalyzer-windows-x64`).
3. Rilis publik: beri tag, GitHub membuat Release berisi ZIP otomatis.
   ```bash
   git tag v0.1.0 && git push origin v0.1.0
   ```
4. Build manual tanpa commit: Actions -> *Build Windows EXE* -> **Run workflow**.

Catatan: .exe belum ditandatangani digital, jadi Windows SmartScreen/antivirus bisa memberi peringatan ("More info" -> "Run anyway").
Untuk distribusi luas, tambahkan code signing.

## Struktur
```
bms_analyzer/        dbc.py (parser DBC + decoder) · recorder_csv.py (baca CSV, gabung file) · dataset.py (decode, tabel per siklus)
                     signals.py (penamaan acuan) · analysis.py · exporter.py · sample.py (data sintetis)
bms_analyzer/gui/    main_window.py · chart.py (grafik multi-sumbu) · widgets.py · theme.py · worker.py · app.py
definitions/         bms_batt_pack.dbc
tests/  tools/  assets/  .github/workflows/  BMSAnalyzer.spec  run_app.py
```

## Aturan decode yang dipegang
- ID DBC di-mask `0x1FFFFFFF`; tanggal dari nama file, jam dari kolom System Time.
- DLC di log bisa lebih pendek dari DBC: sinyal yang tidak ada menjadi kosong (bukan 0).
- Selisih tegangan sel dan suhu dihitung aplikasi (field di DBC selalu 0). VCell MAX/MIN dihitung dari 23 tegangan sel.

## Belum selesai / catatan
- Arti tanda **Current** (negatif = discharge atau charge) belum dikonfirmasi; **Power** mengikuti tanda Current.
- Frame di luar DBC (sekitar 64 % pada data 2025) belum didekode.
- **Live CAN USB** (tombol sudah ada, nonaktif): rencana pakai `python-can` (`requirements-live.txt`) dengan sumber data baru yang memakai decoder yang sama.
