#!/usr/bin/env python3
"""E11 reproducible RDF vs tabular comparison on the SAME seven-device TalTech case.
Modes: prepare, rdf, csv, report. No source files are modified.
Preparatory metadata are exported from the RDF graph (an ENRICHED CSV baseline,
NOT metadata natively available from raw sensor CSVs). Query times exclude loading,
and metadata preparation is reported independently. No causal or universal claims.
"""
from pathlib import Path
import argparse, csv, hashlib, json, platform, resource, statistics, sys, time, traceback, zipfile
import pandas as pd
import rdflib
from rdflib import Graph, Namespace, RDF

EX=Namespace('https://example.org/taltech-edt/')
BRICK=Namespace('https://brickschema.org/schema/Brick#')
SOSA=Namespace('http://www.w3.org/ns/sosa/')
PROV=Namespace('http://www.w3.org/ns/prov#')
UUIDS=[
'99ca72a1-36de-4e79-b65d-16cdec7e42fb',
'c6f4d193-bab8-438a-8706-d2f60e0ef81b',
'd2948a1d-b2a0-435b-a9f6-abe67df61b70',
'd9a2275e-351a-4095-9e35-7cae87c0112f',
'f4a76a84-7b19-4f32-a681-3eabdaeaaabe',
'f5c3c0e6-cf08-439f-8d31-fc739c100455',
'fa54ef81-7df5-41e7-a5e8-5d97a69dc151']
VARS=['TEMPERATURESENSOR','HUMIDITYSENSOR','CO2SENSOR']
BRICK_TYPES={'TEMPERATURESENSOR':BRICK.Temperature_Sensor,
             'HUMIDITYSENSOR':BRICK.Relative_Humidity_Sensor,
             'CO2SENSOR':BRICK.CO2_Sensor}
PROPERTIES={'TEMPERATURESENSOR':EX.AirTemperature,
            'HUMIDITYSENSOR':EX.RelativeHumidity,
            'CO2SENSOR':EX.CO2Concentration}
PREFIX='''PREFIX ex: <https://example.org/taltech-edt/>
PREFIX sosa: <http://www.w3.org/ns/sosa/>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX brick: <https://brickschema.org/schema/Brick#>
'''
# Aggregate results to avoid conflating full-result transfer and server-side query cost.
QUERIES={
 'Q1_all':'''SELECT (COUNT(?obs) AS ?n) WHERE { ?obs a sosa:Observation . }''',
 'Q2_CO2':'''SELECT (COUNT(?obs) AS ?n) WHERE { ?obs a sosa:Observation ; ex:observedBySemanticPoint ?point . ?point a brick:CO2_Sensor . }''',
 'Q3_by_device':'''SELECT ?uuid (COUNT(?obs) AS ?n) WHERE { ?obs a sosa:Observation ; ex:observedBySemanticPoint ?point . ?point ex:representsMeasurementFrom ?device . ?device ex:operationalUUID ?uuid . } GROUP BY ?uuid''',
 'Q4_optional_spatial':'''SELECT ?uuid (COUNT(?obs) AS ?n) WHERE { ?obs a sosa:Observation ; ex:observedBySemanticPoint ?point . ?point ex:representsMeasurementFrom ?device . ?device ex:operationalUUID ?uuid . OPTIONAL { ?point ex:experimentalSpatialContext ?context } } GROUP BY ?uuid''',
 'Q5_provenance':'''SELECT (COUNT(DISTINCT ?obs) AS ?n) WHERE { ?obs a sosa:Observation ; prov:wasDerivedFrom ?origin . }''',
 'Q6_obs_point':'''SELECT (COUNT(?obs) AS ?n) WHERE { ?obs a sosa:Observation ; ex:observedBySemanticPoint ?point . }''',
}
EXPECTED={'Q1_all':79386,'Q2_CO2':26381,'Q5_provenance':79386,'Q6_obs_point':79386}

def current_rss_mb():
 try:
  import psutil
  return round(psutil.Process().memory_info().rss/1048576,3)
 except ImportError:return None

