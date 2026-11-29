import io
from pathlib import Path

import streamlit as st
import pandas as pd
import networkx as nx
import matplotlib.pyplot as plt

from utils.google_maps import (
    compute_route_matrix,
    tampilkan_google_maps,
    geocode_address,
)

import folium
from streamlit_folium import st_folium

# =====================================
# KONFIGURASI
# =====================================
st.set_page_config(
    page_title="UNDANA Network Optimization",
    page_icon="🌐",
    layout="wide",
)
# =====================================
# FONT GLOBAL TIMES NEW ROMAN
# =====================================
st.markdown("""
<style>

/* Semua teks dalam aplikasi */
[data-testid="stApp"] * {
    font-family: "Times New Roman", Times, serif !important;
}

/* Judul utama */
h1 {
    font-family: "Times New Roman", Times, serif !important;
    font-size: 30px !important;
}

/* Judul bagian */
h2 {
    font-family: "Times New Roman", Times, serif !important;
    font-size: 25px !important;
}

h3 {
    font-family: "Times New Roman", Times, serif !important;
    font-size: 21px !important;
}

/* Menu navigasi */
[data-testid="stSidebar"] * {
    font-family: "Times New Roman", Times, serif !important;
}

/* Tombol */
button {
    font-family: "Times New Roman", Times, serif !important;
}

/* Tabel */
[data-testid="stDataFrame"] * {
    font-family: "Times New Roman", Times, serif !important;
}

/* Angka dashboard */
[data-testid="stMetricValue"] {
    font-family: "Times New Roman", Times, serif !important;
    font-size: 28px !important;
}

[data-testid="stMetricLabel"] {
    font-family: "Times New Roman", Times, serif !important;
    font-size: 14px !important;
}

</style>
""", unsafe_allow_html=True)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

FILE_GEDUNG = DATA_DIR / "gedung.csv"
FILE_JALUR = DATA_DIR / "jalur.csv"

KOLOM_GEDUNG = ["kode", "nama", "alamat", "lat", "lng"]
KOLOM_JALUR = ["Asal", "Tujuan", "Jarak (meter)", "Durasi (menit)", "Biaya (Rp)"]

DATA_GEDUNG_AWAL = [
    ["A", "Rektorat", "Rektorat Universitas Nusa Cendana, Kupang, NTT", -10.152228318400162, 123.6572280528784],
    ["B", "ICT Center", "ICT Center Universitas Nusa Cendana, Kupang, NTT", -10.153605931132239, 123.66232768809162],
    ["C", "Perpustakaan", "Perpustakaan Universitas Nusa Cendana, Kupang, NTT", -10.155272148678602, 123.66975607459952],
    ["D", "FEB", "Fakultas Ekonomi dan Bisnis Universitas Nusa Cendana, Kupang, NTT", -10.155158990810255, 123.66481268623991],
    ["E", "FH", "Fakultas Hukum Universitas Nusa Cendana, Kupang, NTT", -10.151758722556119, 123.66939970290558],
    ["F", "Auditorium", "Auditorium Universitas Nusa Cendana, Kupang, NTT", -10.152734658593896, 123.66602075131877],
]


# =====================================
# FUNGSI BANTU
# =====================================
def rp(nilai):
    try:
        return "Rp" + f"{int(round(float(nilai))):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "Rp0"


def load_csv(path, columns):
    if not path.exists():
        return pd.DataFrame(columns=columns)
    try:
        df = pd.read_csv(path)
        for col in columns:
            if col not in df.columns:
                df[col] = None
        return df[columns]
    except Exception:
        return pd.DataFrame(columns=columns)


def save_gedung(df):
    df = df[KOLOM_GEDUNG].copy()
    df.to_csv(FILE_GEDUNG, index=False)
    st.session_state.gedung = df


def save_jalur(df):
    df = df[KOLOM_JALUR].copy()
    df.to_csv(FILE_JALUR, index=False)
    st.session_state.jalur = df


def koordinat_valid(df):
    if df.empty or not {"lat", "lng"}.issubset(df.columns):
        return False
    lat = pd.to_numeric(df["lat"], errors="coerce")
    lng = pd.to_numeric(df["lng"], errors="coerce")
    return (
        lat.notna().all()
        and lng.notna().all()
        and lat.between(-90, 90).all()
        and lng.between(-180, 180).all()
    )


