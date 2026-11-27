#!/usr/bin/env python3
"""Validation SHACL E7: independent process; preserve source graph."""
import argparse, json, platform, time, sys, traceback, resource
from pathlib import Path
from rdflib import Graph, RDF, Namespace
from pyshacl import validate

SOSA=Namespace('http://www.w3.org/ns/sosa/')
EX=Namespace('https://example.org/taltech-edt/')
SH=Namespace('http://www.w3.org/ns/shacl#')

def main():
 p=argparse.ArgumentParser();p.add_argument('--graph',required=True);p.add_argument('--shapes',required=True);p.add_argument('--out',required=True);p.add_argument('--label',required=True); a=p.parse_args()
 out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
 status={'label':a.label,'status':'started','graph':str(Path(a.graph).resolve()),'shapes':str(Path(a.shapes).resolve()),'python':sys.version,'platform':platform.platform()}
 start=time.perf_counter()
 try:
  g=Graph();g.parse(a.graph,format='nt');status['triples']=len(g);status['observations']=len(set(g.subjects(RDF.type,SOSA.Observation)))
  status['devices']=len(set(g.subjects(RDF.type,EX.OperationalMonitoringDevice)))
  status['points']=len(set(g.subjects(EX.representsMeasurementFrom,None)))
  sg=Graph();sg.parse(a.shapes,format='turtle')
  status['shapes_triples']=len(sg)
  t=time.perf_counter(); conform,report,txt=validate(data_graph=g,shacl_graph=sg,inference='none',abort_on_first=False,advanced=False)
  status.update(status='completed',conforms=bool(conform),validation_seconds=round(time.perf_counter()-t,3))
  rows=[]
  for res in report.subjects(RDF.type,SH.ValidationResult):
   rows.append({'focus':str(next(iter(report.objects(res,SH.focusNode)),'')), 'path':str(next(iter(report.objects(res,SH.resultPath)),'')), 'message':' | '.join(map(str,report.objects(res,SH.resultMessage))), 'component':str(next(iter(report.objects(res,SH.sourceConstraintComponent)),''))})
  status['violations']=len(rows)
  (out/f'{a.label}_report.txt').write_text(str(txt),encoding='utf8')
  import csv
  with (out/f'{a.label}_violations.csv').open('w',newline='',encoding='utf8') as f:
   writer=csv.DictWriter(f,fieldnames=['focus','path','message','component']);writer.writeheader();writer.writerows(rows)
 except BaseException as e:
  status.update(status='error',error=repr(e),traceback=traceback.format_exc())
 finally:
  status['elapsed_seconds']=round(time.perf_counter()-start,3)
  status['peak_rss_kb_linux']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
  (out/f'{a.label}_status.json').write_text(json.dumps(status,indent=2,ensure_ascii=False),encoding='utf8')
  print(json.dumps(status,indent=2,ensure_ascii=False),flush=True)
 if status['status']!='completed':sys.exit(2)
if __name__=='__main__':main()
