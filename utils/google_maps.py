
import json
import html
import requests
import pandas as pd


# =========================================
# KONFIGURASI GEOCODING
# =========================================

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

HEADERS = {
    "User-Agent": "UNDANA-Network-Optimization/1.0 (student project)"
}


# =========================================
# GEOCODING ALAMAT
# =========================================

def geocode_address(address, api_key=None):
    """
    Mencari koordinat alamat menggunakan OpenStreetMap Nominatim.
    """

    response = requests.get(
        NOMINATIM_URL,
        params={
            "q": address,
            "format": "jsonv2",
            "limit": 1,
        },
        headers=HEADERS,
        timeout=30,
    )

    response.raise_for_status()

    results = response.json()

    if not results:
        raise ValueError(
            f"Alamat tidak ditemukan: {address}"
        )

    item = results[0]

    return {
        "lat": float(item["lat"]),
        "lng": float(item["lon"]),
        "alamat": item.get("display_name", address),
    }


# =========================================
# GOOGLE MAPS ROUTES API
# =========================================

def compute_route_matrix(gedung, api_key=None):
    """
    Mengambil jarak dan durasi rute antar gedung
    menggunakan Google Maps Routes API.

    Jarak dan durasi berasal dari Google Maps.
    Fungsi ini tidak menggunakan OSRM.

    Untuk graf tidak berarah, jika rute dua arah tersedia,
    digunakan rute dengan jarak lebih pendek dari hasil Google Maps.
    """

    if gedung is None or len(gedung) < 2:
        raise ValueError(
            "Minimal harus ada 2 gedung."
        )

    if not api_key:
        raise ValueError(
            "Google Maps Server API Key belum tersedia."
        )

    required_columns = {
        "kode",
        "lat",
        "lng",
    }

    missing_columns = (
        required_columns - set(gedung.columns)
    )

    if missing_columns:
        raise ValueError(
            "Kolom gedung belum lengkap: "
            + ", ".join(sorted(missing_columns))
        )

    count = len(gedung)

    # Google Routes API membatasi matriks
    # hingga 625 elemen per permintaan.
    if count * count > 625:
        raise ValueError(
            "Jumlah gedung terlalu banyak untuk satu "
            "permintaan Google Maps Routes API. "
            "Maksimal 25 gedung."
        )

    origins = []
    destinations = []

    # =====================================
    # VALIDASI DAN PENYUSUNAN KOORDINAT
    # =====================================

    for _, row in gedung.iterrows():

        try:
            lat = float(row["lat"])
            lng = float(row["lng"])

        except (TypeError, ValueError):
            raise ValueError(
                f"Koordinat gedung "
                f"{row.get('kode', '')} tidak valid."
            )

        if not (
            -90 <= lat <= 90
            and -180 <= lng <= 180
        ):
            raise ValueError(
                f"Koordinat gedung "
                f"{row.get('kode', '')} di luar rentang."
            )

        waypoint = {
            "waypoint": {
                "location": {
                    "latLng": {
                        "latitude": lat,
                        "longitude": lng,
                    }
                }
            }
        }

        origins.append(waypoint)
        destinations.append(waypoint)

    # =====================================
    # GOOGLE MAPS ROUTES API
    # =====================================

    url = (
        "https://routes.googleapis.com/"
        "distanceMatrix/v2:computeRouteMatrix"
    )

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": (
            "originIndex,"
            "destinationIndex,"
            "distanceMeters,"
            "duration,"
            "status,"
            "condition"
        ),
    }

    payload = {
        "origins": origins,
        "destinations": destinations,
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_UNAWARE",
        "units": "METRIC",
    }

    response = requests.post(
        url,
        headers=headers,
        json=payload,
        timeout=120,
    )

    if not response.ok:
        raise RuntimeError(
            f"Google Maps API error "
            f"{response.status_code}: "
            f"{response.text}"
        )

    result = response.json()

    if not isinstance(result, list):
        raise RuntimeError(
            "Respons Google Maps tidak sesuai format."
        )

    # =====================================
    # MEMBACA HASIL GOOGLE MAPS
    # =====================================

    matrix = {}

    for item in result:

        status = item.get("status", {})

        if (
            status
            and status.get("code", 0) != 0
        ):
            continue

        if item.get("condition") != "ROUTE_EXISTS":
            continue

        i = item.get("originIndex")
        j = item.get("destinationIndex")

        if (
            i is None
            or j is None
            or i == j
        ):
            continue

        jarak = item.get("distanceMeters")

        if jarak is None:
            continue

        # Durasi Google Maps dalam detik.
        duration_text = item.get(
            "duration",
            "0s",
        )

        try:
            durasi_detik = float(
                str(duration_text).replace("s", "")
            )

        except (TypeError, ValueError):
            durasi_detik = 0

        matrix[(i, j)] = {
            "jarak": float(jarak),
            "durasi": durasi_detik / 60,
        }

    # =====================================
    # MEMBENTUK GRAF JALUR
    # =====================================

    edges = []

    for i in range(count):

        for j in range(i + 1, count):

            forward = matrix.get((i, j))
            reverse = matrix.get((j, i))

            valid_routes = [
                route
                for route in (forward, reverse)
                if route is not None
            ]

            if not valid_routes:
                continue

            # Pilih rute dengan jarak terpendek
            # dari hasil Google Maps dua arah.
            selected_route = min(
                valid_routes,
                key=lambda route: route["jarak"],
            )

            jarak = round(
                selected_route["jarak"]
            )

            durasi = round(
                selected_route["durasi"],
                2,
            )

            edges.append({
                "Asal": str(
                    gedung.iloc[i]["kode"]
                ),
                "Tujuan": str(
                    gedung.iloc[j]["kode"]
                ),
                "Jarak (meter)": jarak,
                "Durasi (menit)": durasi,
            })

    if not edges:
        raise ValueError(
            "Google Maps tidak menemukan rute. "
            "Periksa koordinat gedung dan akses "
            "Google Maps Routes API."
        )

    return edges


