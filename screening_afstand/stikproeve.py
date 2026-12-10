"""Uafhængig kontrol af 100 tilfældige adresser."""
import csv, gzip, json, os, random, re, sys, urllib.request
from pyproj import Transformer, Geod

URL = "https://graphql.datafordeler.dk/flexibleCurrent/v1/?apiKey=" + os.environ["DATAFORDELER_APIKEY"]
VT = "2026-12-09T00:00:00Z"
def q(query):
    req = urllib.request.Request(URL, json.dumps({"query": query}).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=120))["data"]
def esc(s): return s.replace("\\", "\\\\").replace('"', '\\"')
def punkt(ids):
    d = q(f'{{ DAR_Adressepunkt(first:100, virkningstid:"{VT}", where:{{id_lokalId:{{in:{json.dumps(ids)}}}}}){{ nodes {{ id_lokalId position {{ wkt }} }} }} }}')
    return {n["id_lokalId"]: tuple(map(float, n["position"]["wkt"].split("(")[1].rstrip(")").split())) for n in d["DAR_Adressepunkt"]["nodes"]}
def husnr(where):
    return q(f'{{ DAR_Husnummer(first:20, virkningstid:"{VT}", where:{where}){{ nodes {{ adgangsadressebetegnelse adgangspunkt status }} }} }}')["DAR_Husnummer"]["nodes"]

to_wgs = Transformer.from_crs(25832, 4326, always_xy=True).transform
geod = Geod(ellps="WGS84")

rows = list(csv.DictReader(gzip.open("/home/user/NISVL.github.io/screening_afstand/afstand_screening_dk.csv.gz", "rt", encoding="utf-8-sig"), delimiter=";"))
random.seed(20261209)
sample = random.sample(rows, 100)

# 1. adresser slået op igen på teksten
nodes = {}
for a in sample:
    n = [x for x in husnr(f'{{adgangsadressebetegnelse:{{eq:"{esc(a["adresse"])}"}}}}') if x["status"] == "3"]
    nodes[a["husnummer_id"]] = n[0]["adgangspunkt"] if n else None
pts = punkt([v for v in nodes.values() if v])

# 2. screeningssteder: SOR-koordinat mod DAR-opslag på adressen
steder = []
for fn, typ in [("screen_oejenlaeger.csv", "øjenlæge"), ("screen_diabetes.csv", "hospital")]:
    for s in csv.DictReader(open(fn, encoding="utf-8"), delimiter=";"):
        s["typ"] = typ; steder.append(s)
def dar_for_sted(s):
    m = re.match(r"^(.*?\D)\s+(\d+[A-Z]?)\b", s["adresse"].strip())
    if not m: return None
    vej, nr = m.group(1).strip(), m.group(2)
    n = [x for x in husnr(f'{{adgangsadressebetegnelse:{{startsWith:"{esc(vej)} {nr},"}}}}') if s["postnr"] in x["adgangsadressebetegnelse"] and x["status"] == "3"]
    if not n: return None
    return punkt([n[0]["adgangspunkt"]]).get(n[0]["adgangspunkt"]), n[0]["adgangsadressebetegnelse"]

def geo(x, y):
    lon, lat = to_wgs(x, y); return lon, lat
def km(p1, p2):
    (lo1, la1), (lo2, la2) = geo(*p1), geo(*p2)
    return geod.inv(lo1, la1, lo2, la2)[2] / 1000

brugte = {}
out = []
for a in sample:
    ap = nodes[a["husnummer_id"]]
    p_ny = pts.get(ap) if ap else None
    p_gl = (float(a["x_utm32"]), float(a["y_utm32"]))
    flyt = round(((p_ny[0]-p_gl[0])**2 + (p_ny[1]-p_gl[1])**2) ** .5, 1) if p_ny else None
    p = p_ny or p_gl
    res = {"adresse": a["adresse"], "region": a["region"], "adr_flyttet_m": flyt}
    for typ, col_km, col_navn in [("øjenlæge", "km_oejenlaege", "naermeste_oejenlaege"), ("hospital", "km_hospital", "naermeste_hospital_sor_navn")]:
        kand = [(km(p, (float(s["x"]), float(s["y"]))), s) for s in steder if s["typ"] == typ]
        d, s = min(kand, key=lambda t: t[0])
        res[f"{typ}_fil"] = (a[col_navn], float(a[col_km].replace(",", ".")))
        res[f"{typ}_kontrol"] = (s["navn"], round(d, 2))
        brugte[s["navn"]] = s
    out.append(res)

stedtjek = []
for navn, s in brugte.items():
    r = dar_for_sted(s)
    if r and r[0]:
        dd = ((r[0][0]-float(s["x"]))**2 + (r[0][1]-float(s["y"]))**2) ** .5
        stedtjek.append((round(dd), navn, s["adresse"], s["postnr"], r[1]))
    else:
        stedtjek.append((None, navn, s["adresse"], s["postnr"], "ikke fundet i DAR"))
json.dump({"adresser": out, "steder": stedtjek}, open("stikproeve.json", "w"), ensure_ascii=False, indent=1)

fejl_navn = [r for r in out for t in ("øjenlæge", "hospital") if r[f"{t}_fil"][0] != r[f"{t}_kontrol"][0]]
dkm = [abs(r[f"{t}_fil"][1] - r[f"{t}_kontrol"][1]) for r in out for t in ("øjenlæge", "hospital")]
print("adresser fundet igen i DAR:", sum(r["adr_flyttet_m"] is not None for r in out), "/ 100")
print("adressepunkt flyttet > 1 m:", [r["adresse"] for r in out if r["adr_flyttet_m"] and r["adr_flyttet_m"] > 1])
print("forskelligt nærmeste sted:", len(fejl_navn), [(r["adresse"], r["øjenlæge_fil"], r["øjenlæge_kontrol"], r["hospital_fil"], r["hospital_kontrol"]) for r in fejl_navn][:5])
print("største afvigelse i km (UTM vs geodætisk):", round(max(dkm), 3), " gns:", round(sum(dkm)/len(dkm), 4))
print("steder i stikprøven:", len(stedtjek))
for t in sorted(stedtjek, key=lambda t: -(t[0] if t[0] is not None else 1e9)):
    if t[0] is None or t[0] > 150: print("  SOR vs DAR:", t)
