import unittest
from weighting import ranking,SUITE,PRESETS,normalise
class WeightTests(unittest.TestCase):
    def test_single(self):
        r=ranking(SUITE,{'arc2':100},['GPT-6.2 Astra','Claude Fable 5.2'])
        self.assertEqual(r[0]['Modell'],'GPT-6.2 Astra')
        self.assertEqual(r[0]['Vektet score'],95.8)
    def test_agent(self):
        r=ranking(SUITE,{'agent':100},['GPT-6.2 Astra','Claude Fable 5.2'])
        self.assertEqual(r[0]['Modell'],'Claude Fable 5.2')
    def test_missing_not_ranked(self):
        r=ranking(SUITE,{'arc2':50,'gpqa':50},['GPT-6.2 Sol','GPT-6.2 Astra'])
        self.assertIsNone(r[-1]['Vektet score']); self.assertEqual(r[-1]['Dekning (%)'],0)
    def test_partial_bounds(self):
        r=ranking(SUITE,{'arc2':50,'math':50},['GPT-6.2 Astra'])[0]
        self.assertIsNone(r['Vektet score']); self.assertAlmostEqual(r['Nedre grense'],47.9); self.assertAlmostEqual(r['Øvre grense'],97.9)
    def test_default_usable(self):
        r=ranking(SUITE,PRESETS['Balansert']); self.assertGreaterEqual(sum(x['Vektet score'] is not None for x in r),4)
    def test_scale_and_zero(self):
        self.assertEqual(normalise(0,{'unit':'prosent'}),0)
        with self.assertRaises(ValueError): ranking(SUITE,{})
    def test_weights_scale_invariant(self):
        a=ranking(SUITE,{'arc2':1,'agent':2}); b=ranking(SUITE,{'arc2':10,'agent':20}); self.assertEqual(a,b)
if __name__=='__main__': unittest.main()
