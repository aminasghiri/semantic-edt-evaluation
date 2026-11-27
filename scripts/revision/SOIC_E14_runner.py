"""E14 — SHACL v3 declarative optimization and controlled verification, no source graph modifications."""
from pathlib import Path
from collections import defaultdict
from rdflib import Graph, Namespace, RDF, RDFS, Literal
from rdflib.namespace import XSD
import sys, json, time, csv, hashlib, zipfile, platform, traceback
from datetime import datetime,timezone
from pyshacl import validate
import rdflib, pyshacl

EX=Namespace('https://example.org/taltech-edt/')
BRICK=Namespace('https://brickschema.org/schema/Brick#')
SOSA=Namespace('http://www.w3.org/ns/sosa/')
PROV=Namespace('http://www.w3.org/ns/prov#')
SH=Namespace('http://www.w3.org/ns/shacl#')
FAULTS=[f'F{i}' for i in range(1,11)]+['M1','M2','M3','M4','P1','P2']
VALID=['N1','N2','N3']

def one(g,s,p):
 x=list(g.objects(s,p));assert len(x)==1,(str(s),str(p),len(x));return x[0]
def replace(g,s,p,new):
 old=one(g,s,p);g.remove((s,p,old));g.add((s,p,new))
def rem(g,s,p):g.remove((s,p,one(g,s,p)))
def remprov(g,s):
 x=sorted(g.objects(s,PROV.wasDerivedFrom),key=str);assert len(x)>=2;g.remove((s,PROV.wasDerivedFrom,x[0]))

def sample_graph(full):
 points=sorted(set(full.subjects(EX.representsMeasurementFrom,None)),key=str)
 devices=sorted(set(full.subjects(RDF.type,EX.OperationalMonitoringDevice)),key=str)
 mappings=sorted(set(full.subjects(RDF.type,EX.SemanticEnrichmentMapping)),key=str)
 contexts=sorted(set(full.subjects(RDF.type,EX.ExperimentalSpatialContext)),key=str)
 assert (len(points),len(devices),len(mappings))==(21,7,3)
 per=defaultdict(list)
 for o,p in full.subject_objects(EX.observedBySemanticPoint):
  if (o,RDF.type,SOSA.Observation) in full:per[p].append(o)
 chosen=[o for p in points for o in sorted(per[p],key=str)[:3]]
 assert len(chosen)==63
 g=Graph()
 for s in set(points+devices+mappings+contexts+chosen):
  for triple in full.triples((s,None,None)):g.add(triple)
 return g,points,devices,mappings,chosen

def mutations(sample,pts,devices,mappings,obs):
 temp=next(p for p in pts if (p,RDF.type,BRICK.Temperature_Sensor) in sample)
 humid=next(p for p in pts if (p,RDF.type,BRICK.Relative_Humidity_Sensor) in sample)
 co2=next(p for p in pts if (p,RDF.type,BRICK.CO2_Sensor) in sample)
 def po(p):return sorted((o for o in obs if (o,EX.observedBySemanticPoint,p) in sample),key=str)
 ot,oh,oc=po(temp),po(humid),po(co2)
 m1,m2=mappings[:2]
 dev=one(sample,humid,EX.representsMeasurementFrom)
 source_uuid=str(one(sample,dev,EX.operationalUUID))
 other=next(str(one(sample,d,EX.operationalUUID)) for d in devices if str(one(sample,d,EX.operationalUUID))!=source_uuid)
 def apply(g,sid):
  if sid=='F1':rem(g,ot[0],SOSA.resultTime)
  elif sid=='F2':rem(g,ot[0],SOSA.hasSimpleResult)
  elif sid=='F3':rem(g,temp,EX.representsMeasurementFrom)
  elif sid=='F4':rem(g,m1,EX.factualSensorLocationClaim)
  elif sid=='F5':remprov(g,m2)
  elif sid=='F6':rem(g,oc[0],SOSA.observedProperty)
  elif sid=='F7':rem(g,oc[0],EX.observedBySemanticPoint)
  elif sid=='F8':rem(g,co2,RDF.type)
  elif sid=='F9':replace(g,ot[1],SOSA.hasSimpleResult,Literal('incorrect',datatype=XSD.string))
  elif sid=='F10':rem(g,oh[0],EX.sourceUnit)
  elif sid=='M1':replace(g,temp,EX.observedProperty,EX.CO2Concentration)
  elif sid=='M2':replace(g,oc[1],SOSA.observedProperty,EX.RelativeHumidity)
  elif sid=='M3':replace(g,oh[1],EX.sourceOperationalUUID,Literal(other))
  elif sid=='M4':replace(g,ot[2],EX.sourceUnit,Literal('ppm'))
  elif sid=='P1':replace(g,m1,EX.factualSensorLocationClaim,Literal(True))
  elif sid=='P2':remprov(g,m2)
  elif sid=='N1':replace(g,ot[2],SOSA.hasSimpleResult,Literal(22.5,datatype=XSD.double))
  elif sid=='N2':replace(g,ot[2],SOSA.resultTime,Literal('2025-03-11T12:15:00+00:00',datatype=XSD.dateTime))
  elif sid=='N3':g.add((humid,RDFS.comment,Literal('Documented source point; not a physical location assertion.')))
  else:raise ValueError(sid)
 return apply

