"""Afstand (luftlinje, km) fra hver adresse i Region Syddanmark til nærmeste screeningssted.
Input: adresser_sdk.csv og en eller flere screen_*.csv (kolonner: type;navn;adresse;postnr;by;region;x;y;...).
Screeningssteder i hele landet medtages, så adresser nær regionsgrænsen kan få et sted uden for regionen."""
import csv, glob, sys
import numpy as np

steder = []
for fn in sorted(glob.glob("screen_*.csv")):
    steder += list(csv.DictReader(open(fn, encoding="utf-8"), delimiter=";"))
typer = sorted({s["type"] for s in steder})
S = np.array([[float(s["x"]), float(s["y"])] for s in steder])
print("steder:", {t: sum(s["type"] == t for s in steder) for t in typer}, file=sys.stderr)

adr = list(csv.DictReader(open(sys.argv[1] if len(sys.argv)>1 else "adresser_sdk.csv", encoding="utf-8"), delimiter=";"))
A = np.array([[float(a["x"]), float(a["y"])] for a in adr])

def naermest(mask):
    idx = np.where(mask)[0]
    P = S[idx]
    best_d = np.empty(len(A)); best_i = np.empty(len(A), dtype=int)
    for i in range(0, len(A), 20000):
        d = np.sqrt(((A[i:i+20000, None, :] - P[None, :, :]) ** 2).sum(-1))
        j = d.argmin(1)
        best_d[i:i+20000] = d[np.arange(len(j)), j]
        best_i[i:i+20000] = idx[j]
    return best_d / 1000, best_i

res = {t: naermest(np.array([s["type"] == t for s in steder])) for t in typer}
res["alle"] = naermest(np.ones(len(steder), bool))

with open(sys.argv[2] if len(sys.argv)>2 else "afstand_screening_sdk.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f, delimiter=";")
    head = ["husnummer_id", "adresse", "kommunekode", "kommune", "x", "y"]
    for t in typer + ["alle"]:
        head += [f"km_{t}", f"naermeste_{t}", f"naermeste_{t}_adresse"]
    head.append("naermeste_type")
    w.writerow(head)
    for k, a in enumerate(adr):
        row = [a[h] for h in head[:6]]
        for t in typer + ["alle"]:
            d, i = res[t]
            s = steder[i[k]]
            row += [f"{d[k]:.2f}".replace(".", ","), s["navn"], f'{s["adresse"]}, {s["postnr"]} {s["by"]}']
        row.append(steder[res["alle"][1][k]]["type"])
        w.writerow(row)

# kort opsummering pr. kommune
print("kommune;antal;" + ";".join(f"median_km_{t};p90_km_{t};max_km_{t}" for t in typer + ["alle"]))
kk = np.array([a["kommune"] for a in adr])
for k in sorted(set(kk)):
    m = kk == k
    out = [k, str(m.sum())]
    for t in typer + ["alle"]:
        d = res[t][0][m]
        out += [f"{np.median(d):.1f}", f"{np.percentile(d, 90):.1f}", f"{d.max():.1f}"]
    print(";".join(out))
