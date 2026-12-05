import hashlib,io,json,sys,unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from testing_channels import validate_config,refresh_followed_sources,verify_candidate,compose_channels
from sync_feed import validate_policies

class AetherSyncRegistrationTests(unittest.TestCase):
    def fixture(self):
        base='https://github.com/kaldigo/AetherSync/releases/download/v3.3.3.1'
        source='https://raw.githubusercontent.com/kaldigo/AetherSync/testing/pluginmaster.json'
        entry=dict(InternalName='AetherSync',AssemblyVersion='3.3.3.1',DalamudApiLevel=15,IsTestingExclusive=True,
            **{field:base+'/AetherSync.zip' for field in ['DownloadLinkInstall','DownloadLinkUpdate','DownloadLinkTesting']})
        config=dict(stable_feed='https://raw.githubusercontent.com/kaldigo/DalamudPlugins/main/pluginmaster.json',plugins={
            'AetherSync':dict(repository='kaldigo/AetherSync',testing_only=True,follow_source_feed=source)})
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w') as z:
            z.writestr('AetherSync.dll',b'fixture');z.writestr('AetherSync.json',json.dumps(entry))
        archive=buffer.getvalue()
        data={source:json.dumps([entry]).encode(),base+'/pluginmaster.json':json.dumps([entry]).encode(),
              base+'/AetherSync.zip':archive,base+'/SHA256SUMS.txt':(hashlib.sha256(archive).hexdigest()+'  AetherSync.zip').encode()}
        return config,data,base
    def test_verified_candidate_is_testing_exclusive_and_preserves_stable(self):
        config,data,base=self.fixture();validate_config(config)
        validate_policies({'AetherSync':{'mode':'testing-only','repository':'kaldigo/AetherSync'}},{'AetherSync'})
        refresh_followed_sources(config,data.__getitem__)
        stable=[dict(InternalName='Accord',AssemblyVersion='1.0.0.0',DownloadLinkInstall='unchanged')]
        result=compose_channels(stable,config,lambda name,reg:verify_candidate(name,reg,data.__getitem__))
        self.assertEqual(result[0],stable[0]);self.assertEqual(result[1]['InternalName'],'AetherSync')
        self.assertTrue(result[1]['IsTestingExclusive']);self.assertEqual(result[1]['TestingAssemblyVersion'],'3.3.3.1')
    def test_foreign_repository_or_feed_is_rejected(self):
        for field,value in [('repository','kaldigo/Other'),('follow_source_feed','https://example.com/feed.json')]:
            config,_,_=self.fixture();config['plugins']['AetherSync'][field]=value
            with self.assertRaises(ValueError):validate_config(config)
    def test_tampered_archive_is_not_registered(self):
        config,data,base=self.fixture();data[base+'/AetherSync.zip']+=b'tampered'
        refresh_followed_sources(config,data.__getitem__,lambda _:None)
        self.assertNotIn('candidate',config['plugins']['AetherSync'])
