"""Én samlet fil til databaseimport: alle adresser, punktum som decimaltegn, SOR-koder og ydernumre for screeningssteder."""
import csv, gzip, zipfile, io

st = {}
for s in csv.DictReader(open("screen_oejenlaeger.csv", encoding="utf-8"), delimiter=";"):
    st[("øjenlæge", s["navn"], f'{s["adresse"]}, {s["postnr"]} {s["by"]}')] = (s["sor_kode"], s["ydernumre"])
for s in csv.DictReader(open("screen_diabetes.csv", encoding="utf-8"), delimiter=";"):
    st[("hospital", s["navn"], f'{s["adresse"]}, {s["postnr"]} {s["by"]}')] = (s["sor_kode"], "")

head = ["husnummer_id", "adresse", "kommunekode", "kommune", "region", "sognekode", "sogn", "x_utm32", "y_utm32",
        "km_naermeste_samlet", "naermeste_samlet_type", "naermeste_samlet_navn", "naermeste_samlet_adresse",
        "naermeste_samlet_sor_kode", "naermeste_samlet_ydernummer",
        "km_oejenlaege", "naermeste_oejenlaege", "naermeste_oejenlaege_adresse", "naermeste_oejenlaege_sor_kode", "naermeste_oejenlaege_ydernummer",
        "km_hospital", "naermeste_hospital_diabase_enhed", "naermeste_hospital_sor_navn", "naermeste_hospital_adresse", "naermeste_hospital_sor_kode"]
dot = lambda v: v.replace(",", ".")

src = csv.DictReader(gzip.open("/home/user/NISVL.github.io/screening_afstand/afstand_screening_dk.csv.gz", "rt", encoding="utf-8-sig"), delimiter=";")
buf = io.StringIO()
w = csv.writer(buf, delimiter=";", lineterminator="\n")
w.writerow(head)
n = 0
for a in src:
    typ = a["naermeste_samlet_type"]
    s_sor, s_yd = st[(typ, a["naermeste_samlet_navn"], a["naermeste_samlet_adresse"])]
    o_sor, o_yd = st[("øjenlæge", a["naermeste_oejenlaege"], a["naermeste_oejenlaege_adresse"])]
    h_sor, _ = st[("hospital", a["naermeste_hospital_sor_navn"], a["naermeste_hospital_adresse"])]
    w.writerow([a["husnummer_id"], a["adresse"], a["kommunekode"], a["kommune"], a["region"], a["sognekode"], a["sogn"],
                dot(a["x_utm32"]), dot(a["y_utm32"]),
                dot(a["km_naermeste_samlet"]), typ, a["naermeste_samlet_navn"], a["naermeste_samlet_adresse"], s_sor, s_yd,
                dot(a["km_oejenlaege"]), a["naermeste_oejenlaege"], a["naermeste_oejenlaege_adresse"], o_sor, o_yd,
                dot(a["km_hospital"]), a["naermeste_hospital_diabase_enhed"], a["naermeste_hospital_sor_navn"], a["naermeste_hospital_adresse"], h_sor])
    n += 1

doc = """afstand_screening_dk.csv – afstand til diabetisk øjenscreening for alle adgangsadresser i Danmark

Format: én fil, UTF-8 (uden BOM), semikolon som skilletegn, punktum som decimaltegn, LF-linjeskift,
første linje er kolonnenavne. Felter med semikolon er omsluttet af anførselstegn (CSV-standard).
Antal rækker (ekskl. header): {n}

Kolonner
husnummer_id                        DAR-id for adgangsadressen (unik nøgle)
adresse                             Adressebetegnelse
kommunekode, kommune, region        Administrativ placering
sognekode, sogn                     Sogn (DAGI); tom for 209 kystnære adresser uden for sognepolygonerne
x_utm32, y_utm32                    Adgangspunkt, UTM zone 32 / EPSG:25832, meter
km_naermeste_samlet                 Km i luftlinje til nærmeste screeningssted af begge typer
naermeste_samlet_type               'øjenlæge' eller 'hospital'
naermeste_samlet_navn/_adresse      Stedets navn og adresse
naermeste_samlet_sor_kode           SOR-kode(r) for stedet
naermeste_samlet_ydernummer         Ydernummer/-numre (kun øjenlæger)
km_oejenlaege                       Km til nærmeste øjenlæge med overenskomst-ydernummer
naermeste_oejenlaege/_adresse       Klinikkens navn og adresse
naermeste_oejenlaege_sor_kode       SOR-kode(r) for speciallægepraksis på adressen
naermeste_oejenlaege_ydernummer     Ydernummer/-numre på adressen
km_hospital                         Km til nærmeste hospitalsafdeling, der screener (Diabase Tabel D.1; Syddanmark: lokal liste)
naermeste_hospital_diabase_enhed    Enhedens navn i Diabase
naermeste_hospital_sor_navn         Enhedens navn i SOR
naermeste_hospital_adresse          Adresse
naermeste_hospital_sor_kode         SOR-kode for enheden

Hvor flere praksis deler adresse, er SOR-koder og ydernumre adskilt med komma.
Kilder: DAR og DAGI via Datafordeler (december 2026), SOR-udtræk, Diabase årsrapport 2024 (sundk.dk).
Afstand er luftlinje (UTM-plan), ikke vejafstand.
""".format(n=n)

with zipfile.ZipFile("/home/user/NISVL.github.io/screening_afstand/afstand_screening_dk.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("afstand_screening_dk.csv", buf.getvalue().encode("utf-8"))
    z.writestr("LAES_MIG.txt", doc.encode("utf-8"))
print(n)
