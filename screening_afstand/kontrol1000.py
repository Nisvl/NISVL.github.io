"""Kontrol af 1000 tilfældige rækker i den samlede fil."""
import csv, io, json, os, random, re, urllib.request, zipfile, collections
from concurrent.futures import ThreadPoolExecutor
import shapely
from shapely import wkt
from pyproj import Transformer, Geod

URL = "https://graphql.datafordeler.dk/flexibleCurrent/v1/?apiKey=" + os.environ["DATAFORDELER_APIKEY"]
VT = "2026-12-10T00:00:00Z"
def q(s):
    for i in range(5):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(URL, json.dumps({"query": s}).encode(), {"Content-Type": "application/json"}), timeout=120))["data"]
        except Exception:
            if i == 4: raise
esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')

z = zipfile.ZipFile("/home/user/NISVL.github.io/screening_afstand/afstand_screening_dk.zip")
rd = csv.DictReader(io.TextIOWrapper(z.open("afstand_screening_dk.csv"), encoding="utf-8"), delimiter=";")
alle = list(rd)
random.seed(1000)
S = random.sample(alle, 1000)

# referencer
sor = {x["SOR-kode"]: x for x in csv.DictReader(open("sor_utf8.csv", encoding="utf-8"), delimiter=";")}
steder = []
for fn, typ in [("screen_oejenlaeger.csv", "øjenlæge"), ("screen_diabetes.csv", "hospital")]:
    for s in csv.DictReader(open(fn, encoding="utf-8"), delimiter=";"):
        s["typ"] = typ; s["fuld"] = f'{s["adresse"]}, {s["postnr"]} {s["by"]}'; steder.append(s)
reg = json.load(open("kommune_region.json")); reg["0411"] = "Region Hovedstaden"
kom = {n["kommunekode"]: (n["navn"], wkt.loads(n["geometri"]["wkt"])) for n in json.load(open("DAGI_Kommuneinddeling.json"))}
sog = {n["sognekode"]: (n["navn"], wkt.loads(n["geometri"]["wkt"])) for n in json.load(open("DAGI_Sogneinddeling.json"))}
to_wgs = Transformer.from_crs(25832, 4326, always_xy=True).transform
geod = Geod(ellps="WGS84")
def gkm(p1, p2):
    a, b = to_wgs(*p1), to_wgs(*p2); return geod.inv(a[0], a[1], b[0], b[1])[2] / 1000

# 1. DAR-opslag på adresseteksten (id og koordinat)
def dar(a):
    n = q(f'{{ DAR_Husnummer(first:5, virkningstid:"{VT}", where:{{adgangsadressebetegnelse:{{eq:"{esc(a["adresse"])}"}}, status:{{eq:"3"}}}}){{ nodes {{ id_lokalId adgangspunkt }} }} }}')["DAR_Husnummer"]["nodes"]
    if not n: return None
    p = q(f'{{ DAR_Adressepunkt(first:1, virkningstid:"{VT}", where:{{id_lokalId:{{eq:"{n[0]["adgangspunkt"]}"}}}}){{ nodes {{ position {{ wkt }} }} }} }}')["DAR_Adressepunkt"]["nodes"]
    x, y = map(float, p[0]["position"]["wkt"].split("(")[1].rstrip(")").split())
    return [m["id_lokalId"] for m in n], (x, y)
with ThreadPoolExecutor(8) as ex: darres = list(ex.map(dar, S))

