PANDUAN MENJALANKAN APLIKASI

1. Instal Python 3.10 atau lebih baru.
2. Ekstrak folder undana_kruskal_python.
3. Buka folder itu di Visual Studio Code.
4. Pilih Terminal > New Terminal.
5. Buat virtual environment (disarankan):
   python -m venv venv
6. Aktifkan di Windows PowerShell:
   .\venv\Scripts\Activate.ps1
   Jika aktivasi diblokir, jalankan: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   lalu aktifkan kembali.
7. Instal pustaka:
   pip install -r requirements.txt
8. Jalankan:
   streamlit run app.py
9. Browser akan membuka aplikasi. Jika tidak, kunjungi http://localhost:8501

Aplikasi dibuat dengan Python + Streamlit, tanpa menulis HTML/CSS/JavaScript.
Tidak memakai database; data dapat diedit selama sesi aplikasi berjalan.
Bobot utama Algoritma Kruskal adalah estimasi biaya.
Biaya adalah estimasi/simulasi, bukan penawaran resmi UNDANA.
