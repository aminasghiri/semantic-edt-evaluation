"""E12 — paired SHACL vs Pandas fault validation; exact E8 mutation scenarios.
Run: python SOIC_E12_runner.py '/home/amina/Desktop/Semantic layer'
This is a rule-equivalent comparator, NOT a CSV-only automatic semantic discovery system.
"""
from pathlib import Path
import os,sys,time,json,csv,zipfile,platform,hashlib,traceback,statistics,importlib.util
import pandas as pd
from rdflib import Graph,RDF,RDFS,Literal,URIRef
from rdflib.namespace import XSD
from pyshacl import validate
import rdflib,pyshacl
from collections import defaultdict
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('e8', HERE/'SOIC_E8_runner.py')
e8=importlib.util.module_from_spec(spec);spec.loader.exec_module(e8)
EX,BRICK,SOSA,PROV=e8.EX,e8.BRICK,e8.SOSA,e8.PROV
CLASSES=e8.CLASSES
ALLOW={EX.AirTemperature:{'C','°C'},EX.RelativeHumidity:{'%'},EX.CO2Concentration:{'ppm'}}
EXPECTED={BRICK.Temperature_Sensor:EX.AirTemperature, BRICK.Relative_Humidity_Sensor:EX.RelativeHumidity, BRICK.CO2_Sensor:EX.CO2Concentration}
FAULTS=[f'F{i}' for i in range(1,11)]+['M1','M2','M3','M4','P1','P2']
VALID=['N1','N2','N3']
COMBINED=['F1','F8','F10','M2','M3','P1']

def dump(path,rows):
 pd.DataFrame(rows).to_csv(path,index=False)

def tabularize(g):
 """Materialize explicit, joined data tables. Preserve RDF cardinalities as lists to detect missing/multiple values."""
 def get(s,p):return list(g.objects(s,p))
 def record(s,props):return {'uri':s,**{k:get(s,p) for k,p in props.items()}}
 obs=[record(o,{'type':RDF.type,'result':SOSA.hasSimpleResult,'time':SOSA.resultTime,'point':EX.observedBySemanticPoint,'property':SOSA.observedProperty,'uuid':EX.sourceOperationalUUID,'unit':EX.sourceUnit,'prov':PROV.wasDerivedFrom}) for o in g.subjects(RDF.type,SOSA.Observation)]
 points=[record(p,{'type':RDF.type,'device':EX.representsMeasurementFrom,'property':EX.observedProperty,'prov':PROV.wasDerivedFrom,'spatial':EX.experimentalSpatialContext}) for p in g.subjects(EX.representsMeasurementFrom,None)]
 # Include point whose ex:representsMeasurementFrom was deleted (F3).
 point_uris=set(p['uri'] for p in points)|set(g.subjects(RDF.type,BRICK.Temperature_Sensor))|set(g.subjects(RDF.type,BRICK.Relative_Humidity_Sensor))|set(g.subjects(RDF.type,BRICK.CO2_Sensor))
 points=[record(p,{'type':RDF.type,'device':EX.representsMeasurementFrom,'property':EX.observedProperty,'prov':PROV.wasDerivedFrom,'spatial':EX.experimentalSpatialContext}) for p in point_uris]
 devices=[record(d,{'uuid':EX.operationalUUID,'spatial':EX.experimentalSpatialContext,'mapping':EX.hasSemanticEnrichmentMapping}) for d in g.subjects(RDF.type,EX.OperationalMonitoringDevice)]
 maps=[record(m,{'prov':PROV.wasDerivedFrom,'device':EX.mapsOperationalDevice,'factual':EX.factualSensorLocationClaim,'origin':EX.mappingOrigin,'spatial':EX.providesSpatialContext}) for m in g.subjects(RDF.type,EX.SemanticEnrichmentMapping)]
 contexts=[record(c,{'ifc':EX.referencesIfcSpace,'room':EX.referencesRoom,'factual':EX.factualSensorLocationClaim}) for c in g.subjects(RDF.type,EX.ExperimentalSpatialContext)]
 return {n:pd.DataFrame(rows) for n,rows in [('obs',obs),('points',points),('devices',devices),('mappings',maps),('contexts',contexts)]}

