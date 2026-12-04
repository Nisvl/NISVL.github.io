"""Gennemsnitlig afstand pr. sogn og pr. kommune -> GeoJSON (WGS84) til kort."""
import csv, json, os, sys, urllib.request
import numpy as np
import shapely
from shapely import wkt
from shapely.ops import transform
from pyproj import Transformer

URL = "https://graphql.datafordeler.dk/flexibleCurrent/v1/?apiKey=" + os.environ["DATAFORDELER_APIKEY"]
VT = "2026-12-04T00:00:00Z"

def hent(entity, fields):
    if os.path.exists(entity + ".json"):
        return json.load(open(entity + ".json"))
    out, cur = [], None
    while True:
        after = f', after:"{cur}"' if cur else ""
        q = f'{{ {entity}(first:100{after}, virkningstid:"{VT}"){{ nodes {{ {fields} }} pageInfo{{hasNextPage endCursor}} }} }}'
        req = urllib.request.Request(URL, json.dumps({"query": q}).encode(), {"Content-Type": "application/json"})
        d = json.load(urllib.request.urlopen(req, timeout=300))["data"][entity]
        out += d["nodes"]
        if not d["pageInfo"]["hasNextPage"]:
            break
        cur = d["pageInfo"]["endCursor"]
    json.dump(out, open(entity + ".json", "w"))
    return out

adr = list(csv.DictReader(open("afstand_screening_sdk.csv", encoding="utf-8-sig"), delimiter=";"))
P = shapely.points([float(a["x"]) for a in adr], [float(a["y"]) for a in adr])
typer = ["øjenlæge", "diabetesambulatorium", "alle"]
D = {t: np.array([float(a[f"km_{t}"].replace(",", ".")) for a in adr]) for t in typer}
to_wgs = Transformer.from_crs(25832, 4326, always_xy=True).transform

def lag(entity, fields, navnfelt, kodefelt, fn):
    nodes = hent(entity, f"id_lokalId {fields} geometri {{ wkt }}")
    geoms = [wkt.loads(n["geometri"]["wkt"]) for n in nodes]
    tree = shapely.STRtree(geoms)
    pi, gi = tree.query(P, predicate="within")
    idx = np.full(len(adr), -1)
    idx[pi] = gi
    print(entity, "adresser uden område:", (idx < 0).sum(), file=sys.stderr)
    feats = []
    for g in np.unique(idx[idx >= 0]):
        m = idx == g
        n = nodes[g]
        props = {"navn": n[navnfelt], "kode": n.get(kodefelt, ""), "antal_adresser": int(m.sum())}
        for t in typer:
            props[f"gns_{t}"] = round(float(D[t][m].mean()), 2)
            props[f"median_{t}"] = round(float(np.median(D[t][m])), 2)
            props[f"max_{t}"] = round(float(D[t][m].max()), 2)
        geom = transform(to_wgs, geoms[g].simplify(40, preserve_topology=True))
        geom = shapely.set_precision(geom, 1e-5)
        feats.append({"type": "Feature", "properties": props, "geometry": shapely.geometry.mapping(geom)})
    json.dump({"type": "FeatureCollection", "features": feats}, open(fn, "w", encoding="utf-8"), ensure_ascii=False)
    with open(fn.replace(".geojson", ".csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        keys = list(feats[0]["properties"])
        w.writerow(keys)
        for ft in sorted(feats, key=lambda x: x["properties"]["navn"]):
            w.writerow([str(ft["properties"][k]).replace(".", ",") if isinstance(ft["properties"][k], float) else ft["properties"][k] for k in keys])
    print(fn, len(feats), "områder", file=sys.stderr)

lag("DAGI_Kommuneinddeling", "navn kommunekode", "navn", "kommunekode", "kommuner_afstand.geojson")
lag("DAGI_Sogneinddeling", "navn sognekode", "navn", "sognekode", "sogne_afstand.geojson")

# screeningssteder i/nær regionen til kortet
st = []
for fn in ["screen_oejenlaeger.csv", "screen_diabetes.csv"]:
    for s in csv.DictReader(open(fn, encoding="utf-8"), delimiter=";"):
        lon, lat = to_wgs(float(s["x"]), float(s["y"]))
        if 8.0 < lon < 11.2 and 54.7 < lat < 56.0:
            st.append({"type": s["type"], "navn": s["navn"], "adresse": f'{s["adresse"]}, {s["postnr"]} {s["by"]}', "lon": round(lon, 5), "lat": round(lat, 5)})
json.dump(st, open("steder.json", "w", encoding="utf-8"), ensure_ascii=False)
print("steder", len(st), file=sys.stderr)
