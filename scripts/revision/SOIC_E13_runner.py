#!/usr/bin/env python3
"""SOIC E13 -- separate-process RDF scaling experiment. No source files modified.
Modes: build, bench. Use notebook supplied for orchestration.
"""
import argparse, csv, hashlib, json, os, re, resource, sys, time, traceback
from pathlib import Path

RDFTYPE = '<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>'
SOSAOBS = '<http://www.w3.org/ns/sosa/Observation>'
OBS_PREFIX = b'<https://example.org/taltech-edt/Observation_'
SUB_RE = re.compile(rb'^(<[^>]+>) (?:<[^>]+>) ')

def safe_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')

def build_synthetic(source, target, desired, manifest):
    """Streaming N-Triples copying: existing triples retained; clone observation subjects only.
    Replication is synthetic and shares the original 21 Brick points and seven devices.
    New observation URI suffix ensures unique subjects. Repeats values/timestamps.
    """
    start=time.perf_counter(); source=Path(source); target=Path(target)
    if target.resolve()==source.resolve(): raise ValueError('Source and target must differ')
    if not source.is_file(): raise FileNotFoundError(source)
    original_lines=0; obs_counts={}
    with source.open('rb') as f:
        for line in f:
            if not line.strip(): continue
            original_lines+=1
            if line.startswith(OBS_PREFIX):
                match=SUB_RE.match(line)
                if match: obs_counts[match.group(1)]=obs_counts.get(match.group(1),0)+1
    if original_lines>=desired:raise ValueError(f'Graph already has {original_lines} lines; target {desired}')
    # Deterministic allocation, clone whole observation bundles, not partial observations.
    ordered=sorted(obs_counts)
    if not ordered:raise RuntimeError('No observation subjects identified')
    selections={}; remaining=desired-original_lines
    for clone_i in range(1, 20):
        for subj in ordered:
            size=obs_counts[subj]
            if remaining < size: break
            selections.setdefault(subj,[]).append(clone_i)
            remaining-=size
        if remaining<min(obs_counts.values()):break
    tmp=target.with_suffix('.tmp'); new_lines=0
    try:
        with source.open('rb') as src, tmp.open('wb') as out:
            for line in src:
                out.write(line)
                match=SUB_RE.match(line)
                if not match:continue
                sub=match.group(1)
                if sub not in selections:continue
                for clone_i in selections[sub]:
                    cloned=sub[:-1]+f'__E13rep{clone_i}>'.encode('ascii')
                    out.write(cloned+line[len(sub):]);new_lines+=1
        tmp.replace(target)
    except BaseException:
        tmp.unlink(missing_ok=True);raise
    data={'kind':'synthetic_observation_replication','source':str(source),'target':str(target),
          'requested_triples':desired,'source_triples_as_nt_lines':original_lines,
          'synthetic_triples_added':new_lines,'actual_triples':original_lines+new_lines,
          'replicated_observation_subjects':sum(len(v) for v in selections.values()),
          'source_observation_subjects':len(obs_counts),'seconds':round(time.perf_counter()-start,3),
          'WARNING':'Repeated observations retain values and timestamps; synthetic volume only, no new real measurements.'}
    safe_json(manifest,data); print(json.dumps(data),flush=True)

def bench(source, case, out, shape, repeats, run_shacl):
    import rdflib
    from rdflib import RDF, Namespace
    start=time.perf_counter(); source=Path(source); out=Path(out)
    graph=rdflib.Graph();fmt='turtle' if source.suffix.lower()=='.ttl' else 'nt'
    graph.parse(str(source),format=fmt)
    load=time.perf_counter()-start
    EX=Namespace('https://example.org/taltech-edt/')
    SOSA=Namespace('http://www.w3.org/ns/sosa/')
    queries={
      'Q1_obs_count':'''PREFIX sosa:<http://www.w3.org/ns/sosa/> SELECT (COUNT(?o) AS ?n) WHERE {?o a sosa:Observation.}''',
      'Q2_co2_count':'''PREFIX sosa:<http://www.w3.org/ns/sosa/> PREFIX ex:<https://example.org/taltech-edt/> SELECT (COUNT(?o) AS ?n) WHERE {?o a sosa:Observation; sosa:observedProperty ex:CO2Concentration.}''',
      'Q3_obs_point_join':'''PREFIX sosa:<http://www.w3.org/ns/sosa/> PREFIX ex:<https://example.org/taltech-edt/> SELECT (COUNT(?o) AS ?n) WHERE {?o a sosa:Observation; ex:observedBySemanticPoint ?p. ?p ex:representsMeasurementFrom ?d.}''',
    }
    timings=[]; outcomes={}
    for name,q in queries.items():
        values=[]
        for j in range(repeats):
            t=time.perf_counter(); results=list(graph.query(q)); elapsed=time.perf_counter()-t
            val=int(results[0][0]);values.append(val)
            timings.append({'case':case,'query':name,'run':j+1,'seconds':round(elapsed,6),'result_count':val})
        if len(set(values))!=1:raise AssertionError(f'Non-repeatable {name}: {values}')
        outcomes[name]=values[0]
    conforms=None; violations=None; validation_time=None; error=None
    if run_shacl:
        import pyshacl
        shape_graph=rdflib.Graph().parse(str(shape),format='turtle')
        t=time.perf_counter()
        try:
            conforms, report_graph, report_text = pyshacl.validate(graph,shacl_graph=shape_graph,
                inference='none',abort_on_first=False,advanced=False)
            validation_time=time.perf_counter()-t
            SH=Namespace('http://www.w3.org/ns/shacl#')
            violations=sum(1 for _ in report_graph.subjects(RDF.type,SH.ValidationResult))
            (out.parent/f'{case}_shacl_report.txt').write_text(str(report_text)[:200000],encoding='utf-8')
        except Exception as e:
            error=repr(e);validation_time=time.perf_counter()-t
    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # ru_maxrss is KiB on Ubuntu Linux; convert to MiB
    report={'case':case,'graph_path':str(source),'loaded_triples':len(graph),
        'load_seconds':round(load,4),'peak_process_rss_mib':round(rss/1024,2),
        'python':sys.version.split()[0],'rdflib':rdflib.__version__,
        'shacl_v2_requested':bool(run_shacl),'shacl_conforms':conforms,
        'shacl_violation_count':violations,
        'shacl_seconds':round(validation_time,4) if validation_time is not None else None,
        'shacl_error':error,'counts':outcomes}
    safe_json(out,report)
    with (out.parent/f'{case}_query_runs.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['case','query','run','seconds','result_count']);w.writeheader();w.writerows(timings)
    print(json.dumps(report),flush=True)

def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='mode',required=True)
    b=sub.add_parser('build');b.add_argument('--source',required=True);b.add_argument('--target',required=True);b.add_argument('--triples',type=int,required=True);b.add_argument('--manifest',required=True)
    q=sub.add_parser('bench');q.add_argument('--source',required=True);q.add_argument('--case',required=True);q.add_argument('--out',required=True);q.add_argument('--shape',required=True);q.add_argument('--repeats',type=int,default=3);q.add_argument('--shacl',action='store_true')
    a=p.parse_args()
    if a.mode=='build':build_synthetic(a.source,a.target,a.triples,a.manifest)
    else:bench(a.source,a.case,a.out,a.shape,a.repeats,a.shacl)
if __name__=='__main__':
    try:main()
    except Exception:traceback.print_exc();sys.exit(1)
