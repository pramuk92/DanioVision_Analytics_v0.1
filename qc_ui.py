"""Streamlit controls for genotype-blind artifact review."""
import hashlib
import json
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt
from modules.artifacts import detect, correct, sample_key
from modules.preprocessing import validate_phases

def parse_schedule(schedule):
    return validate_phases([(float(x.split(',')[0])*60,float(x.split(',')[1])*60,x.split(',')[2].strip().title())
                            for x in schedule.splitlines() if x.strip()])

def artifact_controls(df,metric,rule,recordings,schedule,saved,key):
    """Return screen settings, manual overrides and coverage options."""
    old=saved.get('artifact',{}) if saved.get('metric')==metric else {}
    tag=hashlib.sha256(metric.encode()).hexdigest()[:10]
    k=lambda name:key('artifact_'+tag+'_'+name)
    if 'artifact_reviews' not in st.session_state:
        st.session_state.artifact_reviews={metric:dict(old.get('decisions',{}))}
    reviews=st.session_state.artifact_reviews
    decisions=dict(reviews.get(metric,{}))
    with st.expander('Tracking artifact review (optional)',expanded=False):
        st.caption('Review before assigning genotypes. The detector does not look at treatment or genotype. Upper spikes only; raw values are unchanged. Start with flag-only review. A high value alone is not proof of an error.')
        units='units per native minute (sum endpoints)' if rule=='sum' else 'native metric units'
        threshold=st.number_input('Maximum plausible value (0 = disabled)',min_value=0.,value=float(old.get('threshold',0)),step=10.,help=units,key=k('threshold'))
        auto_hard=st.checkbox('Automatically mark hard-limit exceedances missing',value=bool(old.get('auto_hard',False)),disabled=threshold<=0,key=k('auto_hard'))
        if auto_hard and threshold>0: st.warning('Use only a physically justified threshold. Hard-limit flags will be removed unless you override them.')
        mad=st.checkbox('Flag isolated local spikes (rolling median / MAD)',value=bool(old.get('mad_enabled',False)),key=k('mad'))
        c1,c2,c3=st.columns(3)
        radius=c1.number_input('Neighbor intervals per side',min_value=2,max_value=30,value=int(old.get('radius',5)),disabled=not mad,key=k('radius'))
        z=c2.number_input('Robust z threshold',min_value=1.,value=float(old.get('z',8)),disabled=not mad,key=k('z'))
        delta=c3.number_input('Minimum absolute excess',min_value=.000001,value=float(old.get('delta',100 if rule=='sum' else 1)),disabled=not mad,help=units,key=k('delta'))
        st.caption('MAD flags are review-only; the minimum excess also prevents tiny fluctuations in nearly stationary fish being flagged.')
        max_gap=st.number_input('Maximum consecutive intervals for interpolation',min_value=1,max_value=5,value=int(old.get('max_gap',1)),key=k('gap'))
        min_coverage=st.slider('Minimum observed endpoint coverage (%)',min_value=50,max_value=100,value=int(old.get('min_coverage',100)),key=k('coverage'))
        rate_mode=st.checkbox('Use rate per usable minute instead of total (sum metrics)',value=bool(old.get('rate_mode',False)) or (rule=='sum' and min_coverage<100),disabled=rule!='sum' or min_coverage<100,key=k('rate'))
        rate_mode=bool(rule=='sum' and (rate_mode or min_coverage<100))
        st.caption('Coverage is measured from observed valid intervals, excluding interpolated values. With partial coverage, sum endpoints are rates over usable time (observed plus optional interpolation), not extrapolated totals. Minimum/maximum metrics still require full observed coverage.')
        opts=dict(threshold=threshold,auto_hard=bool(auto_hard and threshold>0),mad_enabled=mad,radius=radius,z=z,delta=delta,max_gap=max_gap,min_coverage=min_coverage,rate_mode=rate_mode)
        signature=json.dumps([metric,recordings,schedule,opts],sort_keys=True)
        if st.button('Scan selected recordings',key=k('scan'),disabled=not recordings):
            try:
                with st.spinner('Scanning native intervals without genotype information…'):
                    phases=parse_schedule(schedule)
                    sub=df.loc[df.recording.isin(recordings),['animal','recording','well','start','end',metric]]
                    flags=detect(sub,metric,rule,phases,opts)
                    st.session_state.artifact_preview=(signature,flags)
            except Exception as e: st.error(str(e))
        cached=st.session_state.get('artifact_preview')
        if cached is not None and cached[0]==signature:
            flags=cached[1]
            st.write(f'**{len(flags):,} candidate intervals** · {len(decisions):,} saved manual overrides for this metric.')
            if len(flags):
                counts=flags.groupby(['recording','well'],observed=True).size().rename('candidates').reset_index()
                st.dataframe(counts,hide_index=True,use_container_width=True)
                st.download_button('Download candidate list',flags.to_csv(index=False),'artifact_candidates.csv','text/csv',key=k('candidate_csv'))
            rr=st.selectbox('Recording to review',recordings,key=k('rec'))
            options=df.loc[df.recording.eq(rr),'well'].unique().tolist()
            flagged_wells=flags.loc[flags.recording.eq(rr),'well'].astype(str).unique().tolist()
            options=flagged_wells+[w for w in options if w not in flagged_wells]
            w=st.selectbox('Well to review (flagged wells first)',options,key=k('well'))
            sub=df.loc[df.recording.eq(rr)&df.well.eq(w),['animal','recording','well','start','end',metric]].sort_values('start').copy()
            f=flags[flags.recording.eq(rr)&flags.well.eq(w)].copy()
            phases=parse_schedule(schedule)
            corrected,audit=correct(sub,metric,rule,phases,opts,f,decisions)
            fig,ax=plt.subplots(figsize=(9,3.5),layout='constrained')
            for left,right,label in phases:
                if label=='Dark': ax.axvspan(left/60,right/60,color='#a9afb9',alpha=.2)
            ax.plot(sub.start/60,sub[metric],label='Raw',color='#64748b',lw=1.1)
            ax.plot(corrected.start/60,corrected[metric],label='After saved decisions',color='#007f87',lw=1.3)
            if len(f): ax.scatter(f.start/60,f.raw_value,color='#d55e00',s=28,label='Candidate',zorder=5)
            ax.set(xlabel='Time (min)',ylabel=metric); ax.legend(frameon=False); ax.spines[['top','right']].set_visible(False)
            st.pyplot(fig); plt.close(fig)
            review=sub.assign(sample_id=[sample_key(a,s,e) for a,s,e in zip(sub.animal,sub.start,sub.end)])
            raw=review[['sample_id','start','end',metric]].rename(columns={metric:'raw_value'}).copy()
            raw['start_min']=raw.start/60; raw['end_min']=raw.end/60
            info=f.set_index('sample_id')
            raw['candidate']=raw.sample_id.isin(info.index)
            raw['hard_limit']=raw.sample_id.isin(info.index[info.hard_limit])
            raw['default_action']=raw.hard_limit.map(lambda x:'Exclude' if x and opts['auto_hard'] else 'Keep')
            raw['override']=raw.sample_id.map(decisions).fillna('Default')
            only=st.checkbox('Show candidates and manually reviewed intervals only',value=bool(len(f)),key=k('only'))
            visible=raw[raw.candidate|raw.override.ne('Default')] if only else raw
            visible=visible[['sample_id','start_min','end_min','raw_value','candidate','hard_limit','default_action','override']]
            with st.form(k('review_form')+'_'+hashlib.sha256((str(rr)+str(w)).encode()).hexdigest()[:10]):
                edited=st.data_editor(visible,hide_index=True,use_container_width=True,column_config={'sample_id':None,'override':st.column_config.SelectboxColumn('Decision',options=['Default','Keep','Exclude','Interpolate'],required=True)},disabled=[c for c in visible if c!='override'],key=k('review_editor')+'_'+hashlib.sha256((str(rr)+str(w)+str(only)).encode()).hexdigest()[:10])
                if st.form_submit_button('Save reviewed decisions'):
                    for row in edited.itertuples(index=False):
                        if row.override=='Default': decisions.pop(row.sample_id,None)
                        else: decisions[row.sample_id]=row.override
                    reviews[metric]=decisions; st.session_state.artifact_reviews=reviews
                    st.rerun()
            if len(audit):
                st.caption('Actual interpolation results (unfillable requests become missing).')
                st.dataframe(audit[['start','end','raw_value','decision','actual_action','corrected_value']],hide_index=True)
        elif cached is not None: st.info('Settings changed. Scan again to refresh review; saved manual overrides still apply.')
        if decisions and st.button('Clear all manual overrides for this metric',key=k('clear')):
            reviews[metric]={}; st.session_state.artifact_reviews=reviews; st.rerun()
        st.caption('Interpolation is optional, limited to short internal gaps between unflagged observed neighbors within a contiguous phase; never bridges a defined lighting boundary or extrapolates. Enter the actual light/dark schedule first if the recording contains transitions. A marked interval is not a reconstructed trajectory.')
    return opts,decisions
