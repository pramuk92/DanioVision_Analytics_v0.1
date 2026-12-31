import unittest
from io import BytesIO
import zipfile
import numpy as np
import pandas as pd
from openpyxl import Workbook
from modules.data_loader import load_xlsx
from modules.design import assignment_table, apply_import, encode_config, restore_config
from modules.preprocessing import analyze, aggregate, qc
from modules.statistics import holm, compare, statistics
from modules.visualization import time_plot, endpoint_plot, phase_plot, heatmap
from modules.exports import report,bundle
import matplotlib.pyplot as plt

def fixture():
    wb=Workbook(); s=wb.active; s.title='Analysis'
    s.append(['','','','','Independent Variable','Distance moved','Velocity'])
    s.append(['','','','','Independent Variable','center-point','center-point'])
    s.append(['','','','','Treatment','Total','Mean'])
    s.append(['','','','','','mm','mm/s'])
    for bi in range(3):
        for wi in range(4):
            for t in range(4):
                s.append(['Result 1',f'Trial {bi+1}',f'A{wi+1}',f'0:0{t}:00-0:0{t+1}:00','WT' if wi<2 else 'Het',float(t+wi+bi*(wi//2)),float(t+wi)])
    b=BytesIO(); wb.save(b); b.seek(0); return b

class Core(unittest.TestCase):
    def setUp(self):
        self.df,self.defs=load_xlsx(fixture())
        self.a=assignment_table(self.df); self.a['group']=self.a.treatment; self.a['batch']=self.a.recording
        self.metric=next(iter(self.defs))
    def test_load(self):
        self.assertEqual(len(self.df),48); self.assertEqual(self.df.animal.nunique(),12); self.assertEqual(len(self.defs),2)
    def test_assign(self):
        rec=self.a.recording.iloc[0]
        edited=apply_import(self.a,pd.DataFrame({'well':['A1'],'genotype':['Hom'],'excluded':['true']}),rec)
        self.assertEqual(edited.query("recording==@rec and well=='A1'").group.iloc[0],'Hom')
        self.assertEqual(edited.excluded.sum(),1)
        restored,s=restore_config(encode_config(edited,{'foo':1}),self.a)
        self.assertEqual(s['foo'],1); self.assertEqual(restored.excluded.sum(),1)
    def test_aggregate(self):
        ts,whole,ph=analyze(self.df,self.a,self.metric,'sum',0,240,120,[(0,120,'Light'),(120,240,'Dark')])
        self.assertEqual(len(ts),24); self.assertEqual(len(whole),12); self.assertEqual(len(ph),24)
        self.assertEqual(whole.iloc[0].value,6)
        self.assertEqual(ts.iloc[0].value,1)
        self.assertEqual(ph.iloc[0].value,1)
    def test_weighted(self):
        d=pd.DataFrame({'animal':['a','a'],'start':[0,30],'end':[30,90],'x':[2.,5.]})
        self.assertAlmostEqual(aggregate(d,'x','weighted_mean',['animal'],90).value.iloc[0],4)
        d.loc[1,'x']=np.nan
        self.assertTrue(np.isnan(aggregate(d,'x','sum',['animal'],90).value.iloc[0]))
    def test_boundary(self):
        with self.assertRaises(ValueError): analyze(self.df,self.a,self.metric,'sum',30,240,70,[])
    def test_exclusion_and_missing(self):
        self.a.loc[0,'excluded']=True
        d=self.df.copy(); d.loc[d.index[4],self.metric]=np.nan
        _,whole,_=analyze(d,self.a,self.metric,'sum',0,240,120,[])
        self.assertEqual(len(whole),11); self.assertEqual(whole.value.count(),10)
        self.assertEqual(qc(d,self.metric).missing_values.sum(),1)
    def test_statistics(self):
        np.testing.assert_allclose(holm([.01,.04,.03]),[.03,.06,.06])
        _,whole,ph=analyze(self.df,self.a,self.metric,'sum',0,240,120,[(0,120,'Light'),(120,240,'Dark')])
        p=compare(whole,batch_mode=True)
        self.assertEqual(p.independent_pairs.iloc[0],3)
        self.assertEqual(p.n_a.iloc[0],6)
        self.assertAlmostEqual(abs(p.difference_b_minus_a.iloc[0]),12)
        desc,pairs,omni=statistics(whole,ph,'sum','Welch t','Welch ANOVA',True)
        self.assertEqual(len(pairs),4); self.assertEqual(len(omni),4)
    def test_exports(self):
        ts,whole,ph=analyze(self.df,self.a,self.metric,'sum',0,240,120,[(0,120,'Light'),(120,240,'Dark')])
        figures={'time':time_plot(ts,{},[(120,240,'Dark')],'Distance',0,240),'endpoint':endpoint_plot(whole,{},'Distance'),'phase':phase_plot(ph,{},'Distance','sum'),'heatmap':heatmap(whole,self.a.recording.iloc[0],8,12)}
        pdf=report(figures,{'metric':'Distance'},{'assignments':self.a})
        self.assertTrue(pdf.startswith(b'%PDF'))
        with zipfile.ZipFile(BytesIO(bundle(figures,ts,whole,ph,{},'{}',pdf))) as z:
            self.assertIsNone(z.testzip()); self.assertIn('Prism_and_analysis.xlsx',z.namelist()); self.assertIn('figures/time.svg',z.namelist())
            t=pd.read_excel(BytesIO(z.read('Prism_and_analysis.xlsx')),sheet_name='Prism_columns')
            self.assertEqual(t.shape,(6,2))
        plt.close('all')

if __name__=='__main__': unittest.main()