def peak_rss_mb():
 # Linux ru_maxrss is in KiB. Process-specific runs enable comparison.
 return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,3)

def sha256(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1048576),b''):h.update(block)
 return h.hexdigest()

def find_graph(root):
 direct=root/'SOIC_E6_7devices_results'/'taltech_7device_extended.nt'
 if direct.is_file():return direct
 direct=root/'taltech_7device_extended.nt'
 if direct.is_file():return direct
 raise FileNotFoundError('Graph E6 absent: '+str(direct))

def graph_load(p):
 t=time.perf_counter();g=Graph();g.parse(str(p),format='nt')
 return g,time.perf_counter()-t

def one(g,sub,predicate):
 vals=list(g.objects(sub,predicate))
 if len(vals)!=1:raise ValueError(f'Cardinality !=1: {sub} {predicate} [{len(vals)}]')
 return vals[0]

def export_metadata(g,out):
 records=[]
 for uid in UUIDS:
  device=EX['OperationalDevice_'+uid.replace('-','_')]
  if (device,RDF.type,EX.OperationalMonitoringDevice) not in g:raise ValueError('Missing device '+uid)
  if str(one(g,device,EX.operationalUUID))!=uid:raise ValueError('UUID mismatch '+uid)
  for var in VARS:
   pt=EX['Point_'+uid.replace('-','_')+'_'+var]
   if (pt,RDF.type,BRICK_TYPES[var]) not in g:raise ValueError('Brick type missing '+str(pt))
   if one(g,pt,EX.representsMeasurementFrom)!=device:raise ValueError('Point-device mismatch')
   if one(g,pt,EX.observedProperty)!=PROPERTIES[var]:raise ValueError('Point property mismatch')
   space=list(g.objects(pt,EX.experimentalSpatialContext))
   if len(space)>1:raise ValueError('Multiple spatial contexts for '+str(pt))
   records.append(dict(uuid=uid,variable=var,point_uri=str(pt),device_uri=str(device),
                       brick_type=str(BRICK_TYPES[var]),observed_property=str(PROPERTIES[var]),
                       experimental_spatial_context=str(space[0]) if space else '',
                       point_provenance=' | '.join(sorted(map(str,g.objects(pt,PROV.wasDerivedFrom))))))
 if len(records)!=21:raise AssertionError('Expected 21 point rows')
 pd.DataFrame(records).to_csv(out/'E11_tabular_metadata_FROM_RDF.csv',index=False)
 return records

def prepare(root,out):
 gp=find_graph(root)
 g,load=graph_load(gp)
 if len(g)!=635286:raise ValueError(f'Unexpected RDF triples: {len(g)}')
 t=time.perf_counter()
 records=export_metadata(g,out)
 prep=time.perf_counter()-t
 total_obs=sum(1 for _ in g.subjects(RDF.type,SOSA.Observation))
 if total_obs!=79386:raise ValueError(f'RDF observation count !=79386: {total_obs}')
 files=[]
 for uid in UUIDS:
  for var in VARS:
   fp=root/'taltech_extracted'/f'{uid}_{var}.csv'
   if not fp.is_file():raise FileNotFoundError(str(fp))
   files.append({'path':str(fp),'bytes':fp.stat().st_size,'sha256':sha256(fp)})
 details={'graph_path':str(gp),'graph_bytes':gp.stat().st_size,'graph_sha256':sha256(gp),
          'rdf_load_seconds_in_preparation':round(load,4),
          'metadata_export_seconds':round(prep,4),
          'metadata_rows':len(records),'source_CSV_count':len(files),'source_CSV':files,
          'data_window_UTC':'2025-03-01 inclusive to 2025-03-31 exclusive',
          'warning':'Tabular metadata extracted from RDF; NOT provided natively by raw TalTech CSV.'}
 (out/'E11_preparation.json').write_text(json.dumps(details,indent=2),encoding='utf-8')
 print('Metadata exported, RDF loaded, source files inventoried; see E11_preparation.json',flush=True)

