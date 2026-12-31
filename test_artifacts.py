import unittest
import numpy as np
import pandas as pd
from modules.artifacts import detect,correct,sample_key
from modules.preprocessing import aggregate
from modules.visualization import plate_map,heatmap
import matplotlib.pyplot as plt

def data(values):
    n=len(values)
    return pd.DataFrame({'animal':['a']*n,'recording':['r']*n,'well':['A1']*n,'start':np.arange(n)*60.,'end':(np.arange(n)+1)*60.,'distance':np.array(values,dtype=float)})
DEFAULT={'threshold':0,'auto_hard':False,'mad_enabled':True,'radius':3,'z':8.,'delta':100.,'max_gap':1}

class Artifacts(unittest.TestCase):
    def test_flag_only_and_zero_mad(self):
        d=data([10,10,10,10,1000,10,10,10,10])
        f=detect(d,'distance','sum',[],DEFAULT)
        self.assertEqual(len(f),1); self.assertEqual(f.start.iloc[0],240)
        out,audit=correct(d,'distance','sum',[],DEFAULT,f,{})
        np.testing.assert_array_equal(out.distance,d.distance)
        self.assertEqual(audit.actual_action.iloc[0],'Retained')
    def test_hard_auto_override(self):
        d=data([10,2000,20])
        s={**DEFAULT,'threshold':500,'auto_hard':True,'mad_enabled':False}
        f=detect(d,'distance','sum',[],s)
        out,a=correct(d,'distance','sum',[],s,f,{})
        self.assertTrue(np.isnan(out.distance.iloc[1])); self.assertEqual(d.distance.iloc[1],2000)
        out,a=correct(d,'distance','sum',[],s,f,{f.sample_id.iloc[0]:'Keep'})
        self.assertEqual(out.distance.iloc[1],2000)
    def test_interpolate_internal_observed_coverage(self):
        d=data([10,1000,30])
        s={**DEFAULT,'threshold':500,'mad_enabled':False}
        f=detect(d,'distance','sum',[],s)
        out,a=correct(d,'distance','sum',[],s,f,{f.sample_id.iloc[0]:'Interpolate'})
        self.assertEqual(out.distance.iloc[1],20); self.assertTrue(out['__imputed'].iloc[1])
        agg=aggregate(out,'distance','sum',['animal'],180,.6,True)
        self.assertEqual(agg.value.iloc[0],20); self.assertEqual(agg.observed_seconds.iloc[0],120); self.assertEqual(agg.coverage_seconds.iloc[0],180)
        self.assertTrue(np.isnan(aggregate(out,'distance','sum',['animal'],180,1,False).value.iloc[0]))
    def test_no_cross_phase_or_extrapolation(self):
        d=data([10,1000,30,50])
        s={**DEFAULT,'threshold':500,'mad_enabled':False}
        f=detect(d,'distance','sum',[(0,120,'Light'),(120,240,'Dark')],s)
        out,a=correct(d,'distance','sum',[(0,120,'Light'),(120,240,'Dark')],s,f,{f.sample_id.iloc[0]:'Interpolate'})
        self.assertTrue(np.isnan(out.distance.iloc[1])); self.assertEqual(a.actual_action.iloc[0],'Missing')
        out,a=correct(d,'distance','sum',[],s,f,{sample_key('a',0,60):'Interpolate'})
        self.assertTrue(np.isnan(out.distance.iloc[0]))
    def test_partial_rate_and_manual_unflagged(self):
        d=data([10,20,30]); s={**DEFAULT,'mad_enabled':False}
        f=detect(d,'distance','sum',[],s)
        out,a=correct(d,'distance','sum',[],s,f,{sample_key('a',60,120):'Exclude'})
        self.assertTrue(np.isnan(out.distance.iloc[1]))
        agg=aggregate(out,'distance','sum',['animal'],180,.6,True)
        self.assertEqual(agg.value.iloc[0],20)
        self.assertTrue(np.isnan(aggregate(out,'distance','sum',['animal'],180,.6,False).value.iloc[0]))
    def test_geometry(self):
        a=pd.DataFrame({'recording':['r'],'well':['A1'],'group':['WT'],'excluded':[False]})
        from matplotlib.patches import Circle,Rectangle
        p=plate_map(a,'r',8,12,{},'Square'); self.assertIsInstance(p.axes[0].patches[0],Rectangle)
        p2=plate_map(a,'r',8,12,{},'Round'); self.assertIsInstance(p2.axes[0].patches[0],Circle)
        h=heatmap(a.assign(value=1.),'r',8,12,'Round'); self.assertIsInstance(h.axes[0].patches[0],Circle)
        plt.close('all')