def normalisasi_jalur(df):
    if df.empty:
        return pd.DataFrame(columns=KOLOM_JALUR)
    hasil = df.copy()
    for col in KOLOM_JALUR:
        if col not in hasil.columns:
            hasil[col] = 0 if col in KOLOM_JALUR[2:] else ""
    hasil["Asal"] = hasil["Asal"].astype(str).str.strip()
    hasil["Tujuan"] = hasil["Tujuan"].astype(str).str.strip()
    for col in KOLOM_JALUR[2:]:
        hasil[col] = pd.to_numeric(hasil[col], errors="coerce").fillna(0)
    hasil = hasil[hasil["Asal"] != hasil["Tujuan"]]
    hasil = hasil[(hasil["Asal"] != "") & (hasil["Tujuan"] != "")]
    return hasil[KOLOM_JALUR].reset_index(drop=True)


def kruskal_biaya(edges, node_codes):
    """Kruskal dengan bobot biaya. Mengembalikan MST dan catatan keputusan."""
    nodes = [str(x) for x in node_codes]
    parent = {n: n for n in nodes}
    rank = {node: 0 for node in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra == rb:
            return False
        if rank[ra] < rank[rb]:
            parent[ra] = rb
        elif rank[ra] > rank[rb]:
            parent[rb] = ra
        else:
            parent[rb] = ra
            rank[ra] += 1
        return True

    df = normalisasi_jalur(edges)
    df = df[df["Asal"].isin(nodes) & df["Tujuan"].isin(nodes)].copy()
    df = df.sort_values(["Biaya (Rp)", "Jarak (meter)", "Asal", "Tujuan"])

    chosen = []
    steps = []
    for _, row in df.iterrows():
        a, b = str(row["Asal"]), str(row["Tujuan"])
        record = row.to_dict()
        if union(a, b):
            chosen.append(record)
            decision = "Dipilih"
            reason = "Tidak membentuk siklus"
        else:
            decision = "Ditolak"
            reason = "Membentuk siklus"
        steps.append({
            "Asal": a,
            "Tujuan": b,
            "Jarak (meter)": float(row["Jarak (meter)"]),
            "Biaya (Rp)": float(row["Biaya (Rp)"]),
            "Keputusan": decision,
            "Keterangan": reason,
        })
        if len(chosen) == max(0, len(nodes) - 1):
            break

    return chosen, steps


def gambar_graf(df_edges, df_gedung, selected=None, title="Graf Jaringan"):
    G = nx.Graph()
    name_map = dict(zip(df_gedung["kode"].astype(str), df_gedung["nama"].astype(str)))
    G.add_nodes_from(name_map.keys())

    for _, row in normalisasi_jalur(df_edges).iterrows():
        a, b = str(row["Asal"]), str(row["Tujuan"])
        if a in name_map and b in name_map:
            G.add_edge(
                a, b,
                jarak=float(row["Jarak (meter)"]),
                biaya=float(row["Biaya (Rp)"]),
            )

    fig, ax = plt.subplots(figsize=(10, 6))
    if len(G.nodes) == 0:
        ax.text(0.5, 0.5, "Belum ada data gedung", ha="center", va="center")
        ax.axis("off")
        return fig

    pos = nx.spring_layout(G, seed=42, k=1.2)
    labels = {n: f"{n}\n{name_map.get(n, n)}" for n in G.nodes}
    nx.draw_networkx_nodes(G, pos, node_size=1800, ax=ax)
    nx.draw_networkx_labels(G, pos, labels=labels, font_size=8, font_color="white", ax=ax)

    selected_set = None
    if selected is not None:
        selected_set = {frozenset((str(e["Asal"]), str(e["Tujuan"]))) for e in selected}

    all_edges = list(G.edges())
    if selected_set is None:
        nx.draw_networkx_edges(G, pos, edgelist=all_edges, width=1.8, ax=ax)
    else:
        chosen_edges = [e for e in all_edges if frozenset(e) in selected_set]
        other_edges = [e for e in all_edges if frozenset(e) not in selected_set]
        nx.draw_networkx_edges(G, pos, edgelist=other_edges, style="dashed", alpha=0.35, ax=ax)
        nx.draw_networkx_edges(G, pos, edgelist=chosen_edges, width=3.5, ax=ax)

    edge_labels = {
        (u, v): f"{G[u][v]['jarak']:.0f} m\n{rp(G[u][v]['biaya'])}"
        for u, v in G.edges
    }
    nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels, font_size=7, rotate=False, ax=ax)
    ax.set_title(title)
    ax.axis("off")
    fig.tight_layout()
    return fig