def normalize_result(name,rows):
 if name in ('Q3_by_device','Q4_optional_spatial'):
  out={str(r[0]):int(str(r[1])) for r in rows}
  if len(out)!=7:raise ValueError(f'{name}: expected 7 distinct UUIDs, got {len(out)}')
  return dict(sorted(out.items()))
 if len(rows)!=1:raise ValueError(f'{name} returned {len(rows)} rows')
 return int(str(rows[0][0]))

def read_csv_baseline(root,out):
 start=pd.Timestamp('2025-03-01T00:00:00Z');end=pd.Timestamp('2025-03-31T00:00:00Z')
 frame=[]
 for uid in UUIDS:
  for var in VARS:
   f=root/'taltech_extracted'/f'{uid}_{var}.csv'
   d=pd.read_csv(f,low_memory=False)
   for col in ('timestamp','value','unit'):
    if col not in d:raise ValueError('Missing '+col+' in '+str(f))
   tt=pd.to_datetime(d.timestamp,utc=True,errors='coerce')
   valid=tt.ge(start)&tt.lt(end)
   dd=d.loc[valid,['value','unit']].copy()
   dd['timestamp']=tt.loc[valid].to_numpy()
   dd['uuid']=uid;dd['variable']=var
   dd['source_csv']=f.name
   if dd[['value','unit']].isna().any().any():raise ValueError('Missing CSV values')
   frame.append(dd)
 data=pd.concat(frame,ignore_index=True)
 if len(data)!=79386:raise ValueError(f'CSV expected 79386 observations; got {len(data)}')
 metadata=pd.read_csv(out/'E11_tabular_metadata_FROM_RDF.csv',keep_default_na=False)
 if len(metadata)!=21:raise ValueError('Expected 21 metadata rows')
 return data,metadata

def rdf_test(name,g):
 rows=list(g.query(PREFIX+QUERIES[name]))
 return normalize_result(name,rows)

def csv_test(name,df,meta):
 if name=='Q1_all':return int(len(df))
 if name=='Q2_CO2':return int((df.variable=='CO2SENSOR').sum())
 if name=='Q3_by_device':return {str(k):int(v) for k,v in sorted(df.groupby('uuid').size().items())}
 if name=='Q4_optional_spatial':
  # OPTIONAL spatial context; even unmapped devices must remain in results.
  d=df.merge(meta[['uuid','variable','experimental_spatial_context']],on=['uuid','variable'],validate='many_to_one')
  return {str(k):int(v) for k,v in sorted(d.groupby('uuid').size().items())}
 if name=='Q5_provenance':return int(df.source_csv.notna().sum())
 if name=='Q6_obs_point':
  matched=df.merge(meta[['uuid','variable','point_uri']],on=['uuid','variable'],validate='many_to_one')
  return int(matched.point_uri.notna().sum())
 raise ValueError(name)

