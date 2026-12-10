import csv,json,os,re,urllib.request
from concurrent.futures import ThreadPoolExecutor
URL="https://graphql.datafordeler.dk/flexibleCurrent/v1/?apiKey="+os.environ["DATAFORDELER_APIKEY"];VT="2026-12-09T00:00:00Z"
def q(s): return json.load(urllib.request.urlopen(urllib.request.Request(URL,json.dumps({"query":s}).encode(),{"Content-Type":"application/json"}),timeout=120))["data"]
def esc(s): return s.replace('"','\\"')
steder=[]
for fn in ["screen_oejenlaeger.csv","screen_diabetes.csv"]:
    for s in csv.DictReader(open(fn,encoding="utf-8"),delimiter=";"): s["fil"]=fn; steder.append(s)
def tjek(s):
    m=re.match(r"^(.*?\D)\s+(\d+[A-Z]?)\b",s["adresse"].strip())
    if not m: return (None,s,"kan ikke tolke adresse")
    vej,nr=m.group(1).strip(),m.group(2)
    cand=[]
    for pat in [f"{vej} {nr},"]:
        d=q(f'{{ DAR_Husnummer(first:500, virkningstid:"{VT}", where:{{adgangsadressebetegnelse:{{startsWith:"{esc(pat)}"}}, status:{{eq:"3"}}}}){{ nodes {{ adgangsadressebetegnelse adgangspunkt }} }} }}')["DAR_Husnummer"]["nodes"]
        cand=[n for n in d if re.search(r"\b"+s["postnr"]+r"\b",n["adgangsadressebetegnelse"])]
    if not cand: return (None,s,"ikke fundet: "+vej+" "+nr)
    p=q(f'{{ DAR_Adressepunkt(first:1, virkningstid:"{VT}", where:{{id_lokalId:{{eq:"{cand[0]["adgangspunkt"]}"}}}}){{ nodes {{ position {{ wkt }} }} }} }}')["DAR_Adressepunkt"]["nodes"][0]["position"]["wkt"]
    x,y=map(float,p.split("(")[1].rstrip(")").split())
    return (round(((x-float(s["x"]))**2+(y-float(s["y"]))**2)**.5),s,cand[0]["adgangsadressebetegnelse"],x,y)
with ThreadPoolExecutor(6) as ex: res=list(ex.map(tjek,steder))
ok=[r for r in res if r[0] is not None]
print("steder",len(res),"fundet i DAR",len(ok))
print("afstand SOR-DAR: <25 m",sum(r[0]<25 for r in ok),"25-100 m",sum(25<=r[0]<100 for r in ok),"100-500 m",sum(100<=r[0]<500 for r in ok),">500 m",sum(r[0]>=500 for r in ok))
for r in sorted(ok,key=lambda r:-r[0])[:12]:
    if r[0]>=100: print(" ",r[0],"m |",r[1]["navn"],"|",r[1]["adresse"],r[1]["postnr"],"| DAR:",r[2])
for r in res:
    if r[0] is None: print("  IKKE FUNDET:",r[1]["navn"],"|",r[1]["adresse"],r[1]["postnr"],r[1]["by"],"|",r[2])
json.dump([[r[0],r[1]["navn"],r[1]["adresse"],r[1]["postnr"],r[2]]+list(r[3:]) for r in res],open("stedtjek.json","w"),ensure_ascii=False)
