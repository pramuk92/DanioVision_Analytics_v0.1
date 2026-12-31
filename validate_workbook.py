"""Local validation: python validate_workbook.py path/to/recording.xlsx"""
import argparse, time
from modules.data_loader import load_xlsx
from modules.design import assignment_table
from modules.preprocessing import analyze,qc
import numpy as np
p=argparse.ArgumentParser(); p.add_argument('workbook'); args=p.parse_args()
t=time.monotonic()
d,metrics=load_xlsx(args.workbook)
print(f'{len(d):,} rows, {d.recording.nunique()} recordings, {d.animal.nunique()} wells, {len(metrics)} metrics; {time.monotonic()-t:.1f} seconds')
print('Native interval durations (seconds):', sorted((d.end-d.start).unique()))
print('Final DataFrame deep memory MB:',round(d.memory_usage(deep=True).sum()/1e6,1))
a=assignment_table(d)
r=a.recording.iloc[0]
a=a[a.recording==r].copy(); a['group']='Validation only'
sub=d[d.recording==r]; dur=(sub.end-sub.start).unique()
if len(dur)==1:
    for metric,definition in metrics.items():
        if definition['rule']!='sum': continue
        ts,whole,_=analyze(sub,a,metric,'sum',sub.start.min(),sub.end.max(),dur[0],[])
        print('Complete endpoints:',whole.value.count(),'QC rows:',len(qc(sub,metric)),
              'sum agrees:', bool(np.isclose(whole.value.sum(),sub[metric].sum())) if whole.value.notna().all() else 'not tested (incomplete coverage)')
        break