fejl = collections.defaultdict(list)
dkm = []
for a, d in zip(S, darres):
    A = a["adresse"]; p = (float(a["x_utm32"]), float(a["y_utm32"]))
    # DAR
    if d is None: fejl["ikke fundet i DAR"].append(A)
    else:
        ids, pd = d
        if a["husnummer_id"] not in ids: fejl["andet DAR-id"].append(A)
        if ((pd[0]-p[0])**2 + (pd[1]-p[1])**2) ** .5 > 1: fejl["koordinat afviger > 1 m fra DAR"].append(A)
    # administrative felter
    kn, kg = kom[a["kommunekode"]]
    if kn != a["kommune"]: fejl["kommunenavn passer ikke til kode"].append(A)
    if reg.get(a["kommunekode"]) != a["region"]: fejl["region passer ikke til kommune"].append(A)
    pt = shapely.Point(p)
    if kg.distance(pt) > 500: fejl["punkt > 500 m uden for kommunen"].append(A)
    if a["sognekode"]:
        sn, sg = sog[a["sognekode"]]
        if sn != a["sogn"] or not sg.buffer(1).contains(pt): fejl["sogn passer ikke"].append(A)
    else: fejl["intet sogn (forventet for kystnære)"].append(A)
    if not re.search(r", \d{4} ", A): fejl["intet postnummer i adressen"].append(A)
    # afstande genberegnet geodætisk
    for typ, ck, cn, ca in [("øjenlæge", "km_oejenlaege", "naermeste_oejenlaege", "naermeste_oejenlaege_adresse"),
                            ("hospital", "km_hospital", "naermeste_hospital_sor_navn", "naermeste_hospital_adresse")]:
        d_, s = min(((gkm(p, (float(s["x"]), float(s["y"]))), s) for s in steder if s["typ"] == typ), key=lambda t: t[0])
        if (s["navn"], s["fuld"]) != (a[cn], a[ca]):
            # accepter uafgjort inden for 50 m
            d_fil = gkm(p, next((float(t["x"]), float(t["y"])) for t in steder if t["typ"] == typ and t["navn"] == a[cn] and t["fuld"] == a[ca]))
            if d_fil - d_ > 0.05: fejl[f"andet nærmeste {typ}"].append((A, a[cn], s["navn"], round(d_fil, 2), round(d_, 2)))
        dkm.append(abs(float(a[ck]) - d_))
    # samlet
    ko, kh, ks = float(a["km_oejenlaege"]), float(a["km_hospital"]), float(a["km_naermeste_samlet"])
    if abs(ks - min(ko, kh)) > 0.005: fejl["samlet ≠ min(øjenlæge, hospital)"].append(A)
    exp = "øjenlæge" if ko <= kh else "hospital"
    if a["naermeste_samlet_type"] != exp and abs(ko - kh) > 0.005: fejl["samlet type forkert"].append(A)
    # koder
    for c in a["naermeste_oejenlaege_sor_kode"].split(","):
        if c not in sor or sor[c]["Ophoert_dato"] or sor[c]["Enhedstype"] != "speciallægepraksis": fejl["øjenlæge SOR-kode ugyldig"].append((A, c))
    for y in a["naermeste_oejenlaege_ydernummer"].split(","):
        if not re.fullmatch(r"09\d{4}", y): fejl["ydernummer ikke 09xxxx"].append((A, y))
    hc = a["naermeste_hospital_sor_kode"]
    if hc not in sor or sor[hc]["Ophoert_dato"]: fejl["hospital SOR-kode ugyldig"].append((A, hc))
    sc = a["naermeste_samlet_sor_kode"]
    if sc != (a["naermeste_oejenlaege_sor_kode"] if a["naermeste_samlet_type"] == "øjenlæge" else hc): fejl["samlet SOR-kode passer ikke"].append(A)
    # plausibilitet
    if ks > 60 or ko > 70 or kh > 80: fejl["usædvanligt lang afstand"].append((A, ko, kh))

print("rækker kontrolleret:", len(S))
print("afvigelse UTM vs geodætisk km: maks", round(max(dkm), 3), "gns", round(sum(dkm)/len(dkm), 4))
print("regioner i stikprøven:", dict(collections.Counter(a["region"] for a in S)))
print("type nærmeste samlet:", dict(collections.Counter(a["naermeste_samlet_type"] for a in S)))
for k in ["km_naermeste_samlet", "km_oejenlaege", "km_hospital"]:
    v = sorted(float(a[k]) for a in S); print(k, "median", v[500], "p90", v[900], "maks", v[-1])
if not fejl: print("INGEN AFVIGELSER")
for k, v in fejl.items(): print(f"{k}: {len(v)}", v[:6])
json.dump({k: v for k, v in fejl.items()}, open("kontrol1000_fejl.json", "w"), ensure_ascii=False, indent=1)
