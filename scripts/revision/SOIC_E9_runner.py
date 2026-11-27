"""SOIC E9 — SPARQL CQ1–CQ5 on the real seven-device RDF graph.
Preserves historical CQ3 (requires spatial context), adds CQ3_EXT (OPTIONAL).
No inferred location. Read-only graph. Run: python SOIC_E9_runner.py '/home/amina/Desktop/Semantic layer'
"""
from pathlib import Path
from collections import Counter
import sys, csv, json, time, zipfile, hashlib, platform, traceback
from rdflib import Graph, Namespace, RDF
import rdflib

EX=Namespace('https://example.org/taltech-edt/')
BRICK=Namespace('https://brickschema.org/schema/Brick#')
SOSA=Namespace('http://www.w3.org/ns/sosa/')
PROV=Namespace('http://www.w3.org/ns/prov#')
PREFIX='''PREFIX ex: <https://example.org/taltech-edt/>
PREFIX brick: <https://brickschema.org/schema/Brick#>
PREFIX sosa: <http://www.w3.org/ns/sosa/>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
'''

# CQ1–CQ5 preserve the published original queries (CQ3 demands spatial context).
CQ1='''SELECT ?obs ?sourceUUID ?time ?value ?unit ?semanticPoint ?property WHERE {
?obs a sosa:Observation ; ex:sourceOperationalUUID ?sourceUUID ; sosa:resultTime ?time ;
sosa:hasSimpleResult ?value ; ex:sourceUnit ?unit ; ex:observedBySemanticPoint ?semanticPoint ; sosa:observedProperty ?property . }'''
CQ2='''SELECT ?obs ?sourceUUID ?semanticPoint ?time ?value ?unit WHERE {
?obs a sosa:Observation ; ex:sourceOperationalUUID ?sourceUUID ;
ex:observedBySemanticPoint ?semanticPoint ; sosa:resultTime ?time ;
sosa:hasSimpleResult ?value ; ex:sourceUnit ?unit .
?semanticPoint a brick:CO2_Sensor . }'''
CQ3='''SELECT ?obs ?value ?time ?semanticPoint ?device ?spatialContext WHERE {
?obs a sosa:Observation ; sosa:hasSimpleResult ?value ; sosa:resultTime ?time ;
ex:observedBySemanticPoint ?semanticPoint .
?semanticPoint ex:representsMeasurementFrom ?device ; ex:experimentalSpatialContext ?spatialContext . }'''
CQ4='''SELECT ?obs ?sourceUUID ?provenance WHERE {
?obs a sosa:Observation ; ex:sourceOperationalUUID ?sourceUUID ;
prov:wasDerivedFrom ?provenance . }'''
CQ5='''SELECT ?mapping ?device ?spatialContext ?factualClaim ?mappingOrigin ?provenance WHERE {
?mapping a ex:SemanticEnrichmentMapping ; ex:mapsOperationalDevice ?device ;
ex:providesSpatialContext ?spatialContext ; ex:factualSensorLocationClaim ?factualClaim ;
ex:mappingOrigin ?mappingOrigin ; prov:wasDerivedFrom ?provenance .
} ORDER BY ?mapping ?provenance'''
CQ3_EXT='''SELECT ?obs ?value ?time ?semanticPoint ?device ?spatialContext WHERE {
?obs a sosa:Observation ; sosa:hasSimpleResult ?value ; sosa:resultTime ?time ;
ex:observedBySemanticPoint ?semanticPoint .
?semanticPoint ex:representsMeasurementFrom ?device .
OPTIONAL { ?semanticPoint ex:experimentalSpatialContext ?spatialContext . }
}'''
CQ6='''SELECT ?device ?uuid ?spatialContext WHERE {
?device a ex:OperationalMonitoringDevice ; ex:operationalUUID ?uuid .
OPTIONAL { ?point ex:representsMeasurementFrom ?device ; ex:experimentalSpatialContext ?spatialContext . }
}'''
CQ7='''SELECT ?point ?device ?uuid ?pointType WHERE {
?point ex:representsMeasurementFrom ?device ; a ?pointType .
?device a ex:OperationalMonitoringDevice ; ex:operationalUUID ?uuid .
FILTER (?pointType IN (brick:Temperature_Sensor, brick:Relative_Humidity_Sensor, brick:CO2_Sensor))
}'''
QUERY=[('CQ1',CQ1),('CQ2',CQ2),('CQ3_ORIGINAL_SPATIAL_REQUIRED',CQ3),('CQ3_EXT_OPTIONAL_SPATIAL',CQ3_EXT),('CQ4',CQ4),('CQ5',CQ5),('CQ6_DEVICE_SPATIAL_STATUS',CQ6),('CQ7_POINT_DEVICE',CQ7)]


