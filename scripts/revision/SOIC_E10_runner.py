#!/usr/bin/env python3
"""SOIC E10 — TalTech temporal audit on 7 devices / 21 raw source series.

Source CSV files, not previously interpolated data, are the source of truth.
The E6 graph remains unchanged. Operations are deterministic under SEED.
"""
from __future__ import annotations
import argparse, hashlib, json, platform, sys, time, zipfile, traceback
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd

UUIDS = [
 '99ca72a1-36de-4e79-b65d-16cdec7e42fb',
 'c6f4d193-bab8-438a-8706-d2f60e0ef81b',
 'd2948a1d-b2a0-435b-a9f6-abe67df61b70',
 'd9a2275e-351a-4095-9e35-7cae87c0112f',
 'f4a76a84-7b19-4f32-a681-3eabdaeaaabe',
 'f5c3c0e6-cf08-439f-8d31-fc739c100455',
 'fa54ef81-7df5-41e7-a5e8-5d97a69dc151',
]
VARIABLES = ('TEMPERATURESENSOR','HUMIDITYSENSOR','CO2SENSOR')
START=pd.Timestamp('2025-03-01T00:00:00Z')
END=pd.Timestamp('2025-03-31T00:00:00Z')
FREQ='15min'
GRID=pd.date_range(START,END,freq=FREQ,inclusive='left')
GRID_N=len(GRID)
SEED=20261117
JITTER=(0,30,60,120,300)
MISSING_P=(0,1,5,10,20)
DRIFT=(0,30,60,120,300,900,1200)
BURST_SLOTS=(4,16,48)


