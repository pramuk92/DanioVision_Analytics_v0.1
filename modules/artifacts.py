"""Genotype-blind QC on native interval summaries; no raw value is overwritten."""
import json
import warnings
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

def sample_key(animal,start,end):
    return json.dumps([str(animal),float(start),float(end)],separators=(',',':'))

def segments(g,phases):
    """Contiguous runs bounded by every light/dark schedule boundary, even repeats."""
    a=g.start.to_numpy(float); b=g.end.to_numpy(float)
    bounds=np.array(sorted({v for start,end,_ in phases for v in (start,end)}))
    zone=np.searchsorted(bounds,a,side='right')
    crossing=np.searchsorted(bounds,b,side='left')!=zone
    split=np.r_[True,(~np.isclose(a[1:],b[:-1]))|(zone[1:]!=zone[:-1])|crossing[1:]|crossing[:-1]]
    return np.split(np.arange(len(g)),np.flatnonzero(split)[1:]),crossing

def detect(df,metric,rule,phases,settings):
    """Hard high-value threshold or robust local outlier flag; no group columns read.
    Sum metrics are screened in units/minute, other metrics in native units.
    """
    d=df[['animal','recording','well','start','end',metric]].copy()
    d=d.sort_values(['animal','start','end']).reset_index(drop=True)
    d['raw_value']=d[metric]
    d['screen_value']=d[metric]*60/(d.end-d.start) if rule=='sum' else d[metric]
    screen=d.screen_value.to_numpy(float)
    threshold=float(settings.get('threshold',0))
    hard=(d.screen_value>threshold).to_numpy() if threshold>0 else np.zeros(len(d),bool)
    robust=np.zeros(len(d),bool); local=np.full(len(d),np.nan); deviation=np.full(len(d),np.nan)
    if settings.get('mad_enabled',False):
        radius=int(settings.get('radius',5)); z=float(settings.get('z',8)); delta=float(settings.get('delta',0))
        if radius<2 or z<=0 or delta<=0: raise ValueError('MAD requires radius >=2, positive z and positive minimum deviation.')
        for _,g in d.groupby('animal',observed=True,sort=False):
            segs,cross=segments(g,phases)
            for ids in segs:
                if len(ids)<5 or cross[ids].any(): continue
                idx=g.index.to_numpy()[ids]
                vals=screen[idx].copy()
                vals[hard[idx]]=np.nan
                a=np.pad(vals,(radius,radius),constant_values=np.nan)
                ref=sliding_window_view(a,2*radius+1).copy(); ref[:,radius]=np.nan
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore',RuntimeWarning)
                    med=np.nanmedian(ref,axis=1)
                    mad=np.nanmedian(np.abs(ref-med[:,None]),axis=1)
                valid=(np.isfinite(ref[:,:radius]).sum(1)>=1)&(np.isfinite(ref[:,radius+1:]).sum(1)>=1)&(np.isfinite(ref).sum(1)>=4)
                diff=screen[idx]-med
                robust[idx]=valid&np.isfinite(diff)&(diff>np.maximum(z*1.4826*mad,delta))
                local[idx]=med; deviation[idx]=diff
    flag=hard|robust
    out=d.loc[flag,['animal','recording','well','start','end','raw_value','screen_value']].copy()
    out['hard_limit']=hard[flag]; out['local_spike']=robust[flag]; out['local_median']=local[flag]; out['above_median']=deviation[flag]
    out['sample_id']=[sample_key(a,s,e) for a,s,e in zip(out.animal,out.start,out.end)]
    return out.reset_index(drop=True)

def correct(df,metric,rule,phases,settings,flags,decisions):
    """Apply explicitly confirmed edits or opted-in hard-limit removal.
    Interpolation only between observed, unflagged neighboring intervals of equal duration
    inside one continuous phase segment. Unfillable requests become missing.
    """
    d=df.copy()
    d=d.sort_values(['animal','start','end']).reset_index(drop=True)
    d['__imputed']=False
    flagged=flags.set_index('sample_id').to_dict('index')
    audit=[]; request=np.zeros(len(d),bool); invalid=np.zeros(len(d),bool); flagged_idx=np.zeros(len(d),bool)
    originals=d[metric].to_numpy(float).copy()
    # IDs created only for wells with candidates or manual edits to limit overhead.
    possible_animals={json.loads(k)[0] for k in set(flagged)|set(decisions)}
    candidates=d[d.animal.astype(str).isin(possible_animals)]
    for i,r in candidates[['animal','recording','well','start','end']].iterrows():
        k=sample_key(r.animal,r.start,r.end)
        f=flagged.get(k)
        if f is None and k not in decisions: continue
        flagged_idx[i]=f is not None
        decision=decisions.get(k)
        if decision is None: decision='Exclude' if f and f['hard_limit'] and settings.get('auto_hard',False) else 'Keep'
        if decision not in ('Keep','Exclude','Interpolate'): raise ValueError('Unknown artifact action')
        if decision=='Keep' and f is None: continue
        invalid[i]=decision!='Keep'; request[i]=decision=='Interpolate'
        audit.append(dict(sample_id=k,recording=str(r.recording),well=str(r.well),animal=str(r.animal),start=r.start,end=r.end,raw_value=originals[i],hard_limit=bool(f and f['hard_limit']),local_spike=bool(f and f['local_spike']),decision=decision,source='Manual' if k in decisions else ('Automatic hard limit' if invalid[i] else 'Flag only'),row_index=i))
    d.loc[invalid,metric]=np.nan
    max_gap=int(settings.get('max_gap',1))
    if request.any():
        duration_all=(d.end-d.start).to_numpy(); mid=(d.start+d.end).to_numpy()/2
        for _,g in d.groupby('animal',observed=True,sort=False):
            if not request[g.index].any(): continue
            segs,cross=segments(g,phases)
            for seg in segs:
                idx=g.index.to_numpy()[seg]
                if cross[seg].any(): continue
                wanted=request[idx]
                for run in np.split(np.flatnonzero(wanted),np.flatnonzero(np.diff(np.flatnonzero(wanted))>1)+1):
                    if not len(run) or len(run)>max_gap or run[0]==0 or run[-1]==len(idx)-1: continue
                    left=idx[run[0]-1]; right=idx[run[-1]+1]; target=idx[run]
                    if invalid[left] or invalid[right] or flagged_idx[left] or flagged_idx[right]: continue
                    if not np.isfinite(originals[[left,right]]).all(): continue
                    duration=duration_all[np.r_[left,target,right]]
                    if not np.allclose(duration,duration[0]): continue
                    estimated=np.interp(mid[target],mid[[left,right]],originals[[left,right]])
                    d.loc[target,metric]=estimated; d.loc[target,'__imputed']=True
    columns=['sample_id','recording','well','animal','start','end','raw_value','hard_limit','local_spike','decision','source','row_index']
    audit=pd.DataFrame(audit,columns=columns)
    if len(audit):
        audit['corrected_value']=d.loc[audit.row_index,metric].to_numpy()
        audit['actual_action']=np.where(audit.decision.eq('Keep'),'Retained',np.where(d.loc[audit.row_index,'__imputed'].to_numpy(),'Interpolated','Missing'))
    else:
        audit['corrected_value']=pd.Series(dtype=float); audit['actual_action']=pd.Series(dtype=str)
    return d,audit.drop(columns='row_index')
