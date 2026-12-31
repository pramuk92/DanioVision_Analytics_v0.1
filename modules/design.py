import pandas as pd
import json

def wells(rows,cols):
    return [f'{chr(65+r)}{c+1}' for r in range(rows) for c in range(cols)]

def assignment_table(df):
    return df[['animal','recording','well','treatment']].drop_duplicates('animal').astype(str).assign(group='',batch='',excluded=False,reason='')

def apply_import(assign, imported, recording):
    """CSV/XLSX with well and group/genotype; recording optional for scoped import."""
    x=imported.copy(); x.columns=x.columns.str.strip().str.lower()
    if 'group' not in x and 'genotype' in x: x=x.rename(columns={'genotype':'group'})
    if not {'well','group'}.issubset(x): raise ValueError('Import requires well and group (or genotype) columns.')
    x=x.dropna(subset=['well']); x['well']=x.well.astype(str).str.strip().str.upper()
    if 'recording' not in x: x['recording']=recording
    if x.duplicated(['recording','well']).any(): raise ValueError('Duplicate recording/well assignments.')
    out=assign.copy().set_index(['recording','well'])
    for _,r in x.iterrows():
        key=(r.recording,r.well)
        if key not in out.index: raise ValueError(f'Unknown recording/well: {key}')
        for c in ['group','batch','reason']:
            if c in x and pd.notna(r[c]): out.loc[key,c]=str(r[c]).strip()
        if 'excluded' in x and pd.notna(r.excluded):
            if str(r.excluded).lower() not in ['true','false','1','0','yes','no']: raise ValueError('Invalid excluded value.')
            out.loc[key,'excluded']=str(r.excluded).lower() in ['true','1','yes']
    return out.reset_index()

def encode_config(assign, settings):
    return json.dumps({'version':1,'assignments':assign.to_dict('records'),'settings':settings},indent=2,allow_nan=False)

def restore_config(data,assign):
    obj=json.loads(data)
    if obj.get('version')!=1: raise ValueError('Unsupported configuration version.')
    a=pd.DataFrame(obj['assignments'])
    if a.animal.duplicated().any() or set(a.animal)!=set(assign.animal): raise ValueError('Configuration does not match loaded animal IDs.')
    if not a.excluded.isin([True,False]).all(): raise ValueError('Invalid exclusions.')
    return assign[['animal','recording','well','treatment']].merge(a[['animal','group','batch','excluded','reason']],on='animal',validate='one_to_one'),obj['settings']
