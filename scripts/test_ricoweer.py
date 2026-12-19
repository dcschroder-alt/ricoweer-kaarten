import unittest
from zonpluim import summarize,render
class Tests(unittest.TestCase):
 def test_equal_models(self):
  r=summarize([{'model':'a','days':{'d':[0]*5}},{'model':'b','days':{'d':[6]*50}}])[0]
  self.assertEqual(r['prob'],[50,50,50]);self.assertEqual(r['quantiles'],[0,0,6]);self.assertIn('50%',render([r]))
 def test_thresholds(self):
  r=summarize([{'model':'a','days':{'d':[0,1,3,6,7]}}])[0];self.assertEqual(r['prob'],[80,60,40])
 def test_missing(self):
  r=summarize([{'model':'a','days':{'d':[None,0]}}])[0];self.assertIsNone(r['prob'])
if __name__=='__main__':unittest.main()
