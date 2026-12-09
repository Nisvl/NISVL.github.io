"""Efter afstand.py og inddel_dk.py: region/kommune på sogne, kortfiler, CSV-tabeller og downloadfil pr. adresse."""
import csv,json,gzip,numpy as np,shapely
from shapely import wkt
from shapely.geometry import shape
OUT='/home/user/NISVL.github.io/screening_afstand/'
reg=json.load(open('kommune_region.json')); reg['0411']='Region Hovedstaden'
K=json.load(open('kommuner_afstand_dk.geojson')); S=json.load(open('sogne_afstand_dk.geojson'))
for f in K['features']: f['properties']['region']=reg.get(f['properties']['kode'],'?')
kg=[shape(f['geometry']) for f in K['features']]; tree=shapely.STRtree(kg)
for f in S['features']:
    g=shape(f['geometry']); c=[i for i in tree.query(g) if kg[i].intersects(g)]
    b=max(c,key=lambda i:kg[i].intersection(g).area)
    f['properties']['region']=K['features'][b]['properties']['region']; f['properties']['kommune']=K['features'][b]['properties']['navn']
for n,o in [('kommuner',K),('sogne',S)]: json.dump(o,open(OUT+f'kort/{n}.json','w'),ensure_ascii=False,separators=(',',':'))
json.dump(json.load(open('steder_dk.json')),open(OUT+'kort/steder.json','w'),ensure_ascii=False,separators=(',',':'))
for src,dst in [(S,'sogne_afstand.csv'),(K,'kommuner_afstand.csv')]:
    F=[f['properties'] for f in src['features']]
    keys=['navn','kode']+(['kommune'] if 'kommune' in F[0] else [])+['region','antal_adresser']+[k for k in F[0] if k.startswith(('gns','median','max'))]
    with open(OUT+dst,'w',newline='',encoding='utf-8-sig') as fh:
        w=csv.writer(fh,delimiter=';');w.writerow(keys)
        for p in sorted(F,key=lambda p:(p['region'],p.get('kommune',''),p['navn'])): w.writerow([str(p[k]).replace('.',',') if isinstance(p[k],float) else p[k] for k in keys])
for r in ['Region Hovedstaden','Region Sjælland','Region Syddanmark','Region Midtjylland','Region Nordjylland',None]:
    F=[f['properties'] for f in S['features'] if r is None or f['properties']['region']==r]; n=sum(p['antal_adresser'] for p in F)
    print(r or 'Danmark',*[round(sum(p['gns_'+t]*p['antal_adresser'] for p in F)/n,1) for t in ['alle','øjenlæge','diabetesambulatorium']])
# downloadfil
sog=json.load(open('DAGI_Sogneinddeling.json')); G=[wkt.loads(n['geometri']['wkt']) for n in sog]; st=shapely.STRtree(G)
hosp={r['navn']:r['diabase_enhed'] for r in csv.DictReader(open('screen_diabetes.csv',encoding='utf-8'),delimiter=';')}
rd=list(csv.DictReader(open('afstand_screening_dk.csv',encoding='utf-8-sig'),delimiter=';'))
P=shapely.points([float(a['x']) for a in rd],[float(a['y']) for a in rd]); pi,gi=st.query(P,predicate='within'); idx=np.full(len(rd),-1); idx[pi]=gi
head=['husnummer_id','adresse','kommunekode','kommune','region','sognekode','sogn','x_utm32','y_utm32','km_naermeste_samlet','naermeste_samlet_type','naermeste_samlet_navn','naermeste_samlet_adresse','km_oejenlaege','naermeste_oejenlaege','naermeste_oejenlaege_adresse','km_hospital','naermeste_hospital_diabase_enhed','naermeste_hospital_sor_navn','naermeste_hospital_adresse']
with gzip.open(OUT+'afstand_screening_dk.csv.gz','wt',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f,delimiter=';'); w.writerow(head)
    for k,a in enumerate(rd):
        s=sog[idx[k]] if idx[k]>=0 else {'sognekode':'','navn':''}
        w.writerow([a['husnummer_id'],a['adresse'],a['kommunekode'],a['kommune'],reg.get(a['kommunekode'],''),s['sognekode'],s['navn'],a['x'],a['y'],a['km_alle'],'øjenlæge' if a['naermeste_type']=='øjenlæge' else 'hospital',a['naermeste_alle'],a['naermeste_alle_adresse'],a['km_øjenlæge'],a['naermeste_øjenlæge'],a['naermeste_øjenlæge_adresse'],a['km_diabetesambulatorium'],hosp[a['naermeste_diabetesambulatorium']],a['naermeste_diabetesambulatorium'],a['naermeste_diabetesambulatorium_adresse']])
print('downloadfil skrevet',len(rd))