def benchmark(root,out,mode,reps):
 t0=time.perf_counter()
 if mode=='rdf':
  g,load=graph_load(find_graph(root))
  if len(g)!=635286:raise ValueError('Wrong RDF graph size')
 else:
  df,meta=read_csv_baseline(root,out)
  load=time.perf_counter()-t0
 print('Loaded',mode,'in',round(load,3),'seconds',flush=True)
 results={};samples=[]
 for name in QUERIES:
  vals=[];dur=[]
  for i in range(reps):
   start=time.perf_counter()
   val=rdf_test(name,g) if mode=='rdf' else csv_test(name,df,meta)
   secs=time.perf_counter()-start
   vals.append(val);dur.append(secs)
  if any(v!=vals[0] for v in vals[1:]):raise AssertionError('Non-deterministic result '+name)
  if name in EXPECTED and vals[0]!=EXPECTED[name]:raise AssertionError(f'{name} expected {EXPECTED[name]} got {vals[0]}')
  results[name]=vals[0]
  samples.append(dict(task=name,backend=mode,repetitions=reps,median_seconds=round(statistics.median(dur),6),
                      min_seconds=round(min(dur),6),max_seconds=round(max(dur),6),
                      repetitions_seconds=';'.join(f'{x:.6f}' for x in dur),
                      result_json=json.dumps(vals[0],sort_keys=True)))
  print(name,vals[0] if isinstance(vals[0],int) else f'{len(vals[0])} devices', 'median s',round(statistics.median(dur),5),flush=True)
 pd.DataFrame(samples).to_csv(out/f'E11_benchmark_{mode}.csv',index=False)
 details={'backend':mode,'triples':len(g) if mode=='rdf' else None,'observations':79386,
          'load_seconds':round(load,5),'max_rss_mb_process':peak_rss_mb(),
          'rss_mb_end':current_rss_mb(),'repetitions':reps,'results':results,
          'rdflib':rdflib.__version__,'pandas':pd.__version__,
          'python':sys.version,'platform':platform.platform(),
          'comparison_notes':('SPARQL queries on RDF N-Triples; includes RDF model semantics' if mode=='rdf'
             else 'Pandas on raw TalTech CSV and RDF-exported 21-row metadata; CSV does not natively contain Brick, IFC or PROV-O semantics.')}
 (out/f'E11_backend_{mode}.json').write_text(json.dumps(details,indent=2),encoding='utf-8')

def report(out):
 rdf=json.loads((out/'E11_backend_rdf.json').read_text())
 csv_=json.loads((out/'E11_backend_csv.json').read_text())
 rows=[]
 a=pd.read_csv(out/'E11_benchmark_rdf.csv').set_index('task')
 b=pd.read_csv(out/'E11_benchmark_csv.csv').set_index('task')
 parity=[]
 for name in QUERIES:
  same=rdf['results'][name]==csv_['results'][name]
  parity.append(same)
  tr=float(a.loc[name,'median_seconds']);tc=float(b.loc[name,'median_seconds'])
  rows.append({'task':name,'identical_result':same,'rdf_median_seconds':tr,'csv_median_seconds':tc,
               'rdf_over_csv_time_ratio':round(tr/tc,3) if tc>0 else None,
               'result':json.dumps(rdf['results'][name],sort_keys=True)})
 pd.DataFrame(rows).to_csv(out/'E11_final_comparison.csv',index=False)
 checks={'parity_all_six_tasks':all(parity),'rdf_load_seconds':rdf['load_seconds'],
         'csv_load_seconds':csv_['load_seconds'],
         'rdf_process_peak_rss_mb':rdf['max_rss_mb_process'],
         'csv_process_peak_rss_mb':csv_['max_rss_mb_process'],
         'note':'No SHACL-vs-Pandas validation time measured in this phase. CSV provenance is filename-based, not PROV-O equivalent.'}
 (out/'E11_final_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
 if not all(parity):raise AssertionError('Result mismatch between pipelines; inspect E11_final_comparison.csv')
 zipout=out.parent/'SOIC_E11_results_to_share.zip'
 with zipfile.ZipFile(zipout,'w',compression=zipfile.ZIP_DEFLATED) as z:
  for f in sorted(out.iterdir()):
   if f.is_file() and f.suffix in ('.csv','.json','.log'):
    z.write(f,arcname=f.name)
 print('Completed. Send:',zipout,flush=True)

def main():
 parser=argparse.ArgumentParser();parser.add_argument('root',type=Path)
 parser.add_argument('--mode',required=True,choices=['prepare','rdf','csv','report'])
 parser.add_argument('--reps',type=int,default=3)
 arg=parser.parse_args();root=arg.root.expanduser().resolve();out=root/'SOIC_E11_comparison_results'
 out.mkdir(exist_ok=True)
 if arg.reps<1:raise ValueError('reps must be >= 1')
 try:
  if arg.mode=='prepare':prepare(root,out)
  elif arg.mode=='report':report(out)
  else:benchmark(root,out,arg.mode,arg.reps)
 except Exception:
  (out/f'E11_error_{arg.mode}.log').write_text(traceback.format_exc(),encoding='utf-8')
  raise
if __name__=='__main__':main()
