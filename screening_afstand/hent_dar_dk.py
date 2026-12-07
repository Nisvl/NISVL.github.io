"""Hent alle gældende adgangsadresser (DAR_Husnummer) i Region Syddanmark med koordinater (EPSG:25832)."""
import json, os, sys, time, csv, urllib.request, urllib.error

URL = "https://graphql.datafordeler.dk/flexibleCurrent/v1/?apiKey=" + os.environ["DATAFORDELER_APIKEY"]
VT = "2026-12-04T00:00:00Z"
SDK = ["0410","0420","0430","0440","0450","0461","0479","0480","0482","0492","0510",
       "0530","0540","0550","0561","0563","0573","0575","0580","0607","0621","0630"]

def q(query, tries=6):
    body = json.dumps({"query": query}).encode()
    for i in range(tries):
        try:
            req = urllib.request.Request(URL, body, {"Content-Type": "application/json"})
            d = json.load(urllib.request.urlopen(req, timeout=120))
            if "errors" in d:
                raise RuntimeError(d["errors"])
            return d["data"]
        except urllib.error.HTTPError as e:
            msg = e.read()[:300]
            print("retry", i, e.code, msg, file=sys.stderr)
            if e.code == 400:
                raise SystemExit(msg)
            time.sleep(2 ** i)
        except Exception as e:
            print("retry", i, str(e)[:200], file=sys.stderr)
            time.sleep(2 ** i)
    raise SystemExit("gav op")

def pages(entity, fields, where, first=1000):
    cur = None
    while True:
        after = f', after:"{cur}"' if cur else ""
        d = q(f'{{ {entity}(first:{first}{after}, virkningstid:"{VT}", where:{where}){{ nodes {{ {fields} }} pageInfo{{hasNextPage endCursor}} }} }}')[entity]
        yield from d["nodes"]
        if not d["pageInfo"]["hasNextPage"]:
            break
        cur = d["pageInfo"]["endCursor"]

kom = {n["id_lokalId"]: (n["kommunekode"], n["navn"]) for n in pages("DAGI_Kommuneinddeling", "id_lokalId kommunekode navn", "{}")}
ids = [k for k, (kk, _) in kom.items() if kk.startswith(("01","02","03","04","05","06","07","08"))]
print("kommuner", len(ids), file=sys.stderr)

from concurrent.futures import ThreadPoolExecutor
def hent_kom(kid):
    res = list(pages("DAR_Husnummer", "id_lokalId adgangsadressebetegnelse adgangspunkt kommuneinddeling",
                   f'{{kommuneinddeling:{{eq:"{kid}"}}, status:{{eq:"3"}}}}'))
    print(kom[kid], len(res), file=sys.stderr, flush=True)
    return res
if os.path.exists("husnumre_dk.json"):
    hus = json.load(open("husnumre_dk.json"))
else:
    with ThreadPoolExecutor(8) as ex:
        hus = [n for res in ex.map(hent_kom, ids) for n in res]
    json.dump(hus, open("husnumre_dk.json", "w"))

pos = {}
ap = list({h["adgangspunkt"] for h in hus if h["adgangspunkt"]})
def hent_pkt(i):
    chunk = json.dumps(ap[i:i+100])
    out = {}
    for n in pages("DAR_Adressepunkt", "id_lokalId position { wkt }", f"{{id_lokalId:{{in:{chunk}}}}}"):
        x, y = n["position"]["wkt"].split("(")[1].rstrip(")").split()
        out[n["id_lokalId"]] = (float(x), float(y))
    if i % 20000 == 0:
        print("punkter", i, len(ap), file=sys.stderr, flush=True)
    return out
with ThreadPoolExecutor(8) as ex:
    for out in ex.map(hent_pkt, range(0, len(ap), 100)):
        pos.update(out)

with open("adresser_dk.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(["husnummer_id", "adresse", "kommunekode", "kommune", "x", "y"])
    miss = 0
    for h in hus:
        p = pos.get(h["adgangspunkt"])
        if not p:
            miss += 1
            continue
        kk, kn = kom[h["kommuneinddeling"]]
        w.writerow([h["id_lokalId"], h["adgangsadressebetegnelse"], kk, kn, f"{p[0]:.2f}", f"{p[1]:.2f}"])
print("færdig", len(hus), "uden koordinat:", miss, file=sys.stderr)
