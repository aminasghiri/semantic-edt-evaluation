"""SOIC E15: semantic-aware rule-based screening, no clinical/operational ground truth.
Same 79,386 original TalTech observations; independent CSV measurement extraction,
RDF metadata for tabular contextual parity. No alteration to source files.
"""
from __future__ import annotations
import argparse, collections, csv, hashlib, json, platform, statistics, sys, time, traceback, zipfile
from pathlib import Path
import pandas as pd
import rdflib
from rdflib import Graph, Namespace, RDF

EX=Namespace('https://example.org/taltech-edt/')
PREFIX='''PREFIX ex: <https://example.org/taltech-edt/>\nPREFIX sosa: <http://www.w3.org/ns/sosa/>\nPREFIX prov: <http://www.w3.org/ns/prov#>\n'''
QUERY='''SELECT ?point ?device ?prop WHERE {
 ?point ex:representsMeasurementFrom ?device ; ex:observedProperty ?prop .
}'''

ALL=['99ca72a1-36de-4e79-b65d-16cdec7e42fb','c6f4d193-bab8-438a-8706-d2f60e0ef81b','d2948a1d-b2a0-435b-a9f6-abe67df61b70','d9a2275e-351a-4095-9e35-7cae87c0112f','f4a76a84-7b19-4f32-a681-3eabdaeaaabe','f5c3c0e6-cf08-439f-8d31-fc739c100455','fa54ef81-7df5-41e7-a5e8-5d97a69dc151']
VARS=['TEMPERATURESENSOR','HUMIDITYSENSOR','CO2SENSOR']
PROPERTY={
 'TEMPERATURESENSOR':str(EX.AirTemperature),
 'HUMIDITYSENSOR':str(EX.RelativeHumidity),
 'CO2SENSOR':str(EX.CO2Concentration),
}
# Screening thresholds are illustrative; NOT normative or fault/comfort labels.
RULES={
 'TEMPERATURESENSOR':{'low':18.0,'high':28.0,'threshold_unit':'as_recorded'},
 'HUMIDITYSENSOR':{'low':30.0,'high':70.0,'threshold_unit':'as_recorded'},
 'CO2SENSOR':{'low':None,'high':1000.0,'threshold_unit':'as_recorded'},
}