def check(g,shape):
 t=time.perf_counter()
 conforms,rg,txt=validate(data_graph=g,shacl_graph=shape,inference='none',abort_on_first=False,advanced=False)
 return {'conforms':bool(conforms),'violations':sum(1 for _ in rg.subjects(RDF.type,SH.ValidationResult)),'seconds':round(time.perf_counter()-t,5),'report':str(txt)}

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(2**20),b''):h.update(b)
 return h.hexdigest()

def save_csv(p,rows):
 with p.open('w',newline='',encoding='utf8') as f:
  if not rows:return
  w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)

def main(root):
 root=Path(root).expanduser().resolve()
 out=root/'SOIC_E14_results';out.mkdir(parents=True,exist_ok=True)
 here=Path(__file__).resolve().parent
 inputs={
  'original':here/'SOIC_E7_7devices_SHACL_v3.ttl',
  'optimized':here/'SOIC_E14_SHACL_v3_optimized.ttl'}
 graph_file=root/'SOIC_E6_7devices_results'/'taltech_7device_extended.nt'
 if not graph_file.is_file():graph_file=root/'taltech_7device_extended.nt'
 assert graph_file.is_file(),f'Graphe E6 absent: {graph_file}'
 for p in inputs.values():assert p.is_file(),p
 print('Loading E6 graph:',graph_file,flush=True)
 t=time.perf_counter();full=Graph();full.parse(str(graph_file),format='nt')
 assert len(full)==635286,f'Unexpected graph size {len(full)}'
 sample,points,devices,mappings,obs=sample_graph(full)
 print('E8 representative sample:',len(sample),'triples; 63 observations, 21 points',flush=True)
 del full
 apply=mutations(sample,points,devices,mappings,obs)
 profiles={name:Graph().parse(str(path),format='turtle') for name,path in inputs.items()}
 rows=[];baseline=[]
 for name,p in profiles.items():
  r=check(sample,p);baseline.append({'profile':name,**{k:v for k,v in r.items() if k!='report'}})
  (out/f'baseline_{name}.txt').write_text(r['report'],encoding='utf8')
  print('Baseline',name,r['conforms'],r['violations'],r['seconds'],flush=True)
 if not all(b['conforms'] for b in baseline):
  raise RuntimeError('A healthy sample does not conform; refusing full run')
 for sid in FAULTS+VALID+['COMBINED']:
  g=Graph();g+=sample
  if sid=='COMBINED':
   for f in ['F1','F8','F10','M2','M3','P1']:apply(g,f)
  else:apply(g,sid)
  for name,p in profiles.items():
   r=check(g,p)
   rows.append({'scenario':sid,'kind':'valid' if sid in VALID else 'fault','profile':name,'conforms':r['conforms'],'violations':r['violations'],'seconds':r['seconds']})
  print('Scenario',sid,'original/optimized',rows[-2]['conforms'],rows[-1]['conforms'],flush=True)
 save_csv(out/'E14_scenario_comparison.csv',rows)
 comparison=[]
 for sid in FAULTS+VALID+['COMBINED']:
  a=next(x for x in rows if x['scenario']==sid and x['profile']=='original')
  b=next(x for x in rows if x['scenario']==sid and x['profile']=='optimized')
  comparison.append({'scenario':sid,'same_conformity_decision':a['conforms']==b['conforms'],'original_violations':a['violations'],'optimized_violations':b['violations']})
 save_csv(out/'E14_parity.csv',comparison)
 decisions_ok=all(x['same_conformity_decision'] for x in comparison)
 detections=sum(not x['conforms'] for x in rows if x['profile']=='optimized' and x['scenario'] in FAULTS)
 negatives=sum(x['conforms'] for x in rows if x['profile']=='optimized' and x['scenario'] in VALID)
 print('PARITY',decisions_ok,'detections',detections,'accepted',negatives,flush=True)
 summary={'baseline':baseline,'parity_all_20_scenarios':decisions_ok,'optimized_detected_faults':detections,'total_fault_scenarios':len(FAULTS),'optimized_accepted_valid_controls':negatives,'total_valid_controls':len(VALID),'sample_triples':len(sample),'graph_triples':635286,'optimized_full_graph_validation_executed':False}
 (out/'E14_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
 manifest={'utc':datetime.now(timezone.utc).isoformat(),'python':sys.version,'platform':platform.platform(),'rdflib':rdflib.__version__,'pyshacl':getattr(pyshacl,'__version__','unknown'),'graph_path':str(graph_file),'graph_sha256':sha(graph_file),'profiles_sha256':{k:sha(v) for k,v in inputs.items()},'note':'Same SHACL decision on sample is prerequisite, not equivalence proof on all possible RDF graphs.'}
 (out/'E14_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
 if not (decisions_ok and detections==16 and negatives==3):
  print('STOP: parity failed; full validation is not authorized',flush=True)
  (out/'E14_status.json').write_text(json.dumps({'status':'sample_parity_failed'},indent=2))
  package(root,out)
  return 2
 # Full graph validation is performed by separate subprocess via notebook, to enforce time and memory limits.
 (out/'E14_status.json').write_text(json.dumps({'status':'sample_parity_passed_full_run_not_yet_executed'},indent=2))
 package(root,out)
 return 0

def package(root,out):
 with zipfile.ZipFile(root/'SOIC_E14_results_to_share.zip','w',zipfile.ZIP_DEFLATED) as z:
  for p in sorted(out.iterdir()):
   if p.is_file():z.write(p,p.name)

def fullrun(root):
 root=Path(root).expanduser().resolve();out=root/'SOIC_E14_results';out.mkdir(exist_ok=True)
 graph_file=root/'SOIC_E6_7devices_results'/'taltech_7device_extended.nt'
 if not graph_file.is_file():graph_file=root/'taltech_7device_extended.nt'
 shape=Path(__file__).resolve().parent/'SOIC_E14_SHACL_v3_optimized.ttl'
 print('Loading graph for full optimized v3 SHACL:',flush=True)
 t=time.perf_counter();g=Graph().parse(str(graph_file),format='nt');load_sec=time.perf_counter()-t
 s=Graph().parse(str(shape),format='turtle')
 print('Graph loaded, beginning validation:',len(g),flush=True)
 r=check(g,s)
 (out/'E14_full_validation.json').write_text(json.dumps({'graph_triples':len(g),'load_seconds':round(load_sec,4),'conforms':r['conforms'],'violations':r['violations'],'validation_seconds':r['seconds']},indent=2))
 (out/'E14_full_report.txt').write_text(r['report'],encoding='utf8')
 print('FULL',r['conforms'],r['violations'],r['seconds'],flush=True)
 package(root,out)

if __name__=='__main__':
 try:
  if len(sys.argv)>1 and sys.argv[1]=='--full':fullrun(sys.argv[2])
  else:sys.exit(main(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parent))
 except Exception:traceback.print_exc();raise