def check_pandas(t,profile):
 """Checks intentionally correspond to E7 SHACL v2/v3 constraints, not inferred from CSV alone."""
 issues=[]
 def flag(rule,who):issues.append({'rule':rule,'resource':str(who)})
 def valid_count(row,key,lo=1,hi=None):
  n=len(row[key]);return n>=lo and (hi is None or n<=hi)
 def one(row,key):return row[key][0] if len(row[key])==1 else None
 def iri(x):return isinstance(x,URIRef)
 points={r.uri:r for r in t['points'].itertuples(index=False)}
 devices={r.uri:r for r in t['devices'].itertuples(index=False)}
 for r in t['obs'].itertuples(index=False):
  for key in ['result','time','point','property','uuid','unit']:
   if not valid_count(r._asdict(),key,1,1):flag('obs_'+key+'_cardinality',r.uri)
  if len(r.prov)<1:flag('obs_provenance',r.uri)
  if len(r.result)==1 and not (isinstance(r.result[0],Literal) and r.result[0].datatype==XSD.double):flag('obs_result_datatype',r.uri)
  if len(r.time)==1 and not (isinstance(r.time[0],Literal) and r.time[0].datatype==XSD.dateTime):flag('obs_time_datatype',r.uri)
  if len(r.property)==1 and not iri(r.property[0]):flag('obs_property_iri',r.uri)
  if profile=='v3':
   p=points.get(one(r._asdict(),'point'))
   if p and len(r.property)==1 and len(p.property)==1 and r.property[0]!=p.property[0]:flag('M2_property_mismatch',r.uri)
   d=devices.get(one(p._asdict(),'device')) if p else None
   if d and len(r.uuid)==1 and len(d.uuid)==1 and str(r.uuid[0])!=str(d.uuid[0]):flag('M3_uuid_mismatch',r.uri)
   prop=one(r._asdict(),'property'); unit=one(r._asdict(),'unit')
   if prop in ALLOW and unit is not None and str(unit) not in ALLOW[prop]:flag('M4_unit_mismatch',r.uri)
 for r in t['points'].itertuples(index=False):
  types=r.type
  if len(types)!=1 or types[0] not in CLASSES:flag('point_supported_type',r.uri)
  if any(typ in CLASSES for typ in types):
   if not valid_count(r._asdict(),'device',1,1):flag('point_device_cardinality',r.uri)
   if len(r.prov)<1:flag('point_provenance',r.uri)
   if len(r.property)<1:flag('point_property',r.uri)
   if len(r.spatial)>1 or any(not iri(x) for x in r.spatial):flag('point_spatial_cardinality',r.uri)
   if profile=='v3':
    for typ in types:
     if typ in EXPECTED and (len(r.property)!=1 or r.property[0]!=EXPECTED[typ]):flag('M1_point_property_mismatch',r.uri)
  d=devices.get(one(r._asdict(),'device'))
  if d and d.spatial and not all(x in r.spatial for x in d.spatial):flag('point_spatial_integrity',r.uri)
 for r in t['devices'].itertuples(index=False):
  if len(r.uuid)!=1:flag('device_uuid_cardinality',r.uri)
  for key in ['spatial','mapping']:
   if len(r._asdict()[key])>1 or any(not iri(x) for x in r._asdict()[key]):flag('device_'+key+'_cardinality',r.uri)
  if r.mapping and not r.spatial:flag('mapped_device_spatial',r.uri)
 for r in t['mappings'].itertuples(index=False):
  if len(r.prov)<2:flag('mapping_provenance',r.uri)
  if len(r.device)!=1:flag('mapping_device',r.uri)
  if len(r.factual)!=1 or not isinstance(r.factual[0],Literal) or r.factual[0]!=Literal(False):flag('mapping_factual_false',r.uri)
  if len(r.origin)<1:flag('mapping_origin',r.uri)
  if len(r.spatial)<1:flag('mapping_spatial',r.uri)
 for r in t['contexts'].itertuples(index=False):
  if len(r.ifc)<1:flag('context_ifc',r.uri)
  if len(r.room)<1:flag('context_room',r.uri)
  if Literal(False) not in r.factual:flag('context_factual_false',r.uri)
 return issues

