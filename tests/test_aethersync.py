import hashlib,io,json,sys,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from sync_feed import validate_policies,validate_channel,verify_publication

ROOT=Path(__file__).resolve().parents[1]
POLICY=dict(mode='routine-auto-release',repository='kaldigo/AetherSync',channel='stable')

class AetherSyncStableTests(unittest.TestCase):
    def test_registration_uses_normal_source_and_keeps_manager_testing_only(self):
        sources=json.loads((ROOT/'sources.json').read_text())
        source=next(item for item in sources if 'AetherSync' in item['plugins'])
        self.assertEqual(source['url'],'https://raw.githubusercontent.com/kaldigo/AetherSync/testing/pluginmaster.json')
        testing=json.loads((ROOT/'testing-sources.json').read_text())['plugins']
        self.assertNotIn('AetherSync',testing)
        self.assertTrue(testing['XivSyncManager']['testing_only'])
        validate_policies({'AetherSync':POLICY},{'AetherSync'})
    def test_unapproved_source_or_channel_cannot_supply_stable_release(self):
        for field,value in [('repository','kaldigo/Other'),('channel','preview')]:
            with self.assertRaises(ValueError):validate_policies({'AetherSync':dict(POLICY,**{field:value})},{'AetherSync'})
    def test_stable_manifest_rejects_testing_only_and_testing_overrides(self):
        validate_channel({'IsTestingExclusive':False},POLICY)
        for value in [{'IsTestingExclusive':True},{'TestingAssemblyVersion':'3.3.3.7'},{'TestingDalamudApiLevel':15}]:
            with self.assertRaises(ValueError):validate_channel(value,POLICY)
    def test_stable_source_cannot_hide_testing_only_packaged_manifest(self):
        base='https://github.com/kaldigo/AetherSync/releases/download/v3.3.3.7'
        entry=dict(InternalName='AetherSync',AssemblyVersion='3.3.3.7',DalamudApiLevel=15,IsTestingExclusive=False,
            **{field:base+'/AetherSync.zip' for field in ['DownloadLinkInstall','DownloadLinkUpdate','DownloadLinkTesting']})
        for packaged_testing in [False,True]:
            buffer=io.BytesIO()
            with zipfile.ZipFile(buffer,'w') as z:
                z.writestr('AetherSync.dll',b'fixture')
                z.writestr('AetherSync.json',json.dumps(dict(entry,IsTestingExclusive=packaged_testing)))
            archive=buffer.getvalue()
            data={base+'/AetherSync.zip':archive,base+'/SHA256SUMS.txt':(hashlib.sha256(archive).hexdigest()+'  AetherSync.zip').encode()}
            with patch('sync_feed.urllib.request.urlopen',side_effect=lambda url,**kwargs:io.BytesIO(data[url])):
                if packaged_testing:
                    with self.assertRaises(ValueError):verify_publication(entry,POLICY)
                else:verify_publication(entry,POLICY)
