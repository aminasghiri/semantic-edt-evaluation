"""SOIC extension: preserve original 3-device RDF; add four actual TalTech devices, no unverified spatial mapping.
Run: python SOIC_E6_build_7devices.py /home/amina/Desktop/"Semantic layer"
Inputs: extracted source directories taltech_extracted and taltech_rdf_graph_corrected
Outputs: taltech_7device_extended.nt, extension_source_counts.csv, extension_validation.csv, extension_cq.csv, E6_manifest.json. SHACL is NOT executed here.
"""
from pathlib import Path
from collections import Counter
import io, zipfile, re, csv, time, json, sys
import pandas as pd
from rdflib import Graph, Namespace, URIRef, Literal, RDF, RDFS, XSD

ROOT=Path(sys.argv[1]).expanduser().resolve() if len(sys.argv)>1 else Path(__file__).resolve().parent
OUT=ROOT/'SOIC_E6_7devices_results'
OUT.mkdir(parents=True,exist_ok=True)
EX=Namespace('https://example.org/taltech-edt/')
BRICK=Namespace('https://brickschema.org/schema/Brick#')
SOSA=Namespace('http://www.w3.org/ns/sosa/')
PROV=Namespace('http://www.w3.org/ns/prov#')
SH=Namespace('http://www.w3.org/ns/shacl#')
MEASURE={
 'TEMPERATURESENSOR':(BRICK.Temperature_Sensor,EX.AirTemperature),
 'HUMIDITYSENSOR':(BRICK.Relative_Humidity_Sensor,EX.RelativeHumidity),
 'CO2SENSOR':(BRICK.CO2_Sensor,EX.CO2Concentration),
}
ORIGINAL={'c6f4d193-bab8-438a-8706-d2f60e0ef81b','d2948a1d-b2a0-435b-a9f6-abe67df61b70','f4a76a84-7b19-4f32-a681-3eabdaeaaabe'}
ALL=['99ca72a1-36de-4e79-b65d-16cdec7e42fb','c6f4d193-bab8-438a-8706-d2f60e0ef81b','d2948a1d-b2a0-435b-a9f6-abe67df61b70','d9a2275e-351a-4095-9e35-7cae87c0112f','f4a76a84-7b19-4f32-a681-3eabdaeaaabe','f5c3c0e6-cf08-439f-8d31-fc739c100455','fa54ef81-7df5-41e7-a5e8-5d97a69dc151']
NEW=[d for d in ALL if d not in ORIGINAL]

def add(g,s,p,o):g.add((s,p,o))