def dump(obj,p):p.write_text(json.dumps(obj,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def make_zip(out,root):
 target=root/'SOIC_E15_results_to_share.zip'
 with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED) as z:
  for f in sorted(out.iterdir()):
   if f.is_file() and f.suffix in ('.json','.csv','.txt','.log','.rq'):
    z.write(f,arcname=f.name)
 print('Archive à transmettre :',target,flush=True)
def normtime(v):
 t=pd.to_datetime(v,utc=True,errors='raise')
 return t.strftime('%Y-%m-%dT%H:%M:%S.%fZ')
def value_key(v):return round(float(v),6)
def key(rec):return (rec['uuid'],rec['variable'],rec['time_utc'],value_key(rec['value']),rec['unit'])
def classify(var,v):
 r=RULES[var];n=float(v)
 if r['low'] is not None and n<r['low']:return 'BELOW_EXPERIMENTAL_THRESHOLD'
 if r['high'] is not None and n>r['high']:return 'ABOVE_EXPERIMENTAL_THRESHOLD'
 return 'WITHIN_EXPERIMENTAL_RANGE'
def infer_var(uri):
 d={v:k for k,v in PROPERTY.items()}
 if uri not in d:raise ValueError('Unrecognised observedProperty: '+str(uri))
 return d[uri]
def device_uri(uuid):return str(EX['OperationalDevice_'+uuid.replace('-','_')])
def point_uri(uuid,var):return str(EX['Point_'+uuid.replace('-','_')+'_'+var])
def find_graph(root):
 opts=[root/'SOIC_E6_7devices_results'/'taltech_7device_extended.nt',root/'taltech_7device_extended.nt']
 opts += list(root.glob('**/taltech_7device_extended.nt'))
 for p in opts:
  if p.is_file():return p
 raise FileNotFoundError('Graphe E6 manquant: taltech_7device_extended.nt')
def original_sources(root):
 fs=[]
 for uuid in ALL:
  for var in VARS:
   p=root/'taltech_extracted'/f'{uuid}_{var}.csv'
   if not p.is_file():raise FileNotFoundError(str(p))
   fs.append((uuid,var,p))
 return fs

def get_csv_measurements(root,files):
 start=pd.Timestamp('2025-03-01',tz='UTC');end=pd.Timestamp('2025-03-31',tz='UTC')
 records=[];n=0
 for uuid,var,p in files:
  d=pd.read_csv(p,low_memory=False)
  required={'timestamp','value','unit'}
  if not required.issubset(d.columns):raise ValueError(f'CSV columns missing: {p} {required-set(d.columns)}')
  ts=pd.to_datetime(d.timestamp,utc=True,errors='coerce')
  if ts.isna().any():raise ValueError('Invalid CSV timestamp '+str(p))
  ok=(ts>=start)&(ts<end)
  sub=d.loc[ok,['value','unit']].copy();sub['time_utc']=ts.loc[ok].dt.strftime('%Y-%m-%dT%H:%M:%S.%fZ')
  if sub[['value','unit']].isna().any().any():raise ValueError('Missing value/unit '+str(p))
  for t,v,u in zip(sub.time_utc,sub.value,sub.unit):
   records.append({'uuid':uuid,'variable':var,'time_utc':t,'value':float(v),'unit':str(u),
                   'csv_file':p.name,'point_uri':point_uri(uuid,var),'device_uri':device_uri(uuid),
                   'property_uri':PROPERTY[var]})
  n+=len(sub)
 if n!=79386:raise AssertionError(f'CSV observations {n} != 79386')
 return records

def get_rdf_measurements(g,out):
 (out/'E15_sparql_diagnostic.rq').write_text(PREFIX+QUERY+'\n',encoding='utf-8')
 # Actual SPARQL semantic selection on 21 points, then RDF observation traversal.
 qrows=list(g.query(PREFIX+QUERY))
 point_metadata={}
 for point,device,prop in qrows:
  spaces=list(g.objects(point,EX.experimentalSpatialContext))
  if len(spaces)>1:raise ValueError('Multiple spatial contexts')
  point_metadata[str(point)]=(str(device),str(prop),str(spaces[0]) if spaces else '')
 if len(point_metadata)!=21:raise AssertionError('SPARQL point selection !=21')
 for uuid in ALL:
  for var in VARS:
   p=point_uri(uuid,var)
   if p not in point_metadata:raise ValueError('Missing semantic point '+p)
   dev,prop,space=point_metadata[p]
   if dev!=device_uri(uuid) or prop!=PROPERTY[var]:raise ValueError('Incorrect point metadata '+p)
 t0=time.perf_counter();rows=[]
 for obs in g.subjects(RDF.type,Namespace('http://www.w3.org/ns/sosa/').Observation):
  def one(pred):
   values=list(g.objects(obs,pred))
   if len(values)!=1:raise ValueError(f'Observation cardinality {obs} {pred}: {len(values)}')
   return values[0]
  uuid=str(one(EX.sourceOperationalUUID))
  pt=str(one(EX.observedBySemanticPoint))
  prop=str(one(Namespace('http://www.w3.org/ns/sosa/').observedProperty))
  var=infer_var(prop)
  if pt!=point_uri(uuid,var):raise ValueError('Observation linked to wrong semantic point')
  dev,point_prop,space=point_metadata[pt]
  if point_prop!=prop:raise ValueError('Observation/point property mismatch')
  rows.append({'uuid':uuid,'variable':var,
               'time_utc':normtime(str(one(Namespace('http://www.w3.org/ns/sosa/').resultTime))),
               'value':float(one(Namespace('http://www.w3.org/ns/sosa/').hasSimpleResult)),
               'unit':str(one(EX.sourceUnit)),'observation_uri':str(obs),'point_uri':pt,
               'property_uri':prop,'device_uri':dev,
               'source_provenance':str(one(Namespace('http://www.w3.org/ns/prov#').wasDerivedFrom)),
               'experimental_spatial_context':space})
 secs=time.perf_counter()-t0
 return rows,secs

def compare_records(rdf,csv_,out):
 left=collections.Counter(map(key,rdf));right=collections.Counter(map(key,csv_))
 only_rdf=left-right;only_csv=right-left
 summary={'rdf_rows':len(rdf),'csv_rows':len(csv_),'matching_multiplicities':not(only_rdf or only_csv),
 'unmatched_rdf_rows':sum(only_rdf.values()),'unmatched_csv_rows':sum(only_csv.values()),
 'key_fields':['uuid','variable','UTC_timestamp','numeric_value_rounded_6_decimals','unit'],
 'caveat':'Multiplicity-preserving matching; identical raw duplicates are matched by count, not by original row identity.'}
 dump(summary,out/'E15_measurement_parity.json')
 if only_rdf or only_csv:
  examples=[{'side':a,'key':str(k),'count':n} for a,c in [('rdf_only',only_rdf),('csv_only',only_csv)] for k,n in c.most_common(20)]
  pd.DataFrame(examples).to_csv(out/'E15_unmatched_examples.csv',index=False)
  raise AssertionError('RDF / original CSV measurement mismatch: inspect E15_measurement_parity.json')
 return summary

def compare_diagnostics(rdf,csv_,out):
 for a in (rdf,csv_):
  for r in a:r['status']=classify(r['variable'],r['value'])
 rd=collections.Counter((key(r),r['status']) for r in rdf)
 cd=collections.Counter((key(r),r['status']) for r in csv_)
 if rd!=cd:raise AssertionError('Diagnostic decisions differ by observation key')
 def stat(records):
  t=collections.Counter(r['status'] for r in records)
  return {v:int(t[v]) for v in ('ABOVE_EXPERIMENTAL_THRESHOLD','BELOW_EXPERIMENTAL_THRESHOLD','WITHIN_EXPERIMENTAL_RANGE')}
 summaries=[]
 for label,records in (('RDF',rdf),('CSV_PANDAS',csv_)):
  for uuid in ALL:
   for var in VARS:
    ss=[r for r in records if r['uuid']==uuid and r['variable']==var]
    row={'backend':label,'uuid':uuid,'variable':var,'observations':len(ss)}
    row.update(stat(ss));summaries.append(row)
 pd.DataFrame(summaries).to_csv(out/'E15_per_device_variable.csv',index=False)
 total=stat(rdf)
 nflag=total['ABOVE_EXPERIMENTAL_THRESHOLD']+total['BELOW_EXPERIMENTAL_THRESHOLD']
 # Show a reproducible sample of threshold flag events including provenance only for RDF.
 sample=sorted((r for r in rdf if r['status']!='WITHIN_EXPERIMENTAL_RANGE'),key=lambda r:(r['time_utc'],r['uuid'],r['variable'],r['observation_uri']))[:150]
 pd.DataFrame(sample,columns=['uuid','variable','time_utc','value','unit','status','observation_uri','point_uri','property_uri','device_uri','source_provenance','experimental_spatial_context']).to_csv(out/'E15_diagnostic_examples_first150.csv',index=False)
 return {'status_counts':total,'flag_count':nflag,'flag_percentage':round(100*nflag/len(rdf),5),
 'same_diagnostic_decision_for_all_observations':True,
 'no_ground_truth_fault_labels':True,'thresholds_are_illustrative':True,
 'rdf_provenance_links_in_extracted_rows':sum(bool(r['source_provenance']) for r in rdf),
 'rdf_point_links_in_extracted_rows':sum(bool(r['point_uri']) for r in rdf),
 'tabular_context_sources':'Original CSV file names; point metadata copied from E6 identifiers, not independently established physical mappings.'}

def benchmark(records,reps=5):
 durations=[];counts=[]
 for _ in range(reps):
  t=time.perf_counter()
  f=collections.Counter(classify(r['variable'],r['value']) for r in records)
  durations.append(time.perf_counter()-t);counts.append(dict(f))
 if any(c!=counts[0] for c in counts):raise AssertionError('Inconsistent repeated classification')
 return {'repetitions':reps,'classification_median_seconds':round(statistics.median(durations),6),
         'classification_seconds':[round(x,6) for x in durations],
         'note':'In-memory classification only; loading/parsing/query times measured separately. Not a same-engine benchmark.'}

def main(root):
 root=Path(root).expanduser().resolve();out=root/'SOIC_E15_results';out.mkdir(parents=True,exist_ok=True)
 files=original_sources(root);graphfile=find_graph(root)
 print('E15 inputs:',graphfile, 'CSV files:',len(files),flush=True)
 report={'run_completed':False,'thresholds':RULES,'input_graph':str(graphfile),'input_graph_sha256':digest(graphfile),
         'python':sys.version,'rdflib':rdflib.__version__,'pandas':pd.__version__,'platform':platform.platform(),
         'scope':'Screening only; not AFDD ground truth; no comfort or safety normative claim.',
         'mapping_note':'Three experimental spatial mappings are not factual physical localisation; four devices without mapping remain included.',
         'csv_sources':[{'file':p.name,'sha256':digest(p)} for _,_,p in files]}
 try:
  t=time.perf_counter();csvrows=get_csv_measurements(root,files);report['csv_read_seconds']=round(time.perf_counter()-t,5)
  print('CSV measurements:',len(csvrows),flush=True)
  t=time.perf_counter();g=Graph();g.parse(str(graphfile),format='nt');report['rdf_load_seconds']=round(time.perf_counter()-t,5)
  if len(g)!=635286:raise AssertionError(f'Graph has {len(g)} triples, expected 635286')
  rdfrows,report['rdf_observation_traversal_seconds']=get_rdf_measurements(g,out)
  print('RDF measurements:',len(rdfrows),flush=True)
  report['measurement_parity']=compare_records(rdfrows,csvrows,out)
  report['diagnostic_parity']=compare_diagnostics(rdfrows,csvrows,out)
  report['rdf_classification_timing']=benchmark(rdfrows)
  report['csv_classification_timing']=benchmark(csvrows)
  report['graph_triples']=len(g)
  report['run_completed']=True
  dump(report,out/'E15_summary.json')
  (out/'E15_interpretation.txt').write_text(
   'This experiment performs rule-based SCREENING on original measured T/RH/CO2 values.\n'
   'The declared thresholds are illustrative and do NOT establish actual equipment faults, health limits, comfort compliance, or ground truth.\n'
   'Both RDF and CSV pipelines apply the SAME numerical rules and are expected to match.\n'
   'RDF exposes point, property, observation, device and prov:wasDerivedFrom relations in the graph.\n'
   'CSV baseline uses explicit data labels, CSV filenames and metadata based on RDF identifiers; it does not prove that RDF is necessary for diagnostic computation.\n'
   'All seven devices are retained without asserting physical IFC localization.\n',encoding='utf-8')
  print('E15 SUCCESS:',report['diagnostic_parity'],flush=True)
 except Exception:
  (out/'E15_error.log').write_text(traceback.format_exc(),encoding='utf-8')
  report['error']='See E15_error.log';dump(report,out/'E15_summary.json')
  raise
 finally:make_zip(out,root)

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('root',type=Path);main(ap.parse_args().root)