def file_sha256(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for block in iter(lambda:f.read(1024*1024), b''):h.update(block)
 return h.hexdigest()


def read_sources(root,output):
 rows=[]; src=[]; problems=[]
 for uuid in UUIDS:
  for variable in VARIABLES:
   f=root/'taltech_extracted'/f'{uuid}_{variable}.csv'
   if not f.is_file():
    problems.append(str(f));continue
   df=pd.read_csv(f,low_memory=False)
   names={str(c).strip().lower():c for c in df.columns}
   required=('timestamp','value','unit')
   if any(k not in names for k in required):
    raise ValueError(f'Colonnes requises {required} absentes dans {f}. Colonnes: {list(df.columns)}')
   ts=pd.to_datetime(df[names['timestamp']], utc=True,errors='coerce')
   window=ts.ge(START)&ts.lt(END)
   selected=df.loc[window].copy()
   st=ts.loc[window]
   nums=pd.to_numeric(selected[names['value']],errors='coerce')
   if nums.isna().any() or not np.isfinite(nums.to_numpy(dtype='float64')).all():
    raise ValueError(f'Valeurs non numériques/non finies: {f}')
   if selected[names['unit']].isna().any():raise ValueError(f'Unités manquantes: {f}')
   unique_units=sorted(selected[names['unit']].astype(str).str.strip().unique().tolist())
   if len(unique_units)!=1:raise ValueError(f'Unités multiples/inconnues: {f}: {unique_units}')
   if 'device_id' in names:
    ids=selected[names['device_id']].dropna().astype(str).unique().tolist()
    if ids and len(ids)==1 and ids[0]!=uuid:
     # Some source schemas store a non-UUID device code; keep as warning not fabricated match.
     print(f'AVERTISSEMENT: device_id source diffère du nom de fichier pour {uuid}: {ids[0]}',flush=True)
   if 'meas_type' in names:
    kinds=selected[names['meas_type']].dropna().astype(str).str.upper().unique().tolist()
    if kinds and any(k != variable for k in kinds):
     raise ValueError(f'meas_type incohérent dans {f}: {kinds}')
   frame=pd.DataFrame({'uuid':uuid,'variable':variable,'timestamp':st.to_numpy(),
                       'value':nums.to_numpy(dtype='float64'), 'unit':unique_units[0]})
   # pd.to_datetime(...,utc=True) ensures UTC aware also when concatenated
   frame['timestamp']=pd.to_datetime(frame['timestamp'],utc=True)
   rows.append(frame)
   src.append(dict(uuid=uuid,variable=variable,original_csv_rows=len(df),raw_selected_rows=len(selected),
                   excluded_outside_window=int((ts.notna()&~window).sum()),invalid_timestamp_rows=int(ts.isna().sum()),
                   unit=unique_units[0],source_path=str(f),source_bytes=f.stat().st_size,sha256=file_sha256(f)))
 if problems:raise FileNotFoundError('CSV TalTech absents :\n'+'\n'.join(problems))
 raw=pd.concat(rows,ignore_index=True)
 if len(raw)!=79386:
  raise ValueError(f'Le nombre brut (79 386) diffère de E6 : {len(raw)}. Arrêt pour éviter une comparaison trompeuse.')
 if raw.groupby(['uuid','variable']).ngroups != 21:raise ValueError('21 séries non trouvées')
 pd.DataFrame(src).to_csv(output/'E10_source_inventory.csv',index=False)
 return raw,src


def aggregate(raw):
 # Only values with timestamps within month; time-bin by UTC floor as in earlier 3-device pipeline.
 d=raw.copy()
 d=d[d['timestamp'].ge(START)&d['timestamp'].lt(END)].copy()
 d['slot']=d['timestamp'].dt.floor(FREQ)
 grouped=d.groupby(['uuid','variable','slot'],sort=True,observed=True)['value'].agg(['mean','size']).reset_index()
 grouped.columns=['uuid','variable','slot','value','n_raw']
 return grouped


def per_series(raw,agg):
 rows=[]
 raw_groups=raw.groupby(['uuid','variable'],sort=True)
 agg_groups=agg.groupby(['uuid','variable'],sort=True)
 for key,part in raw_groups:
  sub=agg_groups.get_group(key) if key in agg_groups.groups else agg.iloc[:0]
  count_slots=len(sub)
  coll=int((sub['n_raw']-1).clip(lower=0).sum())
  raw_duplicated=int(part['timestamp'].duplicated(keep='first').sum())
  deltas=part.sort_values('timestamp')['timestamp'].diff().dt.total_seconds().dropna()
  rows.append(dict(uuid=key[0],variable=key[1],raw_observations=len(part),observed_15min_slots=count_slots,
      expected_15min_slots=GRID_N,missing_slots=GRID_N-count_slots,completeness_pct=round(count_slots/GRID_N*100,7),
      within_slot_additional_readings=coll,slots_with_multiple_readings=int(sub['n_raw'].gt(1).sum()),
      exact_timestamp_duplicate_rows=raw_duplicated,median_raw_interval_sec=float(deltas.median()) if len(deltas) else None,
      max_raw_interval_sec=float(deltas.max()) if len(deltas) else None))
 return pd.DataFrame(rows)


def complete_grid(agg):
 idx=pd.MultiIndex.from_product([UUIDS,VARIABLES,GRID],names=['uuid','variable','slot'])
 t=agg.set_index(['uuid','variable','slot'])['value'].reindex(idx)
 return t


def interpolate_series(grid_series):
 # Time interpolation interior only, no edge extrapolation or modification of observed values.
 filled=grid_series.groupby(level=['uuid','variable'],group_keys=False).transform(
     lambda s: s.droplevel(['uuid','variable']).interpolate(method='time',limit_area='inside').to_numpy())
 changed=grid_series.isna()&filled.notna()
 if not np.allclose(grid_series.dropna().to_numpy(),filled.loc[grid_series.notna()].to_numpy(),equal_nan=True):
  raise AssertionError('Une valeur observée a été modifiée par interpolation')
 return filled,changed


def jitter_replicates(raw):
 rows=[]
 # Reproducible independent jitters; timestamps only, keep original values.
 for j in JITTER:
  for rep in range(3):
   rng=np.random.default_rng(SEED+100*j+rep)
   if j:
    offsets=rng.integers(-j,j+1,size=len(raw),endpoint=False).astype('int64')
    moved=raw.assign(timestamp=raw['timestamp']+pd.to_timedelta(offsets,unit='s'))
   else: moved=raw
   a=aggregate(moved)
   out_count=int((~(moved['timestamp'].ge(START)&moved['timestamp'].lt(END))).sum())
   # Each series is expected 2880; actual can lose slots due jitter.
   per=a.groupby(['uuid','variable']).size()
   covered=int(per.sum())
   rows.append(dict(scenario='uniform_timestamp_jitter',parameter_seconds=j,replicate=rep,
                    raw_rows_outside_window=out_count,observed_series_slots=covered,
                    completeness_pct=round(covered/(GRID_N*21)*100,7),
                    missing_series_slots=GRID_N*21-covered,
                    within_slot_additional_readings=int(a['n_raw'].sub(1).clip(lower=0).sum())))
 return rows


def random_missingness(agg):
 rows=[]
 # Slot-level, not raw-level missingness; removes exactly round(p% of existing aggregated slots).
 n=len(agg)
 for p in MISSING_P:
  for rep in range(3):
   rng=np.random.default_rng(SEED+1000+p*17+rep)
   k=round(n*p/100)
   keep=np.ones(n,dtype=bool)
   if k:keep[rng.choice(n,size=k,replace=False)]=False
   kept=int(keep.sum())
   rows.append(dict(scenario='random_aggregated_slot_deletion',parameter_percent=p,replicate=rep,
                    removed_existing_slots=int(k),observed_series_slots=kept,missing_series_slots=GRID_N*21-kept,
                    completeness_pct=round(kept/(GRID_N*21)*100,7)))
 return rows


def burst_missingness(agg):
 rows=[]
 # Same 15min calendar window deleted for all series, reflecting common-mode outage.
 for slots in BURST_SLOTS:
  for rep in range(3):
   rng=np.random.default_rng(SEED+slots*11+rep)
   start_idx=int(rng.integers(0,GRID_N-slots+1))
   lo=GRID[start_idx];hi=lo+pd.Timedelta(minutes=15*slots)
   rm=agg['slot'].ge(lo)&agg['slot'].lt(hi)
   kept=int((~rm).sum())
   rows.append(dict(scenario='shared_burst_missingness',burst_slots=slots,replicate=rep,
                    window_start_utc=lo.isoformat(),window_end_utc_exclusive=hi.isoformat(),
                    removed_existing_slots=int(rm.sum()),observed_series_slots=kept,
                    missing_series_slots=GRID_N*21-kept,completeness_pct=round(kept/(GRID_N*21)*100,7)))
 return rows


def clock_drift(raw,baseline_agg):
 rows=[]
 baseline=baseline_agg[['uuid','variable','slot','value']].rename(columns={'value':'baseline_value'})
 for shift in DRIFT:
  moved=raw.assign(timestamp=raw['timestamp']+pd.to_timedelta(shift,unit='s'))
  a=aggregate(moved)
  joined=a.merge(baseline,on=['uuid','variable','slot'],how='inner')
  same_values=int(np.isclose(joined['value'].to_numpy(),joined['baseline_value'].to_numpy(),rtol=1e-9,atol=1e-12).sum())
  rows.append(dict(scenario='clock_offset_all_timestamps',offset_seconds=shift,
      raw_rows_outside_window=int((~moved['timestamp'].ge(START)&~moved['timestamp'].lt(END)).sum()) if False else
       int((~(moved['timestamp'].ge(START)&moved['timestamp'].lt(END))).sum()),
      observed_series_slots=len(a),missing_series_slots=GRID_N*21-len(a),
      completeness_pct=round(len(a)/(GRID_N*21)*100,7),
      baseline_slots_matched=int(len(joined)),baseline_slot_values_unchanged=same_values,
      baseline_slot_values_changed=int(len(joined)-same_values)))
 return rows


def main(root,out=None):
 t0=time.perf_counter();root=Path(root).expanduser().resolve()
 out=Path(out).expanduser().resolve() if out else root/'SOIC_E10_temporal_results'
 out.mkdir(parents=True,exist_ok=True)
 print('ROOT:',root,flush=True)
 print('OUTPUT:',out,flush=True)
 print('Lecture CSV sources (21 séries)...',flush=True)
 raw,source_rows=read_sources(root,out)
 print('Observations CSV:',len(raw),flush=True)
 agg=aggregate(raw)
 summary=per_series(raw,agg)
 summary.to_csv(out/'E10_series_quality.csv',index=False)
 print('Créneaux remplis:',len(agg),' / ',GRID_N*21,flush=True)
 agg.to_csv(out/'E10_aggregated_raw_15min.csv',index=False)
 grid=complete_grid(agg)
 missing_before=int(grid.isna().sum())
 filled,interpolated=interpolate_series(grid)
 changes=grid[interpolated].reset_index()
 changes['interpolated_value']=filled[interpolated].to_numpy()
 changes=changes.drop(columns=['value']) if 'value' in changes else changes
 changes.to_csv(out/'E10_interpolation_log.csv',index=False)
 filled.rename('value').reset_index().to_csv(out/'E10_21series_15min_interpolated.csv',index=False)
 print('Missing before interpolation:',missing_before,'interpolated:',int(interpolated.sum()),flush=True)
 print('Test timestamp jitter...',flush=True)
 pd.DataFrame(jitter_replicates(raw)).to_csv(out/'E10_jitter.csv',index=False)
 print('Test random missingness...',flush=True)
 pd.DataFrame(random_missingness(agg)).to_csv(out/'E10_missingness.csv',index=False)
 print('Test burst outages...',flush=True)
 pd.DataFrame(burst_missingness(agg)).to_csv(out/'E10_burst.csv',index=False)
 print('Test clock offsets...',flush=True)
 pd.DataFrame(clock_drift(raw,agg)).to_csv(out/'E10_clock_drift.csv',index=False)
 checks={
  'raw_observations_match_E6_79386':len(raw)==79386,
  'exactly_7_devices':summary['uuid'].nunique()==7,
  'exactly_21_series':len(summary)==21,
  'expected_2880_slots_per_series':bool(summary['expected_15min_slots'].eq(2880).all()),
  'series_raw_totals_equal_raw_count':int(summary['raw_observations'].sum())==len(raw),
  'aggregated_slots_account_for_raw_readings':int(summary['within_slot_additional_readings'].sum())+len(agg)==len(raw),
  'no_missing_after_interior_interpolation':bool(filled.notna().all()),
  'existing_values_unchanged':bool(np.allclose(grid.dropna().to_numpy(),filled.loc[grid.notna()].to_numpy())),
 }
 pd.DataFrame([{'check':k,'passed':v} for k,v in checks.items()]).to_csv(out/'E10_checks.csv',index=False)
 manifest={
  'experiment':'SOIC_E10_TalTech_7_devices_temporal_quality',
  'generated_utc':datetime.now(timezone.utc).isoformat(),
  'python':sys.version,'pandas':pd.__version__,'numpy':np.__version__,'platform':platform.platform(),
  'data_origin':'21 original CSV source files, not interpolated results',
  'window_start_utc_inclusive':START.isoformat(),'window_end_utc_exclusive':END.isoformat(),
  'synchronization':'UTC timestamps floored to 15min; arithmetic mean for multiple raw readings per slot',
  'grid_slots_per_series':GRID_N,'devices':len(UUIDS),'variables':len(VARIABLES),
  'original_raw_observations':len(raw),'aggregated_occupied_series_slots':len(agg),
  'expected_series_slots':GRID_N*21,'missing_series_slots_before_interpolation':missing_before,
  'additional_readings_in_occupied_slots':int(summary['within_slot_additional_readings'].sum()),
  'interpolated_series_slots':int(interpolated.sum()),
  'interpolation_method':'interior-only time-linear interpolation, no extrapolation',
  'seed':SEED,'jitter_seconds':JITTER,'missing_percent':MISSING_P,'clock_drift_seconds':DRIFT,
  'burst_outage_slots':BURST_SLOTS,'replications':3,
  'perturbation_design':{'jitter':'Independent uniform integer second offsets on raw timestamps; floor to 15min; clip window',
       'missingness':'Random deletion of aggregated observed slots, not raw readings',
       'burst':'Common-mode deletion of consecutive 15min slots across all 21 series',
       'clock_drift':'Common positive offset on all raw timestamps, re-bin to original UTC grid'},
  'checks':checks,'duration_seconds':round(time.perf_counter()-t0,3),
  'scientific_limitations':['Clock drift and jitter are controlled perturbations, not measured sensor clock error',
    'No native UUID-to-IFC location mapping inferred','Missing values are interpolated only in derived output, never in raw source'],
 }
 (out/'E10_manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
 # Share reports only, omit big datasets by default. Entire generated files remain locally in output folder.
 selected=['E10_source_inventory.csv','E10_series_quality.csv','E10_interpolation_log.csv',
  'E10_jitter.csv','E10_missingness.csv','E10_burst.csv','E10_clock_drift.csv','E10_checks.csv','E10_manifest.json']
 bundle=root/'SOIC_E10_results_to_share.zip'
 with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED) as z:
  for name in selected:z.write(out/name,arcname=name)
 print('Contrôles:',checks,flush=True)
 print('Archive créée:',bundle,flush=True)
 return manifest

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('root',nargs='?',default=str(Path(__import__("os").environ["EDT_WORKSPACE"]).expanduser().resolve()))
 p.add_argument('--output',default=None)
 args=p.parse_args()
 target=Path(args.output).expanduser().resolve() if args.output else Path(args.root).expanduser().resolve()/'SOIC_E10_temporal_results'
 target.mkdir(parents=True,exist_ok=True)
 try:main(args.root,args.output)
 except Exception:
  (target/'E10_error.log').write_text(traceback.format_exc(),encoding='utf-8')
  traceback.print_exc();sys.exit(1)