def build():
 start=time.time()
 if True:
  ref=ROOT/'taltech_rdf_graph_corrected'/'taltech_semantic_graph_corrected.ttl'
  if not ref.is_file():
   raise FileNotFoundError(f'Missing reference RDF: {ref}')
  g=Graph()
  g.parse(str(ref),format='turtle')
  baseline=len(g)
  baseline_observations=len(set(g.subjects(RDF.type,SOSA.Observation)))
  print('Baseline:',baseline,baseline_observations,flush=True)
  summaries=[]
  for uuid in NEW:
   safe=uuid.replace('-','_'); device=EX['OperationalDevice_'+safe]
   add(g,device,RDF.type,EX.OperationalMonitoringDevice)
   add(g,device,EX.operationalUUID,Literal(uuid))
   add(g,device,PROV.wasDerivedFrom,EX.TalTech_Operational_Data)
   # No ex:experimentalSpatialContext and no ex:hasSemanticEnrichmentMapping:
   # source does not establish device-to-room or device-to-IFC links.
   for variable in MEASURE:
    file=ROOT/'taltech_extracted'/f'{uuid}_{variable}.csv'
    df=pd.read_csv(file)
    # Original source schema: inspect source columns; no inferred unit conversion.
    if uuid==NEW[0]:print('Source columns:',list(df.columns),flush=True)
    ts_col=next(c for c in df.columns if c.lower() in ('timestamp','time','datetime'))
    value_col=next(c for c in df.columns if c.lower() in ('value','measurement','reading'))
    unit_col=next((c for c in df.columns if c.lower()=='unit'),None)
    ts=pd.to_datetime(df[ts_col],utc=True,errors='coerce')
    mask=ts.ge(pd.Timestamp('2025-03-01',tz='UTC')) & ts.lt(pd.Timestamp('2025-03-31',tz='UTC'))
    dat=df.loc[mask].copy(); dat['_ts']=ts[mask]
    if dat['_ts'].isna().any() or dat[value_col].isna().any():raise ValueError('Missing values')
    point=EX[f'Point_{safe}_{variable}']
    cls,prop=MEASURE[variable]
    add(g,point,RDF.type,cls); add(g,point,RDFS.label,Literal(f'{variable} point for operational device {uuid}'))
    add(g,point,PROV.wasDerivedFrom,EX.TalTech_Operational_Data)
    add(g,point,EX.observedProperty,prop)
    add(g,point,EX.representsMeasurementFrom,device)
    units=set(dat[unit_col].dropna().astype(str)) if unit_col else set()
    if len(units)!=1:raise ValueError(f'{uuid} {variable} units {units}')
    for idx,(t,v) in enumerate(zip(dat['_ts'],dat[value_col]),start=1):
     # Same URI structure as original, use a local sequential suffix to disambiguate repeated timestamps.
     key=t.strftime('%Y%m%dT%H%M%S')
     obs=EX[f'Observation_{safe}_{variable}_{key}_{idx}']
     add(g,obs,RDF.type,SOSA.Observation)
     add(g,obs,PROV.wasDerivedFrom,EX.TalTech_Operational_Data)
     add(g,obs,SOSA.hasSimpleResult,Literal(float(v),datatype=XSD.double))
     add(g,obs,SOSA.observedProperty,prop)
     add(g,obs,SOSA.resultTime,Literal(t.isoformat(),datatype=XSD.dateTime))
     add(g,obs,EX.observedBySemanticPoint,point)
     add(g,obs,EX.sourceOperationalUUID,Literal(uuid))
     add(g,obs,EX.sourceUnit,Literal(next(iter(units))))
    summaries.append({'uuid':uuid,'measurement':variable,'observations':len(dat),'unit':next(iter(units))})
    print(uuid[:8],variable,len(dat),flush=True)
  print('Generated graph:',len(g),flush=True)
  g.serialize(destination=str(OUT/'taltech_7device_extended.nt'),format='nt')
  pd.DataFrame(summaries).to_csv(OUT/'extension_source_counts.csv',index=False)
  graph_obs=len(set(g.subjects(RDF.type,SOSA.Observation)))
  devices=set(g.subjects(RDF.type,EX.OperationalMonitoringDevice))
  pts={s for cls,_ in MEASURE.values() for s in g.subjects(RDF.type,cls)}
  # Executable integrity tests and semantic traceability (separate from SHACL validation)
  checks={
   'baseline_triples':baseline,'baseline_observations':baseline_observations,
   'extended_triples':len(g),'extended_observations':graph_obs,
   'operational_devices':len(devices),'brick_points':len(pts),
   'new_observations':graph_obs-baseline_observations,
   'observations_missing_result':sum(not list(g.objects(o,SOSA.hasSimpleResult)) for o in g.subjects(RDF.type,SOSA.Observation)),
   'observations_missing_point':sum(not list(g.objects(o,EX.observedBySemanticPoint)) for o in g.subjects(RDF.type,SOSA.Observation)),
   'new_devices_with_spatial_mapping':sum(bool(list(g.objects(EX['OperationalDevice_'+u.replace('-','_')],EX.experimentalSpatialContext))) for u in NEW),
   'original_devices_with_spatial_mapping':sum(bool(list(g.objects(EX['OperationalDevice_'+u.replace('-','_')],EX.experimentalSpatialContext))) for u in ORIGINAL),
   'elapsed_seconds':round(time.time()-start,2)
  }
  pd.DataFrame([checks]).to_csv(OUT/'extension_validation.csv',index=False)
  cq={
   'CQ1_observation_count':graph_obs,
   'CQ2_observation_point_links':sum(1 for _ in g.subject_objects(EX.observedBySemanticPoint)),
   'CQ3_point_to_device_links':sum(1 for _ in g.subject_objects(EX.representsMeasurementFrom)),
   'CQ4_native_device_uuid_count':sum(1 for _ in g.subject_objects(EX.operationalUUID)),
   'CQ5_experimental_mappings_original':sum(1 for _ in g.subjects(RDF.type,EX.SemanticEnrichmentMapping)),
  }
  pd.DataFrame([cq]).to_csv(OUT/'extension_cq.csv',index=False)
  assert baseline==272582 and baseline_observations==34057
  assert graph_obs==79386 and len(devices)==7 and len(pts)==21
  assert checks['new_devices_with_spatial_mapping']==0 and checks['original_devices_with_spatial_mapping']==3
  assert checks['observations_missing_result']==0 and checks['observations_missing_point']==0
  print('Checks:',checks,flush=True)
  print('CQ:',cq,flush=True)
  (OUT/'E6_manifest.json').write_text(json.dumps({'reference_graph':str(ref),'reference_triples':baseline,'reference_observations':baseline_observations,'new_devices':NEW,'all_devices':ALL,'extended_triples':len(g),'extended_observations':graph_obs,'data_window_utc':'2025-03-01 inclusive to 2025-03-31 exclusive','note':'No verified UUID-to-IFC locations inferred for added devices.'},indent=2),encoding='utf-8')

if __name__=='__main__':
 try: build()
 except Exception as e:
  import traceback
  (OUT/'E6_error.log').write_text(traceback.format_exc(),encoding='utf-8')
  raise