# =========================================
# MENAMPILKAN PETA JARINGAN
# =========================================

def tampilkan_google_maps(
    gedung,
    edges,
    api_key=None,
    mst=False,
):
    """
    Menampilkan peta jaringan menggunakan Leaflet
    dengan peta dasar OpenStreetMap.

    Garis koneksi pada peta merupakan garis
    penghubung antar gedung, bukan geometri
    rute jalan Google Maps.

    Data jarak dan durasi yang tersimpan
    tetap berasal dari Google Maps Routes API.
    """

    import streamlit.components.v1 as components

    buildings = []

    for _, row in gedung.iterrows():

        try:
            lat = float(row["lat"])
            lng = float(row["lng"])

        except (TypeError, ValueError):
            continue

        buildings.append({
            "kode": str(row["kode"]),
            "nama": str(row["nama"]),
            "lat": lat,
            "lng": lng,
        })

    map_edges = [
        {
            "asal": str(edge["Asal"]),
            "tujuan": str(edge["Tujuan"]),
        }
        for edge in (edges or [])
    ]

    buildings_json = json.dumps(
        buildings,
        ensure_ascii=False,
    ).replace("</", "<\\/")

    edges_json = json.dumps(
        map_edges,
        ensure_ascii=False,
    ).replace("</", "<\\/")

    line_color = (
        "#16a34a"
        if mst
        else "#64748b"
    )

    line_weight = (
        5
        if mst
        else 3
    )

    page = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="UTF-8">

      <meta
        name="viewport"
        content="width=device-width, initial-scale=1.0"
      >

      <link
        rel="stylesheet"
        href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
      >

      <style>
        html, body {{
          margin: 0;
          padding: 0;
          height: 100%;
        }}

        #map {{
          height: 580px;
          width: 100%;
        }}
      </style>
    </head>

    <body>

      <div id="map"></div>

      <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>

      <script>
        const buildings = {buildings_json};
        const edges = {edges_json};

        const lineColor = "{line_color}";
        const lineWeight = {line_weight};

        const map = L.map("map");

        L.tileLayer(
          "https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png",
          {{
            maxZoom: 19,
            attribution:
              '&copy; OpenStreetMap contributors'
          }}
        ).addTo(map);

        const locations = {{}};
        const bounds = [];

        // =================================
        // MARKER GEDUNG
        // =================================

        buildings.forEach(b => {{

          const point = [
            b.lat,
            b.lng
          ];

          locations[b.kode] = point;
          bounds.push(point);

          const popupContent =
            "<b>" +
            {json.dumps("", ensure_ascii=False)} +
            "</b>";

          L.marker(point)
            .addTo(map)
            .bindPopup(
              "<b>" +
              String(b.nama).replace(/</g, "&lt;") +
              "</b><br>Kode: " +
              String(b.kode).replace(/</g, "&lt;")
            );
        }});

        // =================================
        // GARIS KONEKSI ANTAR GEDUNG
        // =================================

        const routeLayer =
          L.featureGroup().addTo(map);

        edges.forEach(edge => {{

          const start =
            locations[edge.asal];

          const end =
            locations[edge.tujuan];

          if (!start || !end) {{
            return;
          }}

          L.polyline(
            [start, end],
            {{
              color: lineColor,
              weight: lineWeight,
              opacity: 0.85,
              dashArray: {str(mst).lower()} ? null : "6,5"
            }}
          ).addTo(routeLayer);

        }});

        // =================================
        // ZOOM PETA
        // =================================

        if (bounds.length > 0) {{

          map.fitBounds(
            bounds,
            {{
              padding: [25, 25]
            }}
          );

        }} else {{

          map.setView(
            [-10.16, 123.67],
            14
          );

        }}
      </script>

    </body>
    </html>
    """

    components.html(
        page,
        height=590,
        scrolling=False,
    )
