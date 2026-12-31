"""DanioVision Analytics — private, session-local Streamlit analysis."""
import hashlib
from io import BytesIO
import json
import re
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt
from modules.data_loader import load_xlsx
from modules.design import assignment_table, apply_import, encode_config, restore_config, wells
from modules.preprocessing import analyze, qc, validate_phases
from modules.statistics import statistics
from modules.visualization import time_plot, endpoint_plot, phase_plot, heatmap, plate_map
from modules.exports import report, bundle
from modules.artifacts import detect, correct
from modules.qc_ui import artifact_controls, parse_schedule

st.set_page_config(page_title='DanioVision Analytics',page_icon='🐟',layout='wide')
st.markdown('''
<style>
.block-container {max-width: 1350px; padding-top: 2.2rem}
[data-testid="stMetric"] {border:1px solid #dbe3e8; border-radius:12px;padding:14px}
div[data-testid="stHorizontalBlock"] button {min-height:2.25rem}
</style>''',unsafe_allow_html=True)
st.title('DanioVision Analytics')
st.caption('Larval zebrafish behavioral analysis · v0.2 · session-local processing')
st.sidebar.header('Recording data')
uploads=st.sidebar.file_uploader('DanioVision Analysis XLSX',type=['xlsx'],accept_multiple_files=True)
if st.sidebar.button('Clear session'):
    st.session_state.clear(); st.rerun()
if st.sidebar.button('Load recordings',disabled=not uploads,type='primary'):
    try:
        with st.spinner('Reading Excel worksheets…'):
            frames=[]; definitions={}; fingerprints={}
            for upload in uploads:
                raw=upload.getvalue(); fingerprint=hashlib.sha256(raw).hexdigest()
                if fingerprint in fingerprints.values(): raise ValueError('The same workbook was uploaded twice.')
                if upload.name in fingerprints: raise ValueError('Use unique workbook filenames.')
                frame,defs=load_xlsx(BytesIO(raw),upload.name)
                if definitions and {k:v['rule'] for k,v in defs.items()}!={k:v['rule'] for k,v in definitions.items()}: raise ValueError('Uploaded exports must contain matching metrics.')
                definitions=defs; frames.append(frame); fingerprints[upload.name]=fingerprint
            df=pd.concat(frames,ignore_index=True)
            st.session_state['df']=df; st.session_state['defs']=definitions; st.session_state['fingerprints']=fingerprints
            st.session_state['assign']=assignment_table(df); st.session_state['revision']=st.session_state.get('revision',0)+1
            st.session_state['saved_settings']={}; st.session_state.pop('output',None); st.session_state.pop('artifact_preview',None); st.session_state.pop('artifact_reviews',None)
    except Exception as e: st.error(str(e))
if 'df' not in st.session_state:
    st.info('Upload one or more unmodified DanioVision Analysis Excel files, then select Load recordings.')
    st.markdown('### Workflow\n1. Assign wells and groups.\n2. Define light/dark periods and time bins.\n3. Review quality control and run analysis.\n4. Export figures, reports and Prism tables.')
    st.stop()
df=st.session_state.df; defs=st.session_state.defs; a=st.session_state.assign
rev=st.session_state.revision
saved=st.session_state.saved_settings
def change(new):
    st.session_state.assign=new; st.session_state.revision+=1; st.session_state.pop('output',None); st.rerun()
def key(x): return f'{rev}_{x}'
def default(k,value): return saved.get(k,value)
st.sidebar.success(f'{len(df):,} intervals · {a.recording.nunique()} recordings')
config_upload=st.sidebar.file_uploader('Restore analysis configuration',type=['json'])
if st.sidebar.button('Restore',disabled=config_upload is None):
    try:
        new,settings=restore_config(config_upload.getvalue(),a)
        if settings.get('fingerprints')!=st.session_state.fingerprints: raise ValueError('Workbook fingerprints do not match.')
        st.session_state.saved_settings=settings; st.session_state.artifact_reviews={settings.get('metric',''):dict(settings.get('artifact',{}).get('decisions',{}))}; st.session_state.pop('artifact_preview',None); change(new)
    except Exception as e: st.sidebar.error(str(e))

