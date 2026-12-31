"""Stream XLSX XML; preserve identifiers, never silently merge results."""
from io import BytesIO
import posixpath, re, zipfile, sys
from lxml import etree as ET
import pandas as pd
import numpy as np

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
REL = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
META = ['result','trial','well','interval','treatment']
def seconds(s):
    if s.strip().lower() == 'start': return 0
    h,m,sec = s.strip().split(':')
    return int(h)*3600+int(m)*60+float(sec)
def interval(s):
    a,b = s.split('-',1)
    return seconds(a),seconds(b)

def load_xlsx(source, source_id='recording'):
    """Return (frame, metric definitions); supports inline and shared strings."""
    with zipfile.ZipFile(source) as z:
        wb=ET.fromstring(z.read('xl/workbook.xml'))
        sheet=next((s for s in wb.iter(NS+'sheet') if s.get('name')=='Analysis'),None)
        if sheet is None: raise ValueError('Expected an Analysis worksheet.')
        rel=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        target=next(x.get('Target') for x in rel if x.get('Id')==sheet.get(REL+'id'))
        path=target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/'+target)
        if z.getinfo(path).file_size > 1_500_000_000: raise ValueError('Worksheet exceeds 1.5 GB uncompressed limit.')
        strings=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            with z.open('xl/sharedStrings.xml') as f:
                for _,e in ET.iterparse(f,events=('end',),tag=NS+'si',resolve_entities=False,no_network=True):
                    strings.append(''.join(t.text or '' for t in e.iter(NS+'t')))
                    e.clear()
                    while e.getprevious() is not None: del e.getparent()[0]
        headers=[]; chunks=[]; rows=[]; definitions={}; cols=[]
        def chunk(rows):
            frame=pd.DataFrame(rows,columns=META+list(definitions))
            for c in definitions: frame[c]=pd.to_numeric(frame[c],errors='coerce').replace([np.inf,-np.inf],np.nan)
            return frame
        with z.open(path) as f:
            for _,e in ET.iterparse(f,events=('end',),tag=NS+'row',resolve_entities=False,no_network=True):
                d={}
                for c in e.iterchildren(NS+'c'):
                    col=re.match(r'[A-Z]+',c.get('r','')).group()
                    v=c.findtext(NS+'v')
                    if c.get('t')=='inlineStr': v=''.join(t.text or '' for t in c.iter(NS+'t'))
                    elif c.get('t')=='s' and v is not None: v=strings[int(v)]
                    d[col]=v
                if len(headers)<4:
                    headers.append(d)
                    if len(headers)==4:
                        cols=list('ABCDE')
                        for col,category in headers[0].items():
                            if col in cols or not category: continue
                            detail=headers[1].get(col,'') or ''
                            agg=headers[2].get(col,'') or ''
                            unit=headers[3].get(col,'') or ''
                            rule={'total':'sum','cumulative duration':'sum','frequency':'sum','mean':'weighted_mean','minimum':'min','maximum':'max'}.get(agg.lower())
                            # Frequency is a count only when no rate unit is specified.
                            if agg.lower()=='frequency' and unit not in ('','count','n'): rule=None
                            if not rule: continue
                            name=' | '.join(x for x in [category,detail,agg,unit] if x)
                            if name in definitions: raise ValueError('Duplicate metric header: '+name)
                            definitions[name]={'rule':rule,'unit':unit or ('count' if agg.lower()=='frequency' else ''),'column':col}
                            cols.append(col)
                        if not definitions: raise ValueError('No supported metric headers.')
                elif d.get('C') and d.get('D'):
                    rows.append([sys.intern(d[c]) if c in d and d[c] is not None and c in 'ABCDE' else d.get(c) for c in cols])
                    if len(rows)>=20000:
                        chunks.append(chunk(rows)); rows=[]
                e.clear()
                while e.getprevious() is not None: del e.getparent()[0]
        if rows: chunks.append(chunk(rows))
    if not chunks: raise ValueError('No data rows in Analysis.')
    df=pd.concat(chunks,ignore_index=True); del chunks
    df['well']=df.well.str.strip().str.upper()
    if not df.well.str.fullmatch(r'[A-Z]+[1-9][0-9]*').all(): raise ValueError('Invalid well identifiers.')
    times={s:interval(s) for s in df.interval.unique()}
    df['start']=df.interval.map({k:v[0] for k,v in times.items()})
    df['end']=df.interval.map({k:v[1] for k,v in times.items()})
    if (df.end<=df.start).any() or (df.start<0).any(): raise ValueError('Invalid time interval.')
    
    for c in ['result','trial','treatment']: df[c]=df[c].fillna('').str.strip()
    df['recording']=source_id+' / '+df.result+' / '+df.trial
    df['animal']=df.recording+' / '+df.well
    if df.duplicated(['animal','start','end']).any(): raise ValueError('Duplicate animal/time intervals; select a nonduplicated export.')
    for c in ['result','trial','well','treatment','recording','animal']: df[c]=df[c].astype('category')
    ordered=df[['animal','start','end']].sort_values(['animal','start','end'])
    prev=ordered.groupby('animal',sort=False,observed=True).end.shift()
    if (ordered.start<prev).any(): raise ValueError('Overlapping intervals for an animal.')
    return df.drop(columns=['interval']),definitions