def buat_pdf(ringkasan, jalur_mst):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4))
    styles = getSampleStyleSheet()
    story = [
        Paragraph("Laporan Optimasi Jaringan Kabel UNDANA", styles["Title"]),
        Spacer(1, 12),
    ]
    for key, value in ringkasan.items():
        story.append(Paragraph(f"<b>{key}:</b> {value}", styles["BodyText"]))
    story.append(Spacer(1, 12))

    data = [["Asal", "Tujuan", "Jarak (m)", "Durasi (menit)", "Biaya (Rp)"]]
    for e in jalur_mst:
        data.append([
            e["Asal"], e["Tujuan"],
            f'{float(e["Jarak (meter)"]):,.0f}',
            f'{float(e["Durasi (menit)"]):,.1f}',
            rp(e["Biaya (Rp)"]),
        ])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1d4ed8")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(table)
    doc.build(story)
    buffer.seek(0)
    return buffer


# =====================================
# INISIALISASI FILE & SESSION
# =====================================
if not FILE_GEDUNG.exists():
    pd.DataFrame(DATA_GEDUNG_AWAL, columns=KOLOM_GEDUNG).to_csv(FILE_GEDUNG, index=False)
if not FILE_JALUR.exists():
    pd.DataFrame(columns=KOLOM_JALUR).to_csv(FILE_JALUR, index=False)

if "gedung" not in st.session_state:
    st.session_state.gedung = load_csv(FILE_GEDUNG, KOLOM_GEDUNG)
if "jalur" not in st.session_state:
    st.session_state.jalur = load_csv(FILE_JALUR, KOLOM_JALUR)

gedung = st.session_state.gedung.copy()
jalur = normalisasi_jalur(st.session_state.jalur.copy())

# =====================================
# SIDEBAR / NAVIGASI
# =====================================
st.sidebar.title("🌐 UNDANA NETWORK")
st.sidebar.caption("Optimasi Jaringan Kabel Antar Gedung")
menu = st.sidebar.radio(
    "MENU UTAMA",
    [
        "Dashboard",
        "Manajemen Data Gedung",
        "Manajemen Data Jalur",
        "Visualisasi Graf Jaringan",
        "Proses Algoritma Kruskal",
        "Hasil Optimasi Jaringan",
        "Perbandingan Biaya",
        "Laporan Hasil Optimasi",
    ],
)
st.sidebar.caption("Algoritma: Kruskal — Minimum Spanning Tree")
st.sidebar.caption("Peta: OpenStreetMap / OSRM")


# =====================================
# PERHITUNGAN GLOBAL
# =====================================
mst, langkah = kruskal_biaya(jalur, gedung["kode"].astype(str).tolist())
biaya_mst = sum(float(e["Biaya (Rp)"]) for e in mst)
jarak_mst = sum(float(e["Jarak (meter)"]) for e in mst)
biaya_semua = float(jalur["Biaya (Rp)"].sum()) if not jalur.empty else 0
jarak_semua = float(jalur["Jarak (meter)"].sum()) if not jalur.empty else 0
jumlah_jalur_mst = len(mst)
connected = len(gedung) <= 1 or jumlah_jalur_mst == len(gedung) - 1


# =====================================
# DASHBOARD
if menu == "Dashboard":
    st.title("UNDANA Network Optimization")
    st.write(
        "Sistem manajemen dan optimasi jaringan kabel antar gedung Universitas Nusa Cendana."
    )

    # Logo UNDANA di tengah Dashboard
    kolom_logo = st.columns([0.8, 2, 1.2])

    kolom_logo = st.columns([1, 2, 1])

    with kolom_logo[1]:
        col_logo, col_alamat = st.columns([1, 2], vertical_alignment="bottom")

        with col_logo:
            st.image(
                "assets/logo_undana.png",
                width=180
            )

        with col_alamat:
            st.markdown(
                """
                <div style="
                    text-align: center;
                    padding-bottom: 8px;
                ">
                    <h3 style="margin-bottom: 5px;">
                        Universitas Nusa Cendana
                    </h3>
                    <p style="margin-top: 0;">
                        Jl. Adisucipto Penfui, Kupang, NTT
                    </p>
                </div>
                """,
                unsafe_allow_html=True
            )

    st.markdown("<div style='height: 40px;'></div>", unsafe_allow_html=True)

    # Profil Aplikasi
    st.subheader("Profil Aplikasi")
    st.write(
        "Aplikasi ini membantu mengelola data gedung dan jalur jaringan, "
        "menghitung rute alternatif, serta menentukan jaringan minimum "
        "menggunakan algoritma Kruskal."
    )

    st.subheader("Ringkasan Jaringan")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Jumlah Gedung", len(gedung))
    m2.metric("Jumlah Jalur", len(jalur))
    m3.metric("Biaya Semua Jalur", rp(biaya_semua))
    m4.metric("Biaya MST", rp(biaya_mst))

    m5, m6 = st.columns(2)
    m5.metric("Panjang Kabel MST", f"{jarak_mst:,.0f} m".replace(",", "."))
    m6.metric("Jalur MST", jumlah_jalur_mst)

    st.subheader("Peta Lokasi dan Jalur MST")
    if koordinat_valid(gedung):
        try:
            tampilkan_google_maps(gedung, mst, None, mst=True)
        except Exception as e:
            st.warning(f"Peta belum dapat ditampilkan: {e}")
    else:
        st.warning("Lengkapi koordinat latitude dan longitude pada data gedung.")

        

