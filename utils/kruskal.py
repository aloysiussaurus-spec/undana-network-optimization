
def hitung_kruskal(df, daftar_gedung):
    parent = {kode: kode for kode in daftar_gedung}
    rank = {kode: 0 for kode in daftar_gedung}

    def find(x):
        if parent[x] != x:
            parent[x] = find(parent[x])
        return parent[x]

    def union(a, b):
        a = find(a)
        b = find(b)

        if a == b:
            return False

        if rank[a] < rank[b]:
            a, b = b, a

        parent[b] = a

        if rank[a] == rank[b]:
            rank[a] += 1

        return True

    data = df.sort_values(
        ["Jarak (meter)", "Asal", "Tujuan"]
    )

    terpilih = []
    langkah = []

    for _, e in data.iterrows():
        asal = e["Asal"]
        tujuan = e["Tujuan"]

        dipilih = union(asal, tujuan)

        langkah.append({
            "Jalur": f"{asal} - {tujuan}",
            "Jarak": e["Jarak (meter)"],
            "Biaya": e["Biaya (Rp)"],
            "Keputusan": (
                "Dipilih"
                if dipilih
                else "Ditolak (membentuk siklus)"
            )
        })

        if dipilih:
            terpilih.append(e.to_dict())

        if len(terpilih) == len(daftar_gedung) - 1:
            break

    return terpilih, langkah