setup,analysis_tab=st.tabs(['1 · Experimental setup','2 · Analysis & export'])
with setup:
    cols=st.columns(4)
    cols[0].metric('Recorded wells',len(a)); cols[1].metric('Assigned & included',int((a.group.ne('')&~a.excluded).sum()))
    cols[2].metric('Excluded',int(a.excluded.sum())); cols[3].metric('Recordings',a.recording.nunique())
    st.subheader('Plate and experimental groups')
    plate=st.selectbox('Plate format',[96,48,24,12],index=[96,48,24,12].index(default('plate',96)),key=key('plate'))
    nr,nc={96:(8,12),48:(6,8),24:(4,6),12:(3,4)}[plate]
    shape=st.radio('Well shape',['Square','Round'],index=['Square','Round'].index(default('shape','Square')),horizontal=True,key=key('shape'))
    corner='5px' if shape=='Square' else '50%'
    st.markdown(f'<style>div[class*="st-key-{rev}_well_"] button {{border-radius: {corner}; min-height: 2.8rem;}}</style>',unsafe_allow_html=True)
    st.caption('Well shape changes the display only; statistics and well IDs are identical.')
    rec_options=list(a.recording.unique())
    rec=st.selectbox('Recording / plate',rec_options,index=rec_options.index(default('active_recording',rec_options[0])) if default('active_recording',rec_options[0]) in rec_options else 0,key=key('rec'))
    st.session_state.saved_settings['active_recording']=rec
    rec_a=a[a.recording==rec]
    if not set(rec_a.well).issubset(wells(nr,nc)): st.warning('Some exported wells are outside the selected plate format.')
    assigned_names=list(dict.fromkeys(a.loc[a.group.ne(''),'group']))
    group_text=st.text_input('Group names (comma separated)',value=default('group_text',', '.join(assigned_names) or 'WT, Het, Hom'),key=key('group_text'))
    groups=list(dict.fromkeys(g.strip() for g in group_text.split(',') if g.strip()))
    groups=list(dict.fromkeys(groups+assigned_names))
    palette=['#64748b','#0072b2','#d55e00','#009e73','#cc79a7','#e69f00','#56b4e9','#332288']
    colors={}
    if groups:
        for offset in range(0,len(groups),6):
            for i,c in enumerate(st.columns(min(6,len(groups)-offset))):
                g=groups[offset+i]; n=int((a.group.eq(g)&~a.excluded).sum())
                colors[g]=c.color_picker(f'{g} · n={n}',value=default('colors',{}).get(g,palette[(offset+i)%len(palette)]),key=key('color_'+g))
    st.session_state.saved_settings.update(plate=plate,shape=shape,group_text=group_text,colors=colors)
    st.write('**Assign wells**')
    actions=groups+['Unassigned','Exclude']
    action=st.selectbox('Click a well to assign / exclude',actions,index=actions.index(default('active_action',actions[0])) if default('active_action',actions[0]) in actions else 0,key=key('action'))
    st.session_state.saved_settings['active_action']=action
    mapped=rec_a.set_index('well')
    symbols={g:(['🟦','🟧','🟩','🟪','🟨','🟫','🟥','⬛'] if shape=='Square' else ['🔵','🟠','🟢','🟣','🟡','🟤','🔴','⚫'])[i%8] for i,g in enumerate(groups)}
    st.caption('  ·  '.join([f'{symbols[g]} {g}' for g in groups]+['⬜ unassigned','✕ excluded','— not recorded']))
    def apply_wells(selected):
        new=a.copy(); mask=new.recording.eq(rec)&new.well.isin(selected)
        if action=='Exclude':
            new.loc[mask,['excluded','reason']]=[True,'Manual exclusion']
        elif action=='Unassigned':
            new.loc[mask,['group','excluded','reason']]=['',False,'']
        else: new.loc[mask,['group','excluded','reason']]=[action,False,'']
        # Preserve interface settings across assignment reruns.
        st.session_state.saved_settings.update(plate=plate,shape=shape,group_text=group_text,colors=colors)
        change(new)
    for r in range(nr):
        columns=st.columns(nc)
        for c in range(nc):
            w=f'{chr(65+r)}{c+1}'; exists=w in mapped.index
            if exists:
                row=mapped.loc[w]; symbol='✕' if row.excluded else symbols.get(row.group,'⬜' if shape=='Square' else '⚪')
            else: symbol='—'
            if columns[c].button(f'{symbol} {w}',key=key('well_'+w),disabled=not exists,use_container_width=True): apply_wells([w])
    with st.expander('Colored plate map preview'):
        if st.button('Render plate map'):
            fig=plate_map(a,rec,nr,nc,colors,shape); st.pyplot(fig); plt.close(fig)
    bulk=st.multiselect('Bulk select wells',list(rec_a.well),key=key('bulk'))
    if st.button('Apply selected wells',disabled=not bulk): apply_wells(bulk)
    with st.expander('Import or edit assignments / batch IDs',expanded=True):
        st.caption('Batch = independent biological replicate (e.g. one parental cross/clutch recorded together). PCR runs and gels are NOT behavioral batches. Multiple plates from the same clutch share a batch ID. Blank means unknown.')
        existing=rec_a.batch.replace('',pd.NA).dropna().unique()
        batch=st.text_input('Batch ID for this recording',value=str(existing[0]) if len(existing)==1 else '',key=key('batch_'+rec))
        if st.button('Set batch for all wells in this recording',disabled=not batch.strip()):
            new=a.copy(); new.loc[new.recording.eq(rec),'batch']=batch.strip(); change(new)
        if st.button('Use existing treatment column as group for this recording'):
            new=a.copy(); mask=new.recording.eq(rec); new.loc[mask,'group']=new.loc[mask,'treatment']; change(new)
        st.download_button('Assignment template CSV',rec_a[['recording','well','group','batch','excluded','reason']].to_csv(index=False),'assignments.csv','text/csv')
        file=st.file_uploader('Import genotype assignments (CSV or XLSX)',type=['csv','xlsx'],key=key('genotypes'))
        if st.button('Apply import',disabled=file is None):
            try:
                imported=pd.read_csv(file,dtype=str) if file.name.lower().endswith('.csv') else pd.read_excel(file,dtype=str)
                st.session_state.saved_settings.update(plate=plate,shape=shape,group_text=group_text,colors=colors)
                change(apply_import(a,imported,rec))
            except Exception as e: st.error(str(e))
        edited=st.data_editor(rec_a,hide_index=True,disabled=['animal','recording','well','treatment'],key=key('editor'),use_container_width=True)
        if st.button('Save table edits'):
            new=a.set_index('animal'); update=edited.set_index('animal')
            for field in ['group','batch','reason']: update[field]=update[field].fillna('').astype(str).str.strip()
            update['excluded']=update.excluded.fillna(False).astype(bool)
            new.update(update[['group','batch','excluded','reason']]); change(new.reset_index())

