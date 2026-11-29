import copy, unittest
from model import *

class ModelTest(unittest.TestCase):
    def setUp(self):
        self.cfg=copy.deepcopy(DEFAULT)
        self.a=allocations(self.cfg)
    def test_report_totals(self):
        expected={1:[3756000,2958000,3342000,462000,700800,1084800],5:[4092000,4801200,6721200,798000,2544000,4464000],10:[4860000,7105200,10945200,1566000,4848000,8688000]}
        names=['Premium – alle','Claude – alle','ChatGPT – alle','Basic + Premium – spesialister','Basic + Claude – spesialister','Basic + ChatGPT – spesialister']
        for x,values in expected.items():
            for name,want in zip(names,values): self.assertAlmostEqual(total(self.cfg,self.a[name],{'Tekst':1,'Analyse':x,'Utvikling':x}),want)
    def test_credits(self):
        self.assertEqual(credits_at(0,[500,2000,5000]),0)
        self.assertEqual(credits_at(3,[500,2000,5000]),1250)
        self.assertEqual(credits_at(11,[500,2000,5000]),5600)
    def test_crossings(self):
        for targeted,expected in [(False,[3.1178343949044587,1.5441640378548895]),(True,[126000/364800,126000/748800])]:
            names=['Basic + '+p+' – spesialister' if targeted else p+' – alle' for p in ('Premium','Claude','ChatGPT')]
            res=crossings(self.cfg,{k:self.a[k] for k in names},dict.fromkeys(GROUPS,1),['Analyse','Utvikling'],10)
            for r,want in zip(res[:2],expected):
                self.assertAlmostEqual(r['x'],want)
                f=factors_at(dict.fromkeys(GROUPS,1),['Analyse','Utvikling'],r['x'])
                self.assertAlmostEqual(total(self.cfg,self.a[r['Alternativ A']],f),total(self.cfg,self.a[r['Alternativ B']],f))
    def test_fixed_and_overhead(self):
        self.cfg['token_billing']['Claude Enterprise']=False
        self.cfg['annual_overhead']['Claude Enterprise']=1234
        self.assertEqual(total(self.cfg,self.a['Claude – alle'],dict.fromkeys(GROUPS,10)),2401234)
    def test_allocations(self):
        for a in self.a.values():
            for g in GROUPS: self.assertEqual(sum(a[g].values()),self.cfg['counts'][g])
    def test_independent_factors(self):
        a=self.a['Claude – alle']
        self.assertAlmostEqual(total(self.cfg,a,{'Tekst':1,'Analyse':0,'Utvikling':0}),2497200)
        self.assertAlmostEqual(total(self.cfg,a,{'Tekst':1,'Analyse':1,'Utvikling':0}),2574000)
        self.assertAlmostEqual(total(self.cfg,a,{'Tekst':1,'Analyse':0,'Utvikling':1}),2881200)
if __name__=='__main__': unittest.main()
