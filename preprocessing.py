import numpy as np
import pandas as pd

def validate_phases(phases):
    p=sorted(phases,key=lambda x:x[0])
    for i,(a,b,name) in enumerate(p):
        if a<0 or b<=a or name not in ('Light','Dark') or (i and a<p[i-1][1]): raise ValueError('Phases must be nonoverlapping positive intervals labelled Light/Dark.')
    return p

def window(df,start,end):
    if end<=start: raise ValueError('End must be after start.')
    # Never fractionally allocate an already summarized interval.
    crossing=(df.start<end)&(df.end>start)&~((df.start>=start)&(df.end<=end))
    if crossing.any(): raise ValueError('A window boundary cuts through a native interval. Choose aligned boundaries.')
    return df[(df.start>=start)&(df.end<=end)].copy()

def aggregate(df,metric,rule,keys,expected_seconds,min_coverage=1.0,rate_mode=False):
    """One row per animal/window; observed and usable coverage are separate."""
    d=df[keys+['start','end',metric]].copy()
    imputed=df['__imputed'].astype(bool) if '__imputed' in df else pd.Series(False,index=df.index)
    d['duration']=d.end-d.start
    valid=d[metric].notna()
    d['covered']=d.duration.where(valid,0)
    d['observed']=d.duration.where(valid&~imputed,0)
    d['weighted']=d[metric]*d.duration
    g=d.groupby(keys,sort=False,observed=True,dropna=False)
    out=g.covered.sum().rename('coverage_seconds').to_frame()
    out['observed_seconds']=g['observed'].sum()
    out['expected_seconds']=float(expected_seconds)
    out['observed_fraction']=out.observed_seconds/expected_seconds
    if rule=='sum': value=g[metric].sum(min_count=1)
    elif rule=='min': value=g[metric].min()
    elif rule=='max': value=g[metric].max()
    elif rule=='weighted_mean': value=g.weighted.sum(min_count=1)/out.coverage_seconds.replace(0,np.nan)
    else: raise ValueError('Unsupported metric aggregation')
    if rule=='sum' and rate_mode: value=value/out.coverage_seconds.replace(0,np.nan)*60
    # Totals and extrema cannot be compared at unequal coverage. Rate/mean may use partial data.
    required=1.0 if rule in ('min','max') or (rule=='sum' and not rate_mode) else min_coverage
    out['value']=value.where((out.observed_fraction>=required-1e-9)&(out.coverage_seconds>0))
    return out.reset_index()

KEYS=['animal','recording','well','group','batch']
def analyze(df,assign,metric,rule,start,end,bin_seconds,phases,min_coverage=1.0,rate_mode=False):
    if not 0<min_coverage<=1: raise ValueError("Coverage fraction must be between 0 and 1.")
    d=df.merge(assign[['animal','group','batch','excluded']],on='animal',validate='many_to_one')
    d=d[(~d.excluded)&d.group.ne('')].copy()
    if d.empty: raise ValueError('Assign at least one nonexcluded well.')
    d=window(d,start,end)
    if d.empty: raise ValueError('No data in selected window.')
    if bin_seconds<=0 or (end-start)%bin_seconds: raise ValueError('Window length must be a multiple of bin size.')
    d['bin']=((d.start-start)//bin_seconds)*bin_seconds+start
    if (d.end>d.bin+bin_seconds).any(): raise ValueError('Bin boundary cuts a native interval. Use aligned or larger bins.')
    ts=aggregate(d,metric,rule,KEYS+['bin'],bin_seconds,min_coverage,rate_mode)
    whole=aggregate(d,metric,rule,KEYS,end-start,min_coverage,rate_mode)
    phase_rows=[]
    for label in ['Light','Dark']:
        spans=[(max(a,start),min(b,end)) for a,b,n in validate_phases(phases) if n==label and min(b,end)>max(a,start)]
        if spans:
            subset=pd.concat([window(d,a,b) for a,b in spans])
            agg=aggregate(subset,metric,rule,KEYS,sum(b-a for a,b in spans),min_coverage,rate_mode)
            agg['phase']=label
            phase_rows.append(agg)
    phase=pd.concat(phase_rows,ignore_index=True) if phase_rows else pd.DataFrame(columns=KEYS+['coverage_seconds','value','phase'])
    return ts,whole,phase

def qc(df,metric):
    d=df.assign(duration=df.end-df.start,missing=df[metric].isna())
    x=d.groupby(['recording','well','animal'],sort=False,observed=True).agg(intervals=('start','size'),first=('start','min'),last=('end','max'),observed_seconds=('duration','sum'),missing_values=('missing','sum'),zero_values=(metric,lambda s:s.eq(0).sum())).reset_index()
    x['gap_seconds']=x['last']-x['first']-x.observed_seconds
    return x
