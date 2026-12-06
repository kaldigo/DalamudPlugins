import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from sync_feed import validate_advertised_channel,validate_channel

POLICY=dict(channel='stable',repository='kaldigo/FFXIVAetherform')
BASE='https://github.com/kaldigo/FFXIVAetherform/releases/download/testing-v0.4.0.71'
REGISTRATION=dict(repository=POLICY['repository'],candidate=BASE+'/testing-release.json')
ENTRY=dict(InternalName='Aetherform',AssemblyVersion='0.4.0.69',TestingAssemblyVersion='0.4.0.71',TestingDalamudApiLevel=15,DownloadLinkTesting=BASE+'/Aetherform.zip')

class StableTestingOverlayTests(unittest.TestCase):
    def test_registered_testing_overlay_is_valid_only_in_composed_feed(self):
        validate_advertised_channel(ENTRY,POLICY,REGISTRATION)
        with self.assertRaises(ValueError):validate_channel(ENTRY,POLICY)
    def test_unregistered_or_foreign_override_is_rejected(self):
        for registration in [None,dict(REGISTRATION,repository='kaldigo/Other'),dict(REGISTRATION,testing_only=True)]:
            with self.subTest(registration=registration),self.assertRaises(ValueError):validate_advertised_channel(ENTRY,POLICY,registration)
    def test_version_download_and_api_must_match_registration(self):
        for field,value in [('TestingAssemblyVersion','0.4.0.72'),('DownloadLinkTesting',BASE+'/Other.zip'),('TestingDalamudApiLevel',0)]:
            with self.subTest(field=field),self.assertRaises(ValueError):validate_advertised_channel(dict(ENTRY,**{field:value}),POLICY,REGISTRATION)
        for stable in ['0.4.0.71','0.4.0.72']:
            with self.assertRaises(ValueError):validate_advertised_channel(dict(ENTRY,AssemblyVersion=stable),POLICY,REGISTRATION)
    def test_testing_exclusive_cannot_hide_in_stable_entry(self):
        with self.assertRaises(ValueError):validate_advertised_channel(dict(ENTRY,IsTestingExclusive=True),POLICY,REGISTRATION)
    def test_stable_without_overlay_still_needs_no_registration(self):
        validate_advertised_channel(dict(InternalName='Aetherform',AssemblyVersion='0.4.0.69'),POLICY,None)
    def test_partial_testing_override_is_rejected(self):
        for field in ['TestingAssemblyVersion','TestingDalamudApiLevel']:
            entry=dict(ENTRY);del entry[field]
            with self.assertRaises(ValueError):validate_advertised_channel(entry,POLICY,REGISTRATION)

if __name__=='__main__':unittest.main()
