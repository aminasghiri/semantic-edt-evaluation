"""SOIC E8 — controlled SHACL fault injection on seven-device TalTech sample.
Source graph remains read-only. Run: python SOIC_E8_runner.py /home/amina/Desktop/'Semantic layer'
"""
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone
import sys, time, json, csv, hashlib, zipfile, platform, traceback
from rdflib import Graph, Namespace, RDF, RDFS, URIRef, Literal
from rdflib.namespace import XSD
from pyshacl import validate
import rdflib, pyshacl

EX=Namespace('https://example.org/taltech-edt/')
BRICK=Namespace('https://brickschema.org/schema/Brick#')
SOSA=Namespace('http://www.w3.org/ns/sosa/')
PROV=Namespace('http://www.w3.org/ns/prov#')
SH=Namespace('http://www.w3.org/ns/shacl#')
CLASSES=(BRICK.Temperature_Sensor, BRICK.Relative_Humidity_Sensor, BRICK.CO2_Sensor)

def sha256(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(2**20),b''): h.update(block)
 return h.hexdigest()

def locate_graph(root):
 paths=[root/'SOIC_E6_7devices_results'/'taltech_7device_extended.nt',root/'taltech_7device_extended.nt']
 paths += sorted(root.glob('**/taltech_7device_extended.nt'), key=lambda p:len(p.parts))
 return next((p for p in paths if p.is_file()),None)

def get_one(g,s,p):
 values=list(g.objects(s,p))
 if len(values)!=1:raise ValueError(f'Expected one object for {s} {p}, found {len(values)}')
 return values[0]

def replace(g,s,p,new):
 old=get_one(g,s,p)
 g.remove((s,p,old));g.add((s,p,new))

def remove_one(g,s,p):
 old=get_one(g,s,p);g.remove((s,p,old))

def remove_provenance(g,s):
 vals=sorted(g.objects(s,PROV.wasDerivedFrom),key=str)
 if len(vals)<2:raise ValueError('Mapping must have >= 2 provenance values')
 g.remove((s,PROV.wasDerivedFrom,vals[0]))

def build_sample(full):
 points=sorted(set(full.subjects(EX.representsMeasurementFrom,None)),key=str)
 devices=sorted(set(full.subjects(RDF.type,EX.OperationalMonitoringDevice)),key=str)
 mappings=sorted(set(full.subjects(RDF.type,EX.SemanticEnrichmentMapping)),key=str)
 contexts=sorted(set(full.subjects(RDF.type,EX.ExperimentalSpatialContext)),key=str)
 assert len(points)==21 and len(devices)==7 and len(mappings)==3, (len(points),len(devices),len(mappings))
 obs_by_point=defaultdict(list)
 for obs,pt in full.subject_objects(EX.observedBySemanticPoint):
  if (obs,RDF.type,SOSA.Observation) in full:obs_by_point[pt].append(obs)
 chosen=[]
 for point in points:
  options=sorted(obs_by_point[point],key=str)
  if len(options)<3:raise RuntimeError(f'Point has <3 observations: {point}')
  chosen.extend(options[:3])
 sample=Graph()
 subjects=set(points+devices+mappings+contexts+chosen)
 for s in subjects:
  for t in full.triples((s,None,None)):sample.add(t)
 return sample,points,devices,mappings,chosen

def report_items(report):
 rows=[]
 for r in report.subjects(RDF.type,SH.ValidationResult):
  one=lambda p:str(next(iter(report.objects(r,p)),''))
  rows.append(dict(focus=one(SH.focusNode),path=one(SH.resultPath),
   message=' | '.join(map(str,report.objects(r,SH.resultMessage))),
   constraint=one(SH.sourceConstraintComponent),shape=one(SH.sourceShape)))
 return rows

def run_valid(graph,shape):
 start=time.perf_counter()
 conforms,rg,txt=validate(data_graph=graph,shacl_graph=shape,inference='none',abort_on_first=False,advanced=False)
 return bool(conforms),report_items(rg),str(txt),round(time.perf_counter()-start,4)

def write_csv(path,rows,columns):
 with path.open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore');w.writeheader();w.writerows(rows)