# =====================================
# MANAJEMEN GEDUNG
# =====================================
elif menu == "Manajemen Data Gedung":
    st.title("Manajemen Data Gedung UNDANA")
    st.caption("Kode gedung harus unik. Latitude dan longitude diperlukan untuk pengambilan rute otomatis.")

    with st.expander("Tambah Gedung Baru", expanded=True):
        with st.form("form_tambah_gedung"):
            kode = st.text_input("Kode gedung", placeholder="Contoh: G")
            nama = st.text_input("Nama gedung", placeholder="Contoh: Fakultas Sains dan Teknologi")
            alamat = st.text_input("Alamat / lokasi gedung")
            lat = st.number_input("Latitude", value=0.0, format="%.8f")
            lng = st.number_input("Longitude", value=0.0, format="%.8f")
            tambah = st.form_submit_button("Tambah Gedung", type="primary")

        if tambah:
            kode = kode.strip().upper()
            if not kode or not nama.strip():
                st.error("Kode dan nama gedung wajib diisi.")
            elif kode in gedung["kode"].astype(str).str.upper().tolist():
                st.error("Kode gedung sudah digunakan.")
            else:
                baru = pd.DataFrame([[kode, nama.strip(), alamat.strip(), lat, lng]], columns=KOLOM_GEDUNG)
                save_gedung(pd.concat([gedung, baru], ignore_index=True))
                st.success("Gedung berhasil ditambahkan.")
                st.rerun()

    st.subheader("Edit Data Gedung")
    edited_gedung = st.data_editor(
        gedung,
        num_rows="fixed",
        hide_index=True,
        use_container_width=True,
        key="editor_gedung",
    )
    if st.button("Simpan Perubahan Gedung", type="primary"):
        edited_gedung = edited_gedung[KOLOM_GEDUNG].copy()
        edited_gedung["kode"] = edited_gedung["kode"].astype(str).str.strip().str.upper()
        edited_gedung["nama"] = edited_gedung["nama"].astype(str).str.strip()
        if edited_gedung.empty:
            st.error("Minimal satu gedung harus tersedia.")
        elif edited_gedung["kode"].eq("").any() or edited_gedung["nama"].eq("").any():
            st.error("Kode dan nama gedung tidak boleh kosong.")
        elif edited_gedung["kode"].duplicated().any():
            st.error("Kode gedung tidak boleh duplikat.")
        else:
            save_gedung(edited_gedung)
            st.success("Data gedung diperbarui.")
            st.rerun()

    st.subheader("Hapus Gedung")
    if not gedung.empty:
        pilihan_hapus = st.selectbox(
            "Pilih gedung yang akan dihapus",
            gedung["kode"].astype(str),
            format_func=lambda k: f"{k} — {gedung.loc[gedung['kode'].astype(str) == k, 'nama'].iloc[0]}",
        )
        if st.button("Hapus Gedung Terpilih", type="secondary"):
            tersisa = gedung[gedung["kode"].astype(str) != pilihan_hapus].copy()
            save_gedung(tersisa)
            # Hapus jalur yang terkait gedung terhapus; jalur lainnya tetap disimpan.
            jalur_tersisa = jalur[
                (jalur["Asal"].astype(str) != pilihan_hapus)
                & (jalur["Tujuan"].astype(str) != pilihan_hapus)
            ]
            save_jalur(jalur_tersisa)
            st.success("Gedung dan jalur yang terkait telah dihapus.")
            st.rerun()

    st.subheader("Daftar Gedung")
    st.dataframe(gedung, hide_index=True, use_container_width=True)


