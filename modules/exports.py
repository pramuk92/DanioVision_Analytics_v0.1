from io import BytesIO
import zipfile
import textwrap
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.pyplot as plt

def report(figures,settings,tables):
    buf=BytesIO()
    with PdfPages(buf) as pdf:
        lines=['DanioVision Analytics | analysis report','Exploratory analysis; check assumptions and experimental independence.','']+[f'{k}: {v}' for k,v in settings.items()]
        for name,table in tables.items():
            lines += ['',name,table.to_string(index=False)]
        # Fixed-width table text, wrap long settings and paginate.
        wrapped=[]
        for line in '\n'.join(lines).splitlines(): wrapped.extend(textwrap.wrap(line,width=115,replace_whitespace=False,drop_whitespace=False) or [''])
        for i in range(0,len(wrapped),48):
            fig=plt.figure(figsize=(11.7,8.3)); fig.text(.04,.95,'\n'.join(wrapped[i:i+48]),va='top',family='monospace',fontsize=7.5)
            pdf.savefig(fig); plt.close(fig)
        for fig in figures.values(): pdf.savefig(fig)
    return buf.getvalue()

def prism_tables(ts,whole,phase,rule='sum',batch_mode=False):
    # Column table: individual animals, unequal n padded with blank.
    col=pd.DataFrame({name:g.value.dropna().reset_index(drop=True) for name,g in whole.groupby('group',sort=False)})
    # XY replicate table: one column per animal, group-prefixed, time in minutes.
    data=ts.assign(rep=ts.group.astype(str)+' | '+ts.animal.astype(str))
    xy=data.pivot(index='bin',columns='rep',values='value').sort_index()
    xy.index=xy.index/60; xy.index.name='Time (min)'; xy=xy.reset_index()
    ph=phase.copy()
    if rule=='sum': ph['value']=ph.value/ph.coverage_seconds*60
    paired=ph.pivot(index=['group','animal'],columns='phase',values='value').reset_index() if len(ph) else ph
    base=ts.groupby(['batch','group','bin'],observed=True).value.mean().reset_index() if batch_mode else ts
    summary=base.groupby(['group','bin'],observed=True).value.agg(['mean','sem','std','count']).reset_index()
    summary['time_min']=summary.bin/60
    return {'Prism_columns':col,'Prism_XY_replicates':xy,'Phase_paired':paired,'Plotted_time_summary':summary,'Endpoint_long':whole,'Time_long':ts,'Phase_long':phase}

def bundle(figures,ts,whole,phase,tables,config,pdf,rule='sum',batch_mode=False):
    result=BytesIO(); tab={**prism_tables(ts,whole,phase,rule,batch_mode),**tables}
    with zipfile.ZipFile(result,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('analysis.pdf',pdf); z.writestr('configuration.json',config)
        excel=BytesIO()
        with pd.ExcelWriter(excel,engine='xlsxwriter',engine_kwargs={'options':{'strings_to_formulas':False,'strings_to_urls':False}}) as writer:
            for name,frame in tab.items():
                # CSV retains full tables if they exceed Excel limits.
                z.writestr(name+'.csv',frame.to_csv(index=False))
                if len(frame)<1048576 and len(frame.columns)<=16384: frame.to_excel(writer,sheet_name=name[:31],index=False)
        z.writestr('Prism_and_analysis.xlsx',excel.getvalue())
        for name,fig in figures.items():
            for ext in ['svg','png','pdf']:
                stream=BytesIO(); fig.savefig(stream,format=ext,dpi=300,bbox_inches='tight')
                z.writestr(f'figures/{name}.{ext}',stream.getvalue())
    return result.getvalue()