def mutate(sample, sid,points,devices,mappings,chosen):
 """Exact E8 scenario definitions, selecting same deterministic resources."""
 temp=next(p for p in points if (p,RDF.type,BRICK.Temperature_Sensor) in sample)
 humid=next(p for p in points if (p,RDF.type,BRICK.Relative_Humidity_Sensor) in sample)
 co2=next(p for p in points if (p,RDF.type,BRICK.CO2_Sensor) in sample)
 def po(p):return sorted((o for o in chosen if (o,EX.observedBySemanticPoint,p) in sample),key=str)
 ot,oh,oc=po(temp),po(humid),po(co2)
 m1,m2=mappings[:2]
 d=e8.get_one(sample,humid,EX.representsMeasurementFrom)
 source_uuid=str(e8.get_one(sample,d,EX.operationalUUID))
 other_uuid=next(str(e8.get_one(sample,dev,EX.operationalUUID)) for dev in devices if str(e8.get_one(sample,dev,EX.operationalUUID))!=source_uuid)
 def apply(g,s):
  if s=='F1':e8.remove_one(g,ot[0],SOSA.resultTime)
  elif s=='F2':e8.remove_one(g,ot[0],SOSA.hasSimpleResult)
  elif s=='F3':e8.remove_one(g,temp,EX.representsMeasurementFrom)
  elif s=='F4':e8.remove_one(g,m1,EX.factualSensorLocationClaim)
  elif s=='F5':e8.remove_provenance(g,m2)
  elif s=='F6':e8.remove_one(g,oc[0],SOSA.observedProperty)
  elif s=='F7':e8.remove_one(g,oc[0],EX.observedBySemanticPoint)
  elif s=='F8':e8.remove_one(g,co2,RDF.type)
  elif s=='F9':e8.replace(g,ot[1],SOSA.hasSimpleResult,Literal('incorrect',datatype=XSD.string))
  elif s=='F10':e8.remove_one(g,oh[0],EX.sourceUnit)
  elif s=='M1':e8.replace(g,temp,EX.observedProperty,EX.CO2Concentration)
  elif s=='M2':e8.replace(g,oc[1],SOSA.observedProperty,EX.RelativeHumidity)
  elif s=='M3':e8.replace(g,oh[1],EX.sourceOperationalUUID,Literal(other_uuid))
  elif s=='M4':e8.replace(g,ot[2],EX.sourceUnit,Literal('ppm'))
  elif s=='P1':e8.replace(g,m1,EX.factualSensorLocationClaim,Literal(True))
  elif s=='P2':e8.remove_provenance(g,m2)
  elif s=='N1':e8.replace(g,ot[2],SOSA.hasSimpleResult,Literal(22.5,datatype=XSD.double))
  elif s=='N2':e8.replace(g,ot[2],SOSA.resultTime,Literal('2025-03-11T12:15:00+00:00',datatype=XSD.dateTime))
  elif s=='N3':g.add((humid,RDFS.comment,Literal('Documented source point; not a physical location assertion.')))
  else:raise ValueError(s)
 g=Graph();g+=sample
 for s in ([sid] if isinstance(sid,str) else sid):apply(g,s)
 return g