# =====================================
# MANAJEMEN JALUR
# =====================================
elif menu == "Manajemen Data Jalur":
    st.title("Manajemen Data Jalur")
    st.write("Jalur dapat dibuat otomatis dari rute jalan peta atau diperbarui pada tabel.")

    # =====================================
    # PETA UNDANA - PILIH DAN TAMBAH GEDUNG
    # =====================================
    st.subheader("Peta UNDANA — Cari dan Tambah Gedung")

    st.caption(
        "Cari alamat gedung atau klik langsung pada peta "
        "untuk memilih lokasi gedung yang ingin ditambahkan."
    )

    # Inisialisasi koordinat pilihan
    if "pilih_lat" not in st.session_state:
        st.session_state.pilih_lat = -10.1550

    if "pilih_lng" not in st.session_state:
        st.session_state.pilih_lng = 123.6630

    if "pilih_alamat" not in st.session_state:
        st.session_state.pilih_alamat = ""

    # Pencarian lokasi menggunakan OpenStreetMap Nominatim
    with st.form("form_cari_lokasi"):
        alamat_cari = st.text_input(
            "Cari nama gedung atau alamat",
            placeholder="Contoh: Fakultas Kedokteran UNDANA, Kupang"
        )

        cari_lokasi = st.form_submit_button("Cari Lokasi")

    if cari_lokasi:
        if not alamat_cari.strip():
            st.warning("Masukkan nama gedung atau alamat terlebih dahulu.")
        else:
            try:
                with st.spinner("Mencari lokasi di OpenStreetMap..."):
                    hasil_lokasi = geocode_address(
                        alamat_cari.strip(),
                        None
                    )

                st.session_state.pilih_lat = float(hasil_lokasi["lat"])
                st.session_state.pilih_lng = float(hasil_lokasi["lng"])
                st.session_state.pilih_alamat = hasil_lokasi.get(
                    "alamat", alamat_cari.strip()
                )

                st.success("Lokasi ditemukan. Periksa titik pada peta.")

            except Exception as e:
                st.error(f"Gagal mencari lokasi: {e}")

    
                        # Peta dasar OpenStreetMap
    st.write("Latitude:", st.session_state.pilih_lat)
    st.write("Longitude:", st.session_state.pilih_lng)

    peta = folium.Map(
        location=[-10.153, 123.662],
        zoom_start=16,
        control_scale=True,
        tiles="OpenStreetMap"
    )

    # Tampilkan gedung yang sudah tersimpan
    for _, row in gedung.iterrows():
        try:
            lat_gedung = float(row["lat"])
            lng_gedung = float(row["lng"])

            folium.Marker(
                location=[lat_gedung, lng_gedung],
                tooltip=f'{row["kode"]} — {row["nama"]}',
                popup=(
                    f'<b>{row["nama"]}</b><br>'
                    f'Kode: {row["kode"]}'
                ),
                icon=folium.Icon(
                    color="blue",
                    icon="building",
                    prefix="fa"
                )
            ).add_to(peta)

        except (TypeError, ValueError):
            continue

    # Marker lokasi gedung yang sedang dipilih
    folium.Marker(
        location=[
            st.session_state.pilih_lat,
            st.session_state.pilih_lng
        ],
        tooltip="Lokasi gedung baru",
        popup="Lokasi yang akan ditambahkan",
        icon=folium.Icon(color="red", icon="plus")
    ).add_to(peta)

    st.info(
        "Klik pada peta untuk memilih koordinat gedung baru. "
        "Marker merah menunjukkan lokasi yang dipilih."
    )

    hasil_peta = st_folium(
        peta,
        height=480,
        use_container_width=True,
        key="peta_pilih_gedung_2026",
        returned_objects=["last_clicked"]
    )

    # Ambil koordinat dari klik peta
    if hasil_peta and hasil_peta.get("last_clicked"):
        klik = hasil_peta["last_clicked"]

        st.session_state.pilih_lat = float(klik["lat"])
        st.session_state.pilih_lng = float(klik["lng"])

    st.write("### Tambahkan Gedung ke Jaringan")

    with st.form("form_tambah_gedung_dari_peta"):
        kode_baru = st.text_input(
            "Kode gedung",
            placeholder="Contoh: G"
        )

        nama_baru = st.text_input(
            "Nama gedung",
            placeholder="Contoh: Fakultas Kedokteran"
        )

        alamat_baru = st.text_input(
            "Alamat gedung",
            value=st.session_state.pilih_alamat
        )

        lat_baru = st.number_input(
            "Latitude",
            value=float(st.session_state.pilih_lat),
            format="%.8f"
        )

        lng_baru = st.number_input(
            "Longitude",
            value=float(st.session_state.pilih_lng),
            format="%.8f"
        )

        simpan_gedung_peta = st.form_submit_button(
            "Tambah Gedung ke Jaringan",
            type="primary"
        )

    if simpan_gedung_peta:
        kode_baru = kode_baru.strip().upper()
        nama_baru = nama_baru.strip()

        kode_terdaftar = gedung["kode"].astype(str).str.upper().tolist()

        if not kode_baru or not nama_baru:
            st.error("Kode dan nama gedung wajib diisi.")

        elif kode_baru in kode_terdaftar:
            st.error("Kode gedung sudah terdaftar.")

        elif not (
            -90 <= lat_baru <= 90
            and -180 <= lng_baru <= 180
        ):
            st.error("Koordinat latitude atau longitude tidak valid.")

        else:
            gedung_baru = pd.DataFrame(
                [[
                    kode_baru,
                    nama_baru,
                    alamat_baru.strip(),
                    lat_baru,
                    lng_baru
                ]],
                columns=KOLOM_GEDUNG
            )

            gedung_gabungan = pd.concat(
                [gedung, gedung_baru],
                ignore_index=True
            )

            save_gedung(gedung_gabungan)

            st.success(
                f"Gedung {nama_baru} berhasil ditambahkan. "
                "Sekarang perbarui matriks jalur agar gedung baru "
                "ikut dihitung oleh OSRM."
            )

            st.rerun()

    st.divider()



    biaya_per_meter = st.number_input(
        "Estimasi biaya kabel dan pemasangan per meter (Rp)",
        min_value=0,
        value=100000,
        step=10000,
        key="harga_meter",
    )

    st.caption(
        "Jarak dan durasi diambil dari Google Maps Routes API. "
        "Jika durasi tidak tersedia, digunakan simulasi kecepatan "
        "30 km/jam. Biaya menggunakan tarif simulasi per meter."
    )

    if st.button(
        "Ambil / Perbarui Semua Jarak Rute dari Google Maps",
        type="primary",
        use_container_width=True,
    ):
        if len(gedung) < 2:
            st.error("Minimal dua gedung diperlukan.")

        elif not koordinat_valid(gedung):
            st.error(
                "Koordinat semua gedung harus lengkap dan valid."
            )

        else:
            try:
                # Ambil Google Maps Server API Key
                maps_api_key = st.secrets.get(
                    "MAPS_SERVER_API_KEY",
                    ""
                )

                if not maps_api_key:
                    st.error(
                        "MAPS_SERVER_API_KEY belum diatur "
                        "di file .streamlit/secrets.toml."
                    )
                else:
                    with st.spinner(
                        "Mengambil jarak rute dari Google Maps..."
                    ):
                        route_edges = compute_route_matrix(
                            gedung,
                            maps_api_key,
                        )

                        for edge in route_edges:
                            jarak = float(
                                edge["Jarak (meter)"]
                            )

                            # Durasi dari Google Maps
                            try:
                                durasi = float(
                                    edge.get(
                                        "Durasi (menit)",
                                        0
                                    )
                                )
                            except (TypeError, ValueError):
                                durasi = 0

                            # Simulasi durasi jika tidak tersedia
                            if durasi <= 0:
                                durasi = jarak / 500

                            edge["Durasi (menit)"] = round(
                                durasi,
                                2,
                            )

                            # Simulasi biaya kabel
                            edge["Biaya (Rp)"] = round(
                                jarak * biaya_per_meter
                            )

                        route_df = pd.DataFrame(
                            route_edges,
                            columns=KOLOM_JALUR,
                        )

                        save_jalur(route_df)

                    st.success(
                        f"{len(route_df)} jalur berhasil "
                        "diperbarui dari Google Maps."
                    )

                    st.rerun()

            except Exception as e:
                st.error(
                    f"Gagal mengambil rute Google Maps: {e}"
                )

    st.divider()

    st.subheader("Edit / Tambah / Hapus Jalur")
    st.caption("Tabel ini dapat diedit. Data jalur yang diubah manual akan menjadi data tersimpan; untuk jarak rute aktual gunakan tombol ambil rute dari peta.")

    editor_jalur = st.data_editor(
        jalur,
        num_rows="dynamic",
        hide_index=True,
        use_container_width=True,
        key="editor_jalur",
        column_config={
            "Asal": st.column_config.SelectboxColumn("Asal", options=gedung["kode"].astype(str).tolist()),
            "Tujuan": st.column_config.SelectboxColumn("Tujuan", options=gedung["kode"].astype(str).tolist()),
            "Jarak (meter)": st.column_config.NumberColumn("Jarak (meter)", min_value=0),
            "Durasi (menit)": st.column_config.NumberColumn("Durasi (menit)", min_value=0),
            "Biaya (Rp)": st.column_config.NumberColumn("Biaya (Rp)", min_value=0),
        },
    )
    if st.button("Simpan Data Jalur", type="primary"):
        fixed = normalisasi_jalur(editor_jalur)
        fixed = fixed[fixed["Asal"] != fixed["Tujuan"]]
        if fixed[["Asal", "Tujuan"]].duplicated().any():
            st.error("Pasangan asal-tujuan duplikat. Periksa data jalur.")
        else:
            save_jalur(fixed)
            st.success("Data jalur tersimpan.")
            st.rerun()

    st.subheader("Data Jalur Tersimpan")
    st.dataframe(jalur, hide_index=True, use_container_width=True)


