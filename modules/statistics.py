"""Endpoint inference, with batch-level paired contrasts for replicated experiments."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy import stats

def holm(p):
    p=np.asarray(p,dtype=float); out=np.full(len(p),np.nan)
    valid=np.flatnonzero(np.isfinite(p)); idx=valid[np.argsort(p[valid])]
    if len(idx): out[idx]=np.minimum(1,np.maximum.accumulate(p[idx]*np.arange(len(idx),0,-1)))
    return out

def describe(d):
    return d.groupby('group',sort=False).value.agg(n='count',mean='mean',sd='std',median='median',sem='sem').reset_index()

def compare(d,method='Welch t',batch_mode=False):
    d=d.dropna(subset=['value']); rows=[]
    groups=list(d.group.unique())
    if batch_mode and d.batch.astype(str).str.strip().eq('').any(): raise ValueError('Assign independent batch IDs for all included animals.')
    for a,b in combinations(groups,2):
        x=d[d.group==a].value.to_numpy(); y=d[d.group==b].value.to_numpy()
        row={'group_a':a,'group_b':b,'n_a':len(x),'n_b':len(y),'independent_pairs':np.nan,'method':method,'difference_b_minus_a':np.nan,'ci_low':np.nan,'ci_high':np.nan,'effect':np.nan,'p':np.nan}
        if batch_mode:
            pair=d.groupby(['batch','group']).value.mean().unstack().reindex(columns=[a,b]).dropna()
            diff=(pair[b]-pair[a]).to_numpy(); n=len(diff)
            row.update(method='Paired batch mean t',independent_pairs=n)
            if n>=2:
                delta=np.mean(diff); se=stats.sem(diff)
                row['difference_b_minus_a']=delta
                if se>0:
                    q=stats.t.ppf(.975,n-1); row.update(ci_low=delta-q*se,ci_high=delta+q*se,effect=delta/np.std(diff,ddof=1),p=stats.ttest_1samp(diff,0).pvalue)
        elif len(x)>=2 and len(y)>=2:
            delta=np.mean(y)-np.mean(x); row['difference_b_minus_a']=delta
            if method=='Mann–Whitney U':
                u,p=stats.mannwhitneyu(y,x,alternative='two-sided'); row.update(effect=2*u/(len(x)*len(y))-1,p=p)
            else:
                vx,vy=np.var(x,ddof=1),np.var(y,ddof=1)
                v1,v2=vx/len(x),vy/len(y); se=np.sqrt(v1+v2)
                if se>0:
                    dof=(v1+v2)**2/(v1**2/(len(x)-1)+v2**2/(len(y)-1))
                    q=stats.t.ppf(.975,dof)
                    pooled=np.sqrt(((len(x)-1)*vx+(len(y)-1)*vy)/(len(x)+len(y)-2))
                    effect=delta/pooled*(1-3/(4*(len(x)+len(y))-9)) if pooled else np.nan
                    row.update(ci_low=delta-q*se,ci_high=delta+q*se,effect=effect,p=stats.ttest_ind(y,x,equal_var=False).pvalue)
        rows.append(row)
    return pd.DataFrame(rows,columns=['group_a','group_b','n_a','n_b','independent_pairs','method','difference_b_minus_a','ci_low','ci_high','effect','p'])

def omnibus(d,method='ANOVA',batch_mode=False):
    d=d.dropna(subset=['value'])
    if batch_mode:
        p=d.groupby(['batch','group']).value.mean().unstack().dropna()
        if p.shape[0]<3 or p.shape[1]<3: return {'method':'Friedman (complete batches)','p':np.nan}
        args=[p[c] for c in p]
        return {'method':'Friedman (complete batches)','p':float(stats.friedmanchisquare(*args).pvalue)}
    args=[g.value.to_numpy() for _,g in d.groupby('group')]
    if len(args)<2 or min(map(len,args))<2 or np.ptp(np.concatenate(args))==0: return {'method':method,'p':np.nan}
    if method=='Kruskal–Wallis': p=stats.kruskal(*args).pvalue
    elif method=='Welch ANOVA':
        n=np.array([len(x) for x in args]); v=np.array([np.var(x,ddof=1) for x in args]); m=np.array([np.mean(x) for x in args]); k=len(args)
        if (v<=0).any(): return {'method':method,'p':np.nan}
        w=n/v; center=np.sum(w*m)/sum(w); a=np.sum((1-w/sum(w))**2/(n-1))
        f=np.sum(w*(m-center)**2)/(k-1)/(1+2*(k-2)/(k*k-1)*a)
        p=stats.f.sf(f,k-1,(k*k-1)/(3*a))
    else: p=stats.f_oneway(*args).pvalue
    return {'method':method,'p':float(p)}

def phase_change(phase,rule):
    """Within-animal dark minus light; compare groups on the paired change.
    Additive endpoints normalized by phase duration, so unequal phases comparable."""
    d=phase.copy()
    if rule=='sum': d['value']=d.value/d.coverage_seconds*60
    p=d.pivot(index=['animal','recording','well','group','batch'],columns='phase',values='value')
    if not {'Dark','Light'}.issubset(p): return pd.DataFrame(columns=['animal','recording','well','group','batch','value'])
    return (p.Dark-p.Light).rename('value').reset_index().dropna(subset=['value'])

def statistics(whole,phase,rule,method,overall,batch_mode):
    datasets={'Whole window':whole}
    for n,g in phase.groupby('phase'): datasets[n]=g
    change=phase_change(phase,rule)
    if len(change): datasets['Dark minus light'+(' (per minute)' if rule=='sum' else '')]=change
    pairs=[]; omni=[]; desc=[]
    for label,d in datasets.items():
        pairs.append(compare(d,method,batch_mode).assign(endpoint=label))
        omni.append(dict(endpoint=label,**omnibus(d,overall,batch_mode)))
        desc.append(describe(d).assign(endpoint=label))
    pairs=pd.concat(pairs,ignore_index=True); pairs['p_holm']=holm(pairs.p)
    omni=pd.DataFrame(omni); omni['p_holm']=holm(omni.p)
    return pd.concat(desc,ignore_index=True),pairs,omni