def main(root):
 root=Path(root).expanduser().resolve();out=root/'SOIC_E12_7devices_outputs';out.mkdir(exist_ok=True)
 gp=e8.locate_graph(root)
 if gp is None:raise FileNotFoundError('E6 graph unavailable')
 print('Loading E6:',gp,flush=True);start=time.perf_counter()
 full=Graph();full.parse(str(gp),format='nt')
 sample,points,devices,mappings,chosen=e8.build_sample(full)
 counts={'graph_triples':len(full),'sample_triples':len(sample),'observations':len(chosen),'points':len(points),'devices':len(devices),'mappings':len(mappings),'loading_sampling_sec':round(time.perf_counter()-start,3)}
 print('Counts:',counts,flush=True);del full
 if counts['graph_triples']!=635286 or counts['observations']!=63:raise RuntimeError('Unexpected source/sample counts')
 shapes={key:Graph().parse(str(HERE/f'SOIC_E7_7devices_SHACL_{key}.ttl'),format='turtle') for key in ['v2','v3']}
 rows=[];issues=[]
 for ix,sid in enumerate(['BASELINE']+FAULTS+VALID+['COMBINED'],1):
  g=sample if sid=='BASELINE' else mutate(sample,COMBINED if sid=='COMBINED' else sid,points,devices,mappings,chosen)
  typ='baseline' if sid=='BASELINE' else ('combined' if sid=='COMBINED' else ('valid' if sid in VALID else 'fault'))
  for profile in ['v2','v3']:
   t=time.perf_counter();conf,rep,_=validate(data_graph=g,shacl_graph=shapes[profile],inference='none',abort_on_first=False,advanced=False)
   shacl_sec=time.perf_counter()-t; shacl_count=sum(1 for _ in rep.subjects(RDF.type,e8.SH.ValidationResult))
   t=time.perf_counter();tables=tabularize(g);conv_sec=time.perf_counter()-t
   t=time.perf_counter();ps=check_pandas(tables,profile);pandas_sec=time.perf_counter()-t
   agree=bool(conf)==(len(ps)==0)
   row={'scenario':sid,'kind':typ,'profile':profile,'shacl_conforms':bool(conf),'shacl_violations':shacl_count,'shacl_seconds':round(shacl_sec,6),'pandas_conforms':len(ps)==0,'pandas_rule_hits':len(ps),'pandas_conversion_seconds':round(conv_sec,6),'pandas_validation_seconds':round(pandas_sec,6),'pandas_total_seconds':round(conv_sec+pandas_sec,6),'agreement':agree}
   rows.append(row)
   issues.extend([{'scenario':sid,'profile':profile,**x} for x in ps])
  print(f'{ix}/21 {sid}:',[(r['profile'],r['shacl_conforms'],r['pandas_conforms']) for r in rows[-2:]],flush=True)
 dump(out/'E12_comparison.csv',rows);dump(out/'E12_pandas_rule_hits.csv',issues)
 summary={'status':'completed','counts':counts,'all_agree':all(r['agreement'] for r in rows),'discordances':[{'scenario':r['scenario'],'profile':r['profile']} for r in rows if not r['agreement']], 'comparison_note':'Pandas is explicitly provided all E7 v2/v3 rules and RDF-derived metadata; no native semantic discovery is claimed. Conversion time is separate. Both approaches run on same E8 mutated RDF sample.'}
 for p in ['v2','v3']:
  rr=[r for r in rows if r['profile']==p]
  summary[p]={'shacl_detected':sum(not r['shacl_conforms'] for r in rr if r['kind']=='fault'),'pandas_detected':sum(not r['pandas_conforms'] for r in rr if r['kind']=='fault'),'shacl_valid_accepted':sum(r['shacl_conforms'] for r in rr if r['kind']=='valid'),'pandas_valid_accepted':sum(r['pandas_conforms'] for r in rr if r['kind']=='valid'),'shacl_seconds_median_scenarios':statistics.median(r['shacl_seconds'] for r in rr),'pandas_conversion_seconds_median_scenarios':statistics.median(r['pandas_conversion_seconds'] for r in rr),'pandas_validation_seconds_median_scenarios':statistics.median(r['pandas_validation_seconds'] for r in rr)}
 (out/'E12_summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
 def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
 manifest={'python':sys.version,'platform':platform.platform(),'pandas':pd.__version__,'rdflib':rdflib.__version__,'pyshacl':getattr(pyshacl,'__version__','unknown'),'source_graph':str(gp),'sha256_source_graph':sha(gp),'sha256_E8_mutation_code':sha(HERE/'SOIC_E8_runner.py'),'sha256_shapes':{p:sha(HERE/f'SOIC_E7_7devices_SHACL_{p}.ttl') for p in ['v2','v3']},'E8_scenarios':FAULTS+VALID,'combined':COMBINED,'limitations':['Pandas inputs and semantic rules are extracted/formalized from RDF/SHACL; not independent ontology mapping','F5 and P2 encode the same provenance removal on the same mapping (duplicate fault mechanism)','Fixed 63-observation sample; no generalization to full graph or other buildings','Timing includes Python overhead and single execution; do not interpret as robust performance benchmark']}
 (out/'E12_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 zpath=root/'SOIC_E12_results_to_share.zip'
 with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED) as z:
  for fp in sorted(out.iterdir()):
   if fp.is_file():z.write(fp,fp.name)
 print('SUMMARY:',json.dumps(summary,indent=2,ensure_ascii=False),flush=True)
 print('RESULTS ZIP:',zpath,flush=True)

if __name__=='__main__':
 try:main(sys.argv[1] if len(sys.argv)>1 else HERE)
 except Exception:traceback.print_exc();raise