# =====================================
# VISUALISASI GRAF
# =====================================
elif menu == "Visualisasi Graf Jaringan":
    st.title("Visualisasi Graf Jaringan")
    if jalur.empty:
        st.warning("Belum ada data jalur. Ambil rute dari peta terlebih dahulu.")
    else:
        tab1, tab2 = st.tabs(["Graf Sebelum Kruskal", "Graf Sesudah Kruskal"])
        with tab1:
            fig = gambar_graf(jalur, gedung, title="Graf Awal — Semua Jalur Alternatif")
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            st.subheader("Peta jalur alternatif")
            if koordinat_valid(gedung):
                try:
                    tampilkan_google_maps(gedung, jalur.to_dict("records"), None, mst=False)
                except Exception as e:
                    st.warning(f"Peta rute belum tersedia: {e}")
            st.dataframe(jalur, hide_index=True, use_container_width=True)
        with tab2:
            fig = gambar_graf(jalur, gedung, selected=mst, title="Graf MST — Jalur Terpilih Kruskal")
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            if koordinat_valid(gedung):
                try:
                    tampilkan_google_maps(gedung, mst, None, mst=True)
                except Exception as e:
                    st.warning(f"Peta MST belum tersedia: {e}")
            st.dataframe(pd.DataFrame(mst), hide_index=True, use_container_width=True)