with analysis_tab:
    st.subheader('Recording settings')
    metric=st.selectbox('Behavioral endpoint',list(defs),index=list(defs).index(default('metric',next(iter(defs)))) if default('metric',next(iter(defs))) in defs else 0,key=key('metric'))
    rule=defs[metric]['rule']; st.caption(f'Aggregation: {rule.replace("_"," ")}. Missing or incomplete coverage is never converted to zero.')
    recording_list=st.multiselect('Recordings to analyze',list(a.recording.unique()),default=default('recordings',list(a.recording.unique())),key=key('recordings'))
    selected=a[a.recording.isin(recording_list)]
    included=selected[selected.group.ne('')&~selected.excluded]
    if included.empty: st.info('Assign at least one well to an experimental group first.')
    c1,c2,c3=st.columns(3)
    start=c1.number_input('Start / acclimatization exclusion (min)',min_value=0.0,value=float(default('start',0)),step=1.0,key=key('start'))
    end=c2.number_input('End (min)',min_value=0.0,value=float(default('end',df.end.max()/60)),step=1.0,key=key('end'))
    bin_min=c3.number_input('Time bin (min)',min_value=0.01,value=float(default('bin_min',1)),step=1.0,key=key('bin'))
    st.write('**Light / dark schedule**')
    schedule=st.text_area('One phase per line: start minute, end minute, Light or Dark',value=default('schedule',''),placeholder='0, 60, Light\n60, 120, Dark',key=key('schedule'))
    with st.expander('Generate repeating schedule'):
        cc=st.columns(4)
        origin=cc[0].number_input('Start minute',min_value=0.,value=0.,key=key('origin'))
        light=cc[1].number_input('Light minutes',min_value=.01,value=60.,key=key('light'))
        dark=cc[2].number_input('Dark minutes',min_value=.01,value=60.,key=key('dark'))
        repeats=cc[3].number_input('Cycles',min_value=1,max_value=100,value=3,key=key('repeats'))
        if st.button('Use repeating schedule'):
            lines=[]; t=origin
            for _ in range(repeats):
                lines.extend([f'{t:g}, {t+light:g}, Light',f'{t+light:g}, {t+light+dark:g}, Dark']); t+=light+dark
            st.session_state.saved_settings.update(plate=plate,shape=shape,group_text=group_text,colors=colors,metric=metric,start=start,end=end,bin_min=bin_min,schedule='\n'.join(lines),recordings=recording_list)
            st.session_state.revision+=1; st.rerun()
    c1,c2,c3=st.columns(3)
    band=c1.selectbox('Time-series error band',['SEM','SD','None'],index=['SEM','SD','None'].index(default('band','SEM')),key=key('band'))
    individual=c2.checkbox('Individual trajectories',value=default('individual',False),key=key('individual'))
    batch_mode=c3.checkbox('Independent-batch analysis',value=default('batch_mode',len(recording_list)>1),key=key('batch_mode'))
    if batch_mode: st.info('Inference uses paired independent batch means; error bands are across batch means. At least 2 complete batches per contrast are required (3+ recommended).')
    if len(included):
        with st.expander('Included larvae by group and batch'):
            st.dataframe(included.assign(batch=included.batch.replace('', '(unassigned)')).groupby(['batch','group']).size().unstack(fill_value=0),use_container_width=True)
    if not batch_mode: st.warning('Single-batch exploratory inference treats larvae as observations within this clutch. It cannot establish reproducibility across clutches. Do not pool independent experiments as if they were one batch.')
    with st.expander('How to use batch IDs'):
        st.markdown('**One clutch:** enter a batch ID (e.g. Batch_1) in Experimental setup and leave independent-batch analysis unchecked. PCR/gel runs from the same behavioral plate do not change the batch.\n\n**Replicated clutches:** assign Batch_1, Batch_2, Batch_3 to their respective wells, select those recordings, and enable independent-batch analysis. Each group is averaged within each batch, then matched group differences are tested across batches. A batch must contain both compared groups; 2 pairs is the mathematical minimum, not adequate evidence of reproducibility. Aim for independently planned replicate experiments.')
    method=st.selectbox('Pairwise method (single batch)',['Welch t','Mann–Whitney U'],index=['Welch t','Mann–Whitney U'].index(default('method','Welch t')),disabled=batch_mode,key=key('method'))
    overall=st.selectbox('Omnibus method (single batch)',['Welch ANOVA','ANOVA','Kruskal–Wallis'],index=['Welch ANOVA','ANOVA','Kruskal–Wallis'].index(default('overall','Welch ANOVA')),disabled=batch_mode,key=key('overall'))
    artifact_opts,decisions=artifact_controls(df,metric,rule,recording_list,schedule,saved,key)
    settings=dict(active_recording=rec,active_action=action,plate=plate,shape=shape,artifact={**artifact_opts,'decisions':decisions},group_text=group_text,colors=colors,metric=metric,recordings=recording_list,start=start,end=end,bin_min=bin_min,schedule=schedule,band=band,individual=individual,batch_mode=batch_mode,method=method,overall=overall,fingerprints=st.session_state.fingerprints)
    st.session_state.saved_settings=settings
    config=encode_config(a,{k:v for k,v in settings.items() if k not in ['active_recording','active_action']})
    with st.expander('Pre-analysis quality control'):
        st.caption('Missing numeric values and gaps are identifiable. An empty well may have zero activity; confirm occupancy manually. Tracking failure percentages are not present in this export.')
        if st.button('Inspect selected recording QC'):
            st.dataframe(qc(df[df.recording.eq(rec)],metric),hide_index=True,use_container_width=True)
    st.download_button('Save reusable configuration',config,'analysis_configuration.json','application/json')
    if st.button('Run analysis',type='primary',disabled=included.empty):
        try:
            phases=parse_schedule(schedule)
            if not batch_mode and (included.recording.nunique()>1 or included.batch.replace('',pd.NA).nunique()>1): raise ValueError('Multiple recordings or batches: enable independent-batch analysis, or select one recording.')
            if batch_mode and included.batch.eq('').any(): raise ValueError('Specify independent batch IDs for all included wells.')
            if batch_mode and included.batch.nunique()<2: raise ValueError('Independent-batch analysis requires at least two independent batch IDs. For a single clutch, uncheck it.')
            with st.spinner('Aggregating larvae and computing statistics…'):
                data=df.loc[df.recording.isin(recording_list),['animal','recording','well','start','end',metric]]
                flags=detect(data,metric,rule,phases,artifact_opts)
                clean,audit=correct(data,metric,rule,phases,artifact_opts,flags,decisions)
                min_cov=artifact_opts['min_coverage']/100
                rate=artifact_opts['rate_mode']
                effective_rule='weighted_mean' if rate else rule
                ts,whole,phase=analyze(clean,selected,metric,rule,start*60,end*60,bin_min*60,phases,min_cov,rate)
                if not whole.value.notna().any(): raise ValueError('No eligible animal endpoints for this interval. Check coverage, artifact decisions or choose a shorter window.')
                desc,pairs,omnibus=statistics(whole,phase,effective_rule,method,overall,batch_mode)
                quality=qc(clean,metric).merge(selected[['animal','group','excluded','reason']],on='animal')
                raw_quality=qc(data,metric)
                quality=quality.merge(raw_quality[['animal','missing_values']].rename(columns={'missing_values':'raw_missing_values'}),on='animal')
                if len(audit):
                    counts=audit.assign(affected=audit.actual_action.ne('Retained'),interpolated=audit.actual_action.eq('Interpolated')).groupby('animal').agg(flagged_or_reviewed=('sample_id','size'),affected=('affected','sum'),interpolated=('interpolated','sum')).reset_index()
                    quality=quality.merge(counts,on='animal',how='left')
                    for field in ['flagged_or_reviewed','affected','interpolated']: quality[field]=quality[field].fillna(0).astype(int)
                else:
                    for field in ['flagged_or_reviewed','affected','interpolated']: quality[field]=0
                quality['affected_pct']=quality.affected/quality.intervals*100
                short_metric=metric.replace(' | ',' · ')+(' / usable min' if rate else '')
                figs={'time_series':time_plot(ts,colors,phases,short_metric,start*60,end*60,band,individual,batch_mode),'whole_window':endpoint_plot(whole,colors,short_metric,batch_mode)}
                if len(phase): figs['light_dark']=phase_plot(phase,colors,short_metric,effective_rule,batch_mode)
                for i,r in enumerate(recording_list):
                    if i<10:
                        figs[f'plate_{i+1}_assignments']=plate_map(selected,r,nr,nc,colors,shape)
                        figs[f'plate_{i+1}_endpoint']=heatmap(whole,r,nr,nc,shape)
                tables={'Descriptive':desc,'Pairwise':pairs,'Omnibus':omnibus,'QC':quality,'Assignments':selected,'Artifact_candidates':flags,'Artifact_audit':audit}
                if len(audit) and audit.actual_action.ne('Retained').any():
                    raw_ts,raw_whole,raw_phase=analyze(data,selected,metric,rule,start*60,end*60,bin_min*60,phases,min_cov,rate)
                    raw_desc,raw_pairs,raw_omni=statistics(raw_whole,raw_phase,effective_rule,method,overall,batch_mode)
                    comparison=whole.merge(raw_whole[['animal','value','observed_fraction']].rename(columns={'value':'raw_endpoint','observed_fraction':'raw_observed_fraction'}),on='animal',how='outer')
                    comparison['corrected_minus_raw']=comparison.value-comparison.raw_endpoint
                    tables.update(Raw_vs_corrected=comparison,Raw_descriptive=raw_desc,Raw_pairwise=raw_pairs,Raw_omnibus=raw_omni,Raw_time_long=raw_ts,Raw_phase_long=raw_phase)
                    figs['raw_time_series']=time_plot(raw_ts,colors,phases,short_metric+' (raw)',start*60,end*60,band,individual,batch_mode)
                pdf_tables={'Descriptive':desc,'Pairwise':pairs,'Omnibus':omnibus,'Group counts':selected.groupby(['recording','group','excluded'],dropna=False).size().rename('n').reset_index(),'Exclusions':selected.loc[selected.excluded,['recording','well','group','reason']],'QC summary':quality.groupby('recording',observed=True).agg(wells=('well','count'),missing_values=('missing_values','sum'),gap_seconds=('gap_seconds','sum')).reset_index()}
                pdf_settings={**settings,'artifact':{k:v for k,v in settings['artifact'].items() if k!='decisions'},'manual_artifact_overrides':len(decisions),'artifact_candidates':len(flags),'changed_intervals':int(audit.actual_action.ne('Retained').sum())}
                pdf=report(figs,{**pdf_settings,'aggregation':effective_rule,'note':'Holm correction across displayed endpoints within this metric; CI unadjusted; batch descriptions are larva-level. Full QC and assignments in XLSX/CSV.'},pdf_tables)
                artifact=bundle(figs,ts,whole,phase,tables,config,pdf,effective_rule,batch_mode)
                # Render once, keep only bytes and summary tables in session.
                images={}
                for name,fig in figs.items():
                    b=BytesIO(); fig.savefig(b,format='png',dpi=140,bbox_inches='tight'); images[name]=b.getvalue(); plt.close(fig)
                st.session_state.output=dict(config=config,images=images,tables=tables,pdf=pdf,artifact=artifact,complete=int(whole.value.notna().sum()),assigned=len(included))
        except Exception as e: st.error(str(e))
    out=st.session_state.get('output')
    if out and out['config']==config:
        st.subheader('Results')
        st.caption(f"{out['complete']} / {out['assigned']} assigned larvae met endpoint coverage requirements. Time-series n may vary by bin.")
        for name,img in out['images'].items():
            st.markdown('**'+name.replace('_',' ').title()+'**'); st.image(img)
        st.subheader('Statistical results')
        st.caption('Effect: Hedges g (Welch), rank-biserial (Mann–Whitney), standardized paired difference (batch). CIs are unadjusted 95% intervals. Holm p values adjusted across displayed endpoints and contrasts for this metric only.')
        for name,table in out['tables'].items():
            with st.expander(name,expanded=name in ['Descriptive','Pairwise','Omnibus']): st.dataframe(table,use_container_width=True,hide_index=True)
        st.download_button('Download PDF report',out['pdf'],'analysis.pdf','application/pdf')
        st.download_button('Download complete export ZIP (PDF, XLSX, CSV, SVG, PNG, configuration)',out['artifact'],'analysis_export.zip','application/zip',type='primary')
    elif out: st.info('Settings changed. Run analysis again to refresh results.')
