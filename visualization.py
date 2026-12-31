import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def style(ax,x,y):
    ax.set(xlabel=x,ylabel=y); ax.spines[['top','right']].set_visible(False)
    ax.grid(axis='y',alpha=.16); ax.set_axisbelow(True)

def time_plot(ts,colors,phases,metric,start,end,band='SEM',individual=False,batch_mode=False):
    fig,ax=plt.subplots(figsize=(9,4.3),layout='constrained')
    for a,b,n in phases:
        if n=='Dark': ax.axvspan(a/60,b/60,color='#a9afb9',alpha=.25,lw=0)
    for name,g in ts.groupby('group',sort=False):
        color=colors.get(name,'#333333')
        if individual:
            for _,v in g.groupby('animal'):
                v=v.sort_values('bin'); ax.plot(v.bin/60,v.value,color=color,alpha=.09,lw=.6)
        base=g.groupby(['batch','bin']).value.mean().reset_index() if batch_mode else g
        summary=base.groupby('bin').value.agg(['mean','sem','std','count']).sort_index()
        if len(ts.bin.unique())>1:
            step=np.min(np.diff(np.sort(ts.bin.unique()))); summary=summary.reindex(np.arange(start,end,step))
        x=summary.index.to_numpy()/60; y=summary['mean'].to_numpy()
        n=g.loc[g.value.notna(),'animal'].nunique()
        label=f'{name} (n={n} larvae'+(f', {g.loc[g.value.notna(),"batch"].nunique()} batches' if batch_mode else '')+')'
        ax.plot(x,y,label=label,color=color,lw=1.6)
        if band!='None':
            err=summary['sem' if band=='SEM' else 'std'].to_numpy()
            ax.fill_between(x,y-err,y+err,color=color,alpha=.16,lw=0)
    ax.set_xlim(start/60,end/60); style(ax,'Time (min)',metric)
    ax.legend(frameon=False,fontsize=8,loc='best')
    return fig

def endpoint_plot(d,colors,metric,batch_mode=False):
    fig,ax=plt.subplots(figsize=(6.8,4.4),layout='constrained')
    rng=np.random.default_rng(19); labels=[]
    for i,(name,g) in enumerate(d.groupby('group',sort=False)):
        v=g.value.dropna(); color=colors.get(name,'#333333')
        ax.scatter(i+rng.uniform(-.16,.16,len(v)),v,s=13,alpha=.45,color=color)
        vals=g.groupby('batch').value.mean().dropna() if batch_mode else v
        if len(vals):
            if batch_mode: ax.scatter(np.full(len(vals),i),vals,marker='D',s=28,color=color,edgecolor='black',zorder=4)
            ax.errorbar(i,vals.mean(),yerr=vals.sem() if len(vals)>1 else None,fmt='_',markersize=18,color='black',capsize=4,lw=1.3,zorder=5)
        labels.append(f'{name}\n(n={len(v)})')
    ax.set_xticks(range(len(labels)),labels); style(ax,'',metric)
    return fig

def phase_plot(d,colors,metric,rule,batch_mode=False):
    fig,ax=plt.subplots(figsize=(7,4.5),layout='constrained')
    d=d.copy()
    if rule=='sum': d['value']=d.value/d.coverage_seconds*60
    for i,(name,g) in enumerate(d.groupby('group',sort=False)):
        color=colors.get(name,'#333333')
        # Pair each animal, and plot only complete light-dark pairs.
        p=g.pivot(index=['animal','batch'],columns='phase',values='value').reindex(columns=['Light','Dark']).dropna()
        if p.empty: continue
        for _,r in p.iterrows(): ax.plot([0,1],r.values,color=color,alpha=.12,lw=.7)
        v=p.groupby('batch').mean() if batch_mode else p
        ax.errorbar([0,1],v.mean(),yerr=v.sem() if len(v)>1 else None,color=color,marker='o',capsize=4,label=f'{name} (n={len(p)})')
    ax.set_xticks([0,1],['Light','Dark']); style(ax,'',metric+(' / min' if rule=='sum' else ''))
    if ax.get_legend_handles_labels()[0]: ax.legend(frameon=False)
    return fig

def heatmap(d,recording,rows,cols,shape='Square'):
    fig,ax=plt.subplots(figsize=(8,4),layout='constrained')
    arr=np.full((rows,cols),np.nan)
    for _,r in d[d.recording==recording].iterrows():
        y=ord(r.well[0])-65; x=int(r.well[1:])-1
        if 0<=y<rows and 0<=x<cols: arr[y,x]=r.value
    from matplotlib.patches import Circle, Rectangle
    from matplotlib.colors import Normalize
    from matplotlib.cm import ScalarMappable
    finite=arr[np.isfinite(arr)]; norm=Normalize(vmin=float(finite.min()) if len(finite) else 0,vmax=float(finite.max()) if len(finite) else 1)
    cmap=plt.get_cmap('viridis')
    for y in range(rows):
        for x in range(cols):
            color=cmap(norm(arr[y,x])) if np.isfinite(arr[y,x]) else '#e4e8eb'
            patch=Rectangle((x-.42,y-.42),.84,.84,facecolor=color,edgecolor='white') if shape=='Square' else Circle((x,y),.42,facecolor=color,edgecolor='white')
            ax.add_patch(patch)
    ax.set(xlim=(-.5,cols-.5),ylim=(rows-.5,-.5),aspect='equal')
    fig.colorbar(ScalarMappable(norm=norm,cmap=cmap),ax=ax,shrink=.8,label='Endpoint')
    ax.set_xticks(range(cols),range(1,cols+1)); ax.set_yticks(range(rows),[chr(65+r) for r in range(rows)])
    return fig

def plate_map(assign,recording,rows,cols,colors,shape="Round"):
    from matplotlib.patches import Circle, Rectangle, Patch
    fig,ax=plt.subplots(figsize=(8,4.5),layout='constrained')
    sub=assign[assign.recording==recording].set_index('well')
    for y in range(rows):
        for x in range(cols):
            w=f'{chr(65+y)}{x+1}'
            if w in sub.index:
                r=sub.loc[w]
                color='#ffffff' if r.excluded else colors.get(r.group,'#dfe5e8')
                label='×' if r.excluded else ''
                edge='#64748b'
            else: color='#ffffff'; edge='#d9dfe3'; label=''
            patch=Rectangle((x-.36,y-.36),.72,.72,facecolor=color,edgecolor=edge,lw=.8) if shape=='Square' else Circle((x,y),.36,facecolor=color,edgecolor=edge,lw=.8)
            ax.add_patch(patch)
            if label: ax.text(x,y,label,ha='center',va='center',fontsize=14,color='#334155')
    ax.set(xlim=(-.6,cols-.4),ylim=(rows-.4,-.6),aspect='equal',title='Well assignment')
    ax.set_xticks(range(cols),range(1,cols+1)); ax.set_yticks(range(rows),[chr(65+i) for i in range(rows)])
    ax.tick_params(length=0); ax.spines[:].set_visible(False)
    handles=[Patch(facecolor=c,label=g) for g,c in colors.items() if g in set(sub.group)]
    handles.extend([Patch(facecolor='#dfe5e8',label='Unassigned'),Patch(facecolor='white',edgecolor='#64748b',label='Excluded / unrecorded')])
    ax.legend(handles=handles,loc='upper center',bbox_to_anchor=(.5,-.12),ncol=min(4,len(handles)),frameon=False,fontsize=8)
    return fig