# =====================================
# PROSES KRUSKAL
# =====================================
elif menu == "Proses Algoritma Kruskal":
    st.title("Proses Algoritma Kruskal")
    if jalur.empty:
        st.warning("Belum ada data jalur untuk diproses.")
    else:
        st.write("Jalur diurutkan berdasarkan biaya terkecil. Jalur dipilih jika tidak membentuk siklus.")
        st.subheader("Langkah pemilihan jalur")
        st.dataframe(pd.DataFrame(langkah), hide_index=True, use_container_width=True)
        if connected:
            st.success(f"MST terbentuk: {len(mst)} jalur menghubungkan {len(gedung)} gedung.")
        else:
            st.warning("Graf belum terhubung penuh. Periksa apakah semua gedung memiliki jalur yang tersambung.")
        st.caption("Bobot utama Kruskal: Biaya (Rp). Jika biaya sama, jarak menjadi pembanding berikutnya.")


# =====================================
# HASIL OPTIMASI
# =====================================
elif menu == "Hasil Optimasi Jaringan":
    st.title("Hasil Optimasi Jaringan")
    a, b, c, d = st.columns(4)
    a.metric("Jalur Terpilih", len(mst))
    b.metric("Total Panjang Kabel", f"{jarak_mst:,.0f} m".replace(",", "."))
    c.metric("Total Biaya Minimum", rp(biaya_mst))
    d.metric("Jumlah Gedung", len(gedung))

    if not connected:
        st.warning("MST belum menghubungkan seluruh gedung karena graf jalur belum terhubung.")
    if mst:
        st.subheader("Jalur Kabel Terpilih")
        st.dataframe(pd.DataFrame(mst), hide_index=True, use_container_width=True)
        st.subheader("Visualisasi Graf MST")
        fig = gambar_graf(jalur, gedung, selected=mst, title="Minimum Spanning Tree")
        st.pyplot(fig, use_container_width=True)
        plt.close(fig)
        st.subheader("Peta rute MST")
        if koordinat_valid(gedung):
            try:
                tampilkan_google_maps(gedung, mst, None, mst=True)
            except Exception as e:
                st.warning(f"Peta MST belum tersedia: {e}")