def locate(root):
  candidates=[root/'SOIC_E6_7devices_results'/'taltech_7device_extended.nt',root/'taltech_7device_extended.nt']
  candidates+=sorted(root.glob('**/taltech_7device_extended.nt'),key=lambda p:len(p.parts))
  return next((p for p in candidates if p.is_file()),None)

def sha256(p):
  h=hashlib.sha256()
  with p.open('rb') as f:
    for blk in iter(lambda:f.read(2**20),b''):h.update(blk)
  return h.hexdigest()

def save_csv(path,rows,fields):
  with path.open('w',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def main(root):
  root=Path(root).expanduser().resolve();out=root/'SOIC_E9_7devices_outputs';out.mkdir(exist_ok=True,parents=True)
  src=locate(root)
  if src is None:raise FileNotFoundError('Missing E6 graph: taltech_7device_extended.nt under '+str(root))
  print('Graph:',src,flush=True)
  begin=time.perf_counter();g=Graph();g.parse(str(src),format='nt');load=time.perf_counter()-begin
  observations=set(g.subjects(RDF.type,SOSA.Observation))
  devices=set(g.subjects(RDF.type,EX.OperationalMonitoringDevice))
  points=set(g.subjects(EX.representsMeasurementFrom,None))
  mappings=set(g.subjects(RDF.type,EX.SemanticEnrichmentMapping))
  spatial_points={p for p in points if (p,EX.experimentalSpatialContext,None) in g}
  points_to_devices={p:set(g.objects(p,EX.representsMeasurementFrom)) for p in points}
  mapped_devices={d for p in spatial_points for d in points_to_devices[p]}
  co2_points=set(g.subjects(RDF.type,BRICK.CO2_Sensor))
  obs_point=Counter();obs_by_device=Counter();co2_obs=0
  anomalies=Counter()
  for o in observations:
    pp=set(g.objects(o,EX.observedBySemanticPoint))
    if len(pp)!=1:anomalies['observation_point_cardinality_not_one']+=1
    if not list(g.objects(o,SOSA.hasSimpleResult)):anomalies['missing_result']+=1
    if not list(g.objects(o,SOSA.resultTime)):anomalies['missing_time']+=1
    if not list(g.objects(o,PROV.wasDerivedFrom)):anomalies['missing_provenance']+=1
    for p in pp:
      obs_point[p]+=1
      for d in points_to_devices.get(p,()):obs_by_device[d]+=1
      if p in co2_points:co2_obs+=1
  counts={'triples':len(g),'observations':len(observations),'devices':len(devices),'points':len(points),
          'mappings':len(mappings),'mapped_devices':len(mapped_devices),'unmapped_devices':len(devices-mapped_devices),
          'co2_observations_independent':co2_obs,'spatial_context_points':len(spatial_points),
          'load_seconds':round(load,4),'anomalies':dict(anomalies)}
  (out/'E9_graph_counts.json').write_text(json.dumps(counts,indent=2),encoding='utf-8')
  print('Graph counts:',counts,flush=True)
  if (len(g),len(observations),len(devices),len(points))!=(635286,79386,7,21):
    raise AssertionError('Graph dimensions differ from verified E6. See E9_graph_counts.json')
  # Execute actual SELECT queries, fully exhaust result stream, save a sample (not just a COUNT query).
  summary=[];query_folder=out/'queries';query_folder.mkdir(exist_ok=True)
  for key,body in QUERY:
    (query_folder/(key+'.rq')).write_text(PREFIX+body+'\n',encoding='utf-8')
    print('Running',key,flush=True)
    t=time.perf_counter();result=g.query(PREFIX+body);cols=[str(c) for c in result.vars]
    n=0;sample=[];unique_obs=set();missing_spatial=0;device_uris=set();mapping_uris=set();invalid_claims=0
    for row in result:
      n+=1
      data={col:(str(v) if v is not None else '') for col,v in zip(cols,row)}
      if len(sample)<100:sample.append(data)
      if 'obs' in data:unique_obs.add(data['obs'])
      if 'device' in data:device_uris.add(data['device'])
      if 'mapping' in data:mapping_uris.add(data['mapping'])
      if 'spatialContext' in data and not data['spatialContext']:missing_spatial+=1
      if 'factualClaim' in data and data['factualClaim'].lower() not in ('false','0'):invalid_claims+=1
    sec=time.perf_counter()-t
    save_csv(out/(key+'_sample_first100.csv'),sample,cols)
    item={'query':key,'rows':n,'distinct_observations':len(unique_obs) if 'obs' in cols else None,
          'distinct_devices':len(device_uris) if 'device' in cols else None,
          'distinct_mappings':len(mapping_uris) if 'mapping' in cols else None,
          'rows_without_spatial_context':missing_spatial if 'spatialContext' in cols else None,
          'non_false_factual_claim_rows':invalid_claims if 'factualClaim' in cols else None,
          'elapsed_seconds':round(sec,4)}
    summary.append(item); print('   ',item,flush=True)
    save_csv(out/'E9_query_summary.csv',summary,list(item))
  byname={r['query']:r for r in summary}
  checks={
   'CQ1_complete':byname['CQ1']['rows']==len(observations)==byname['CQ1']['distinct_observations'],
   'CQ2_complete':byname['CQ2']['rows']==co2_obs==byname['CQ2']['distinct_observations'],
   'CQ3_extended_full_coverage':byname['CQ3_EXT_OPTIONAL_SPATIAL']['rows']==len(observations)==byname['CQ3_EXT_OPTIONAL_SPATIAL']['distinct_observations'],
   'CQ3_legacy_excludes_unmapped':byname['CQ3_ORIGINAL_SPATIAL_REQUIRED']['rows']<len(observations),
   'CQ4_complete':byname['CQ4']['rows']==len(observations)==byname['CQ4']['distinct_observations'],
   'CQ5_three_distinct_experimental_mappings':byname['CQ5']['distinct_mappings']==3,
   'CQ5_no_factual_location_claim':byname['CQ5']['non_false_factual_claim_rows']==0,
   'Seven_devices_and_three_mapped':len(devices)==7 and len(mapped_devices)==3 and len(devices-mapped_devices)==4,
   'Twenty_one_points':len(points)==21,
   'No_missing_result_time_provenance_or_point':sum(anomalies.values())==0
  }
  save_csv(out/'E9_checks.csv',[{'check':k,'passed':v} for k,v in checks.items()],['check','passed'])
  device_rows=[]
  for d in sorted(devices,key=str):
    uid=next(iter(g.objects(d,EX.operationalUUID)),None)
    dpts=[p for p in points if d in points_to_devices[p]]
    device_rows.append({'device_uri':str(d),'uuid':str(uid) if uid is not None else '',
                        'points':len(dpts),'observations':obs_by_device[d],
                        'experimental_spatial_mapping':d in mapped_devices})
  save_csv(out/'E9_per_device.csv',device_rows,list(device_rows[0]))
  print('Checks:',checks,flush=True)
  manifest={'source_file':str(src),'source_bytes':src.stat().st_size,'source_sha256':sha256(src),
            'python':sys.version,'rdflib':rdflib.__version__,'platform':platform.platform(),
            'query_design':'original CQ1–CQ5 with CQ3 historical; CQ3_EXT optional spatial; CQ6/CQ7 supplementary',
            'result_export':'First 100 rows of each query + full result counts and distinct IDs',
            'no_spatial_inference':True,'counts':counts,'checks':checks,
            'note':'Timing reflects one full execution per query, not a benchmark distribution.'}
  (out/'E9_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
  dest=root/'SOIC_E9_results_to_share.zip'
  with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for f in out.rglob('*'):
      if f.is_file():z.write(f,arcname=f.relative_to(out))
  print('Results archive:',dest,flush=True)
  if not all(checks.values()):
    print('NOTICE: Some checks failed. Share the ZIP for diagnosis (do not report validation success).',flush=True)
  else:print('All E9 checks passed.',flush=True)

if __name__=='__main__':
 root=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent
 try:main(root)
 except Exception:
  out=Path(root).expanduser().resolve()/'SOIC_E9_7devices_outputs';out.mkdir(exist_ok=True,parents=True)
  (out/'E9_error.log').write_text(traceback.format_exc(),encoding='utf-8')
  raise