def main(root):
 root=Path(root).expanduser().resolve()
 out=root/'SOIC_E8_7devices_outputs';out.mkdir(parents=True,exist_ok=True)
 graph_path=locate_graph(root)
 if graph_path is None:raise FileNotFoundError('Missing E6 taltech_7device_extended.nt under '+str(root))
 here=Path(__file__).resolve().parent
 p2=here/'SOIC_E7_7devices_SHACL_v2.ttl';p3=here/'SOIC_E7_7devices_SHACL_v3.ttl'
 for p in [p2,p3]:
  if not p.is_file():raise FileNotFoundError(str(p))
 print('Graph:',graph_path,flush=True)
 print('Profiles:',p2,p3,flush=True)
 t0=time.perf_counter()
 full=Graph();full.parse(str(graph_path),format='nt')
 assert len(full)==635286, f'Expected 635286 triples; got {len(full)}'
 sample,points,devices,mappings,obs=build_sample(full)
 counts={'full_triples':len(full),'sample_triples':len(sample),'sample_observations':len(obs),
   'sample_points':len(points),'sample_devices':len(devices),'sample_mappings':len(mappings),
   'full_load_and_sampling_seconds':round(time.perf_counter()-t0,3)}
 print('Counts:',counts,flush=True)
 (out/'E8_counts.json').write_text(json.dumps(counts,indent=2),encoding='utf-8')
 # Free main graph to reduce memory before many validations
 del full
 v2=Graph().parse(str(p2),format='turtle');v3=Graph().parse(str(p3),format='turtle')
 # Do not rely on blank-node identifier equality for profile inclusion; profiles used as distributed.
 baseline={}
 for label,shapes in [('v2',v2),('v3',v3)]:
  conforms,rows,txt,dt=run_valid(sample,shapes)
  baseline[label]={'conforms':conforms,'violations':len(rows),'duration_sec':dt}
  (out/f'E8_baseline_{label}.txt').write_text(txt,encoding='utf-8')
  print('Baseline',label,baseline[label],flush=True)
 if not all(v['conforms'] for v in baseline.values()):
  (out/'E8_status.json').write_text(json.dumps({'status':'baseline_failed','baseline':baseline},indent=2))
  raise RuntimeError('Healthy sample is not conformant; inspect baseline reports, no fault tests will run.')

 # Choose subjects based on measured variable and provenance; include BOTH mapped and unmapped devices.
 temp=next(p for p in points if (p,RDF.type,BRICK.Temperature_Sensor) in sample)
 humid=next(p for p in points if (p,RDF.type,BRICK.Relative_Humidity_Sensor) in sample)
 co2=next(p for p in points if (p,RDF.type,BRICK.CO2_Sensor) in sample)
 def point_obs(p):return sorted((o for o in obs if (o,EX.observedBySemanticPoint,p) in sample),key=str)
 ot=point_obs(temp);oh=point_obs(humid);oc=point_obs(co2)
 m1,m2=mappings[:2]
 p_for_fault3=humid
 device_for_uuid=get_one(sample,p_for_fault3,EX.representsMeasurementFrom)
 source_uuid=str(get_one(sample,device_for_uuid,EX.operationalUUID))
 other_uuid=next(str(get_one(sample,d,EX.operationalUUID)) for d in devices if str(get_one(sample,d,EX.operationalUUID))!=source_uuid)
 context=get_one(sample,m1,EX.providesSpatialContext)
 # Scenario mutation definitions. Each is performed on a fresh copy of healthy sample.
 def apply(g,sid):
  if sid=='F1': remove_one(g,ot[0],SOSA.resultTime)
  elif sid=='F2':remove_one(g,ot[0],SOSA.hasSimpleResult)
  elif sid=='F3':remove_one(g,temp,EX.representsMeasurementFrom)
  elif sid=='F4':remove_one(g,m1,EX.factualSensorLocationClaim)
  elif sid=='F5':remove_provenance(g,m2)
  elif sid=='F6':remove_one(g,oc[0],SOSA.observedProperty)
  elif sid=='F7':remove_one(g,oc[0],EX.observedBySemanticPoint)
  elif sid=='F8':remove_one(g,co2,RDF.type)
  elif sid=='F9':replace(g,ot[1],SOSA.hasSimpleResult,Literal('incorrect',datatype=XSD.string))
  elif sid=='F10':remove_one(g,oh[0],EX.sourceUnit)
  elif sid=='M1':replace(g,temp,EX.observedProperty,EX.CO2Concentration)
  elif sid=='M2':replace(g,oc[1],SOSA.observedProperty,EX.RelativeHumidity)
  elif sid=='M3':replace(g,oh[1],EX.sourceOperationalUUID,Literal(other_uuid))
  elif sid=='M4':replace(g,ot[2],EX.sourceUnit,Literal('ppm'))
  elif sid=='P1':replace(g,m1,EX.factualSensorLocationClaim,Literal(True))
  elif sid=='P2':remove_provenance(g,m2)
  elif sid=='N1':replace(g,ot[2],SOSA.hasSimpleResult,Literal(22.5,datatype=XSD.double))
  elif sid=='N2':replace(g,ot[2],SOSA.resultTime,Literal('2025-03-11T12:15:00+00:00',datatype=XSD.dateTime))
  elif sid=='N3':g.add((humid,RDFS.comment,Literal('Documented source point; not a physical location assertion.')))
  else:raise ValueError(sid)
  
 faults=[f'F{i}' for i in range(1,11)]+['M1','M2','M3','M4','P1','P2']
 valid=['N1','N2','N3']
 results=[];violations=[]
 for idx,sid in enumerate(faults+valid,1):
  mutated=Graph();mutated+=sample;apply(mutated,sid)
  kind='valid' if sid in valid else 'fault'
  for label,shape in [('v2',v2),('v3',v3)]:
   conforms,rows,txt,dt=run_valid(mutated,shape)
   detected=not conforms if kind=='fault' else None
   accepted=conforms if kind=='valid' else None
   results.append({'scenario':sid,'kind':kind,'profile':label,'conforms':conforms,
     'detected':detected,'accepted':accepted,'violations':len(rows),'duration_sec':dt})
   for r in rows:violations.append({'scenario':sid,'profile':label,**r})
  print(f'{idx}/{len(faults)+len(valid)}',sid,[(r['profile'],r['conforms'],r['violations']) for r in results[-2:]],flush=True)
 
 # combined: F1, F8, F10, M2, M3, P1; count SHACL results, not faults
 combined_ids=['F1','F8','F10','M2','M3','P1']
 cg=Graph();cg+=sample
 for sid in combined_ids:apply(cg,sid)
 combined=[]
 for label,shape in [('v2',v2),('v3',v3)]:
  conforms,rows,txt,dt=run_valid(cg,shape)
  combined.append({'profile':label,'conforms':conforms,'violations':len(rows),'duration_sec':dt,
    'injected_scenarios':';'.join(combined_ids)})
  (out/f'E8_combined_{label}.txt').write_text(txt,encoding='utf-8')
  for r in rows:violations.append({'scenario':'COMBINED','profile':label,**r})
  print('Combined',label,conforms,len(rows),flush=True)

 cols=['scenario','kind','profile','conforms','detected','accepted','violations','duration_sec']
 write_csv(out/'E8_individual_results.csv',results,cols)
 write_csv(out/'E8_validation_results.csv',violations,['scenario','profile','focus','path','message','constraint','shape'])
 write_csv(out/'E8_combined_results.csv',combined,['profile','conforms','violations','duration_sec','injected_scenarios'])
 def nr(profile,sids,field):return sum(1 for row in results if row['profile']==profile and row['scenario'] in sids and row[field] is True)
 summary={'status':'completed','graph_source':str(graph_path),'counts':counts,'baseline':baseline,
  'faults_total':len(faults),'valid_controls_total':len(valid),
  'v2_faults_detected':nr('v2',faults,'detected'),
  'v3_faults_detected':nr('v3',faults,'detected'),
  'v3_semantic_faults_detected':nr('v3',['M1','M2','M3','M4'],'detected'),
  'v3_valid_controls_accepted':nr('v3',valid,'accepted'),'combined':combined,
  'note':'Controlled fault-injection on 63 selected observations (3 per 21 points); not whole graph SHACL v3 conformance. No physical device-to-IFC mapping inferred.'}
 (out/'E8_summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
 manifest={'utc_run':datetime.now(timezone.utc).isoformat(),'python':sys.version,'platform':platform.platform(),
  'rdflib':rdflib.__version__,'pyshacl':getattr(pyshacl,'__version__','unavailable'),
  'graph_source':str(graph_path),'graph_sha256':sha256(graph_path),
  'v2_sha256':sha256(p2),'v3_sha256':sha256(p3),'sample_strategy':'first 3 observation URIs per each of 21 Brick points',
  'experimental_mapping_policy':'3 experimental mappings retained; 4 newly added devices have no spatial mappings'}
 (out/'E8_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 zip_path=root/'SOIC_E8_results_to_share.zip'
 with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as z:
  for p in sorted(out.iterdir()):
   if p.is_file():z.write(p,arcname=p.name)
 print('SUMMARY',json.dumps(summary,indent=2),flush=True)
 print('ZIP:',zip_path,flush=True)

if __name__=='__main__':
 try:
  main(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parent)
 except Exception:
  traceback.print_exc()
  raise