# =====================================
# PERBANDINGAN BIAYA
# =====================================
elif menu == "Perbandingan Biaya":
    st.title("Perbandingan Biaya Jaringan")
    if jalur.empty:
        st.warning("Belum ada data jalur.")
    else:
        a, b, c = st.columns(3)
        a.metric("Biaya Semua Jalur", rp(biaya_semua))
        b.metric("Biaya MST", rp(biaya_mst))
        c.metric("Selisih Skenario", rp(max(0, biaya_semua - biaya_mst)))

        fig, ax = plt.subplots(figsize=(7.5, 4.2))
        ax.bar(["Semua jalur alternatif", "Hasil Kruskal (MST)"], [biaya_semua, biaya_mst])
        ax.set_ylabel("Estimasi biaya (Rp)")
        ax.set_title("Perbandingan Estimasi Biaya")
        ax.ticklabel_format(axis="y", style="plain")
        ax.grid(axis="y", alpha=0.25)
        fig.tight_layout()
        st.pyplot(fig, use_container_width=True)
        plt.close(fig)

        if biaya_semua > 0:
            st.metric("Persentase selisih terhadap skenario semua jalur",
                      f"{max(0, biaya_semua - biaya_mst) / biaya_semua * 100:.2f}%")
        st.info("Biaya semua jalur adalah skenario jika seluruh jalur alternatif dipasang. Selisihnya bukan otomatis penghematan aktual.")


# =====================================
# LAPORAN
# =====================================
elif menu == "Laporan Hasil Optimasi":
    st.title("Laporan Hasil Optimasi")
    ringkasan = {
        "Tanggal laporan": pd.Timestamp.now().strftime("%d-%m-%Y %H:%M"),
        "Jumlah gedung": len(gedung),
        "Jumlah jalur alternatif": len(jalur),
        "Jumlah jalur MST": len(mst),
        "Total panjang kabel MST": f"{jarak_mst:,.0f} meter".replace(",", "."),
        "Total biaya MST": rp(biaya_mst),
        "Graf terhubung": "Ya" if connected else "Belum",
    }
    for key, value in ringkasan.items():
        st.write(f"**{key}:** {value}")

    st.subheader("Tabel Jalur Terpilih")
    st.dataframe(pd.DataFrame(mst), hide_index=True, use_container_width=True)

    excel_buffer = io.BytesIO()
    with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
        pd.DataFrame(mst, columns=KOLOM_JALUR).to_excel(writer, index=False, sheet_name="Jalur MST")
        jalur.to_excel(writer, index=False, sheet_name="Semua Jalur")
        gedung.to_excel(writer, index=False, sheet_name="Data Gedung")
        pd.DataFrame(langkah).to_excel(writer, index=False, sheet_name="Proses Kruskal")
    excel_buffer.seek(0)

    st.download_button(
        "Unduh Tabel Excel",
        data=excel_buffer,
        file_name="laporan_optimasi_undana.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

    try:
        pdf_buffer = buat_pdf(ringkasan, mst)
        st.download_button(
            "Unduh Laporan PDF",
            data=pdf_buffer,
            file_name="laporan_optimasi_undana.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    except Exception as e:
        st.warning(f"Fitur PDF memerlukan library reportlab. Detail: {e}")

    if st.button("Simpan Hasil Perhitungan ke CSV", type="primary"):
        pd.DataFrame(mst, columns=KOLOM_JALUR).to_csv(DATA_DIR / "hasil_mst.csv", index=False)
        pd.DataFrame(langkah).to_csv(DATA_DIR / "proses_kruskal.csv", index=False)
        st.success("Hasil MST dan proses Kruskal disimpan di folder data.")


# =====================================
# FOOTER
# =====================================
st.divider()
st.caption("UNDANA Network Optimization | OpenStreetMap / OSRM | Algoritma Kruskal | Demonstrasi Akademik")
