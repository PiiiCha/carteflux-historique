"""PROSPECTOR - collecte horaire CarteFlux (RTE).

CarteFlux ne publie que la dernière heure : ce script, lancé toutes les heures par le
Planificateur de tâches Windows, ajoute la photo du moment à un historique.

Sorties (dossier HISTO, un fichier par mois, faciles à ouvrir dans Excel ou pandas) :
  sites_AAAA-MM.csv.gz       horodate;site;prod_MW;conso_MW   (gzip, lisible par pandas / 7-Zip)
  production_AAAA-MM.csv.gz  horodate;zone;filiere;MW         (bilan par région)
  sites_coordonnees.csv      site;lon;lat
  segments_AAAA-MM.csv.gz    horodate;IDR;ETAT   (lignes 225/400 kV, classe de transit 1 à 5)
  sens_AAAA-MM.csv.gz        horodate;IDR;SENS   (1 : sens de la géométrie de référence, -1 : inverse)
  segments_geometrie.geojson tracé symbolique des lignes 225/400 kV
  collecte.log            une ligne par passage

Aucune dépendance hors bibliothèque standard Python.
"""
import csv, gzip, io, json, os, sys, time, urllib.request
from datetime import datetime

BASE = "https://backend-carteflux.cloud-rte-france.com"
HERE = os.path.dirname(os.path.abspath(__file__))
HISTO = os.environ.get("PROSPECTOR_CARTEFLUX", os.path.join(HERE, "..", "..", "Python", "CarteFlux", "historique"))


def get(path, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(BASE + path, headers={"User-Agent": "Enerdigit-PROSPECTOR/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # réseau, proxy, maintenance RTE
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))


def known_stamps(path):
    """Horodates déjà présentes dans le fichier du mois (évite les doublons)."""
    if not os.path.exists(path):
        return set()
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return {line.split(";", 1)[0] for line in f if line[:2] == "20"}


def append(path, header, rows):
    """Ajoute un membre gzip au fichier du mois (un fichier gzip peut en contenir plusieurs)."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    if not os.path.exists(path):
        w.writerow(header)
    w.writerows(rows)
    with gzip.open(path, "at", encoding="utf-8") as f:
        f.write(buf.getvalue())


def save_coords(coords):
    path = os.path.join(HISTO, "sites_coordonnees.csv")
    old = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = {l.split(";")[0]: l for l in f.read().splitlines()[1:]}
    if set(coords) - set(old):
        old.update({k: f"{k};{v[0]};{v[1]}" for k, v in coords.items()})
        with open(path, "w", encoding="utf-8") as f:
            f.write("site;lon;lat\n" + "\n".join(sorted(old.values())) + "\n")


def stamp(s):
    return (s or "").replace("T", " ")[:16]


def collect_sites(data):
    rows, stamps, coords = [], set(), {}
    for ft in data.get("features", []):
        p = ft.get("properties", {})
        v = p.get("values") or [p.get("Prod"), p.get("Conso")]
        c = (ft.get("geometry") or {}).get("coordinates") or [None, None]
        h = stamp(p.get("CREATION_DATE"))
        stamps.add(h)
        rows.append([h, p.get("SITE"), v[0], v[1]])
        if c[0]:
            coords[p.get("SITE")] = (round(c[0], 5), round(c[1], 5))
    save_coords(coords)
    return rows, stamps


def collect_segments(data):
    """Lignes 225/400 kV : niveau de flux CarteFlux (ETAT 1 à 5) ; géométrie symbolique gardée une fois."""
    feats = data.get("features") if isinstance(data, dict) else None
    if feats is None:  # liste brute
        feats = [{"geometry": {"type": "LineString", "coordinates": x.get("coordinates", [])},
                  "properties": {k: v for k, v in x.items() if k != "coordinates"}} for x in data]
    rows, geo, first = [], {}, {}
    for ft in feats:
        p = ft.get("properties", {})
        rows.append([stamp(p.get("CREATION_DATE")), p.get("IDR"), p.get("ETAT")])
        c = (ft.get("geometry") or {}).get("coordinates") or []
        if c:
            first[p.get("IDR")] = c[0]
        geo[p.get("IDR")] = {"type": "Feature", "geometry": ft.get("geometry"),
                             "properties": {"IDR": p.get("IDR"), "Voltage": p.get("Voltage")}}
    gpath = os.path.join(HISTO, "segments_geometrie.geojson")
    old = {}
    if os.path.exists(gpath):
        with open(gpath, encoding="utf-8") as f:
            old = {x["properties"]["IDR"]: x for x in json.load(f)["features"]}
    if set(geo) - set(old):
        old.update(geo)
        with open(gpath, "w", encoding="utf-8") as f:
            json.dump({"type": "FeatureCollection", "features": list(old.values())}, f, ensure_ascii=False)
    # Sens du transit : CarteFlux oriente chaque tracé dans le sens du flux (les flèches animées vont du 1er au dernier point).
    # SENS = 1 si le tracé du relevé a le même sens que la géométrie de référence gardée, -1 s'il est inversé.
    rnd = lambda q: (round(q[0], 4), round(q[1], 4))
    sens = []
    for idr, c0 in first.items():
        ref = (old.get(idr) or {}).get("geometry", {}).get("coordinates") or []
        if len(ref) > 1:
            sv = 1 if rnd(c0) == rnd(ref[0]) else -1 if rnd(c0) == rnd(ref[-1]) else 0
            sens.append([rows[0][0] if rows else "", idr, sv])
    collect_segments.sens = sens
    return rows


def collect_production(data):
    h = stamp(data.get("horodate"))
    rows = []
    for zone, blocs in (data.get("data") or {}).items():
        for bloc in blocs.values():
            for it in bloc:
                rows.append([h, zone, it.get("code"), it.get("value")])
    return rows, h


def main():
    os.makedirs(HISTO, exist_ok=True)
    log = open(os.path.join(HISTO, "collecte.log"), "a", encoding="utf-8")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    try:
        rows, stamps = collect_sites(get("/sites"))
        h = max(stamps) if stamps else now
        path = os.path.join(HISTO, f"sites_{h[:7]}.csv.gz")
        if h in known_stamps(path):
            msg = f"{now} sites {h} déjà collecté"
        else:
            append(path, ["horodate", "site", "prod_MW", "conso_MW"], rows)
            msg = f"{now} sites {h} : {len(rows)} postes"
        try:
            srows = collect_segments(get("/segments"))
            if srows:
                sh = max(r[0] for r in srows)
                spath = os.path.join(HISTO, f"segments_{sh[:7]}.csv.gz")
                if sh not in known_stamps(spath):
                    append(spath, ["horodate", "IDR", "ETAT"], srows)
                    sens = [[sh, i, v] for _, i, v in getattr(collect_segments, "sens", [])]
                    if sens:
                        append(os.path.join(HISTO, f"sens_{sh[:7]}.csv.gz"), ["horodate", "IDR", "SENS"], sens)
        except Exception as e:
            msg += f" ; lignes non collectées ({e})"
        try:
            prows, ph = collect_production(get("/production"))
            ppath = os.path.join(HISTO, f"production_{ph[:7]}.csv.gz")
            if prows and ph not in known_stamps(ppath):
                append(ppath, ["horodate", "zone", "filiere", "MW"], prows)
        except Exception as e:
            msg += f" ; production non collectée ({e})"
        log.write(msg + "\n")
        print(msg)
    except Exception as e:
        log.write(f"{now} ERREUR {e}\n")
        print("ERREUR", e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
