import unittest
from quality import evaluate_scenario, score_for, BENCHMARK

class QualityTests(unittest.TestCase):
    def test_gate(self):
        # Synthetic test fixture; not a third-party benchmark result.
        sample={'models':{'Test model':{'scores':{'Medium':42}}}}
        alloc={'Tekst':{'Copilot Basic':10,'Claude Enterprise':0}}
        self.assertEqual(evaluate_scenario(alloc,{},{} )['Status'],'Uavklart')
        e={'Tekst':{'Copilot Basic':{'model':'Test model','effort':'Medium','access':'Bekreftet tilgang','test':'Bestått'}}}
        self.assertEqual(score_for(e['Tekst']['Copilot Basic'],sample),42)
        self.assertEqual(evaluate_scenario(alloc,e,{'Tekst':42},sample)['Status'],'Oppfyller krav')
        self.assertEqual(evaluate_scenario(alloc,e,{'Tekst':43},sample)['Status'],'Oppfyller ikke krav')
        self.assertEqual(evaluate_scenario(alloc,e,{'Tekst':1})['Status'],'Uavklart')
        e['Tekst']['Copilot Basic']['effort']='Uavklart'
        self.assertEqual(evaluate_scenario(alloc,e,{'Tekst':1},sample)['Status'],'Uavklart')
        self.assertEqual(evaluate_scenario(alloc,e,{'Tekst':0},sample)['Status'],'Oppfyller krav')
        e['Tekst']['Copilot Basic']['access']='Krever separat avtale'
        self.assertEqual(evaluate_scenario(alloc,e,{'Tekst':0},sample)['Status'],'Oppfyller ikke krav')
    def test_public_benchmark_source_and_missing_values(self):
        self.assertEqual(BENCHMARK['license'],'CC BY 4.0')
        self.assertEqual(BENCHMARK['date'],'2026-11-22')
        self.assertEqual(score_for({'model':'Claude Opus 5.5','effort':'Max'}),1342.1)
        self.assertEqual(score_for({'model':'GPT-6.2 Sol','effort':'Max'}),1240.7)
        self.assertIsNone(score_for({'model':'GPT-6.2 Sol','effort':'Low'}))
        self.assertTrue(all(m['scores'] for m in BENCHMARK['models'].values()))
    def test_prepopulated_benchmark_requires_verified_access(self):
        a={'Utvikling':{'ChatGPT Enterprise':1}}
        e={'Utvikling':{'ChatGPT Enterprise':{'model':'GPT-6.2 Astra','effort':'Max','access':'Uavklart','test':'Ikke vurdert'}}}
        self.assertEqual(evaluate_scenario(a,e,{'Utvikling':1200})['Status'],'Uavklart')
        e['Utvikling']['ChatGPT Enterprise'].update(access='Bekreftet tilgang',test='Bestått')
        self.assertEqual(evaluate_scenario(a,e,{'Utvikling':1200})['Status'],'Oppfyller krav')
        self.assertEqual(evaluate_scenario(a,e,{'Utvikling':1300})['Status'],'Oppfyller ikke krav')
