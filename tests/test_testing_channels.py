import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
import zipfile
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from testing_channels import overlay, validate_config, verify_candidate, compose_channels, refresh_followed_sources, fetch


class TestingCompositionTests(unittest.TestCase):
    def test_only_aetherform_archive_has_the_larger_bounded_download(self):
        base='https://github.com/kaldigo/FFXIVAetherform/releases/download/testing-v0.4.0.73/'
        response=MagicMock();response.read.return_value=b'fixture'
        with patch('testing_channels.urllib.request.urlopen') as opening:
            opening.return_value.__enter__.return_value=response
            for url,mb in [(base+'Aetherform.zip',256),(base+'testing-release.json',128),(base.replace('FFXIVAetherform','FFXIVAccord')+'Aetherform.zip',128)]:
                self.assertEqual(fetch(url),b'fixture');response.read.assert_called_with(mb*1024*1024+1)
            class Oversized(bytes):
                def __len__(self):return 256*1024*1024+1
            response.read.return_value=Oversized()
            with self.assertRaises(ValueError):fetch(base+'Aetherform.zip')

    def setUp(self):
        self.stable = [dict(InternalName='Accord', AssemblyVersion='1.0.0.0',
                            DownloadLinkInstall='stable-install', DownloadLinkUpdate='stable-update',
                            DownloadLinkTesting='stable-test', Name='Original name')]
        self.candidate = dict(InternalName='Accord', AssemblyVersion='2.0.0.0', DalamudApiLevel=15,
                              DownloadLinkTesting='https://github.com/kaldigo/FFXIVAccord/releases/download/testing-v2.0.0.0/Accord.zip')

    def test_only_testing_fields_change(self):
        before = copy.deepcopy(self.stable)
        result = overlay(self.stable, {'Accord': self.candidate})
        self.assertEqual(self.stable, before)
        changed = {key for key in result[0] if result[0][key] != before[0].get(key)}
        self.assertEqual(changed, {'TestingAssemblyVersion', 'TestingDalamudApiLevel', 'DownloadLinkTesting'})

    def test_newer_stable_supersedes_old_test(self):
        self.stable[0]['AssemblyVersion'] = '3.0.0.0'
        self.assertEqual(overlay(self.stable, {'Accord': self.candidate}), self.stable)

    def test_identity_and_duplicates_rejected(self):
        with self.assertRaises(ValueError): overlay(self.stable * 2, {})
        with self.assertRaises(ValueError): overlay(self.stable, {'Other': self.candidate})

    def test_registration_rejects_mutable_or_foreign_candidate(self):
        config = json.loads((Path(__file__).resolve().parents[1] / 'testing-sources.json').read_text())
        validate_config(config)
        for bad in ['https://github.com/kaldigo/FFXIVAccord/releases/latest/download/testing-release.json',
                    'https://github.com/other/repo/releases/download/testing-v2.0.0.0/testing-release.json']:
            config['plugins']['Accord']['candidate'] = bad
            with self.assertRaises(ValueError): validate_config(config)

    def test_archive_is_verified_before_overlay(self):
        base = self.candidate['DownloadLinkTesting'].rsplit('/', 1)[0]
        manifest = dict(self.candidate, DownloadLinkInstall=self.candidate['DownloadLinkTesting'],
                        DownloadLinkUpdate=self.candidate['DownloadLinkTesting'])
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as zipped:
            zipped.writestr('Accord.dll', b'test fixture')
            zipped.writestr('Accord.json', json.dumps(manifest))
        archive = buf.getvalue()
        data = {base + '/testing-release.json': json.dumps(self.candidate).encode(),
                base + '/Accord.zip': archive,
                base + '/SHA256SUMS.txt': (hashlib.sha256(archive).hexdigest() + '  Accord.zip\n').encode()}
        registration = dict(candidate=base + '/testing-release.json')
        self.assertEqual(verify_candidate('Accord', registration, data.__getitem__), self.candidate)
        data[base + '/Accord.zip'] += b'tampered'
        with self.assertRaises(ValueError): verify_candidate('Accord', registration, data.__getitem__)

    def test_broken_testing_candidate_does_not_block_stable_update(self):
        config = json.loads((Path(__file__).resolve().parents[1] / 'testing-sources.json').read_text())
        config['plugins'] = {'Accord': config['plugins']['Accord']}
        def fail(*args): raise ValueError('Bad archive')
        warnings = []
        self.assertEqual(compose_channels(self.stable, config, fail, warnings.append), self.stable)
        self.assertEqual(len(warnings), 1)

    def test_same_feed_retains_opt_in_on_stable_refresh(self):
        config = json.loads((Path(__file__).resolve().parents[1] / 'testing-sources.json').read_text())
        config['plugins'] = {'Accord': config['plugins']['Accord']}
        refreshed = copy.deepcopy(self.stable)
        refreshed[0]['AssemblyVersion'] = '1.5.0.0'
        result = compose_channels(refreshed, config, lambda *args: self.candidate)
        self.assertEqual(result[0]['AssemblyVersion'], '1.5.0.0')
        self.assertEqual(result[0]['TestingAssemblyVersion'], '2.0.0.0')
        self.assertEqual(result[0]['DownloadLinkUpdate'], 'stable-update')

    def test_rsr_is_testing_only_and_keeps_identity(self):
        config = json.loads((Path(__file__).resolve().parents[1] / 'testing-sources.json').read_text())
        config['plugins'] = {'RotationSolver': config['plugins']['RotationSolver']}
        candidate = dict(self.candidate, InternalName='RotationSolver')
        result = compose_channels(self.stable, config, lambda *args: candidate)
        rsr = result[-1]
        self.assertTrue(rsr['IsTestingExclusive'])
        self.assertEqual(rsr['InternalName'], 'RotationSolver')
        self.assertEqual(rsr['TestingAssemblyVersion'], candidate['AssemblyVersion'])
        self.assertEqual(result[0], self.stable[0])

    def test_missing_rsr_does_not_invent_a_stable_release(self):
        config = json.loads((Path(__file__).resolve().parents[1] / 'testing-sources.json').read_text())
        config['plugins'] = {'RotationSolver': config['plugins']['RotationSolver']}
        def unavailable(*args): raise ValueError('Unavailable')
        self.assertEqual(compose_channels(self.stable, config, unavailable, lambda message: None), self.stable)

    def test_rsr_has_no_registered_stable_source(self):
        root = Path(__file__).resolve().parents[1]
        sources = json.loads((root / 'sources.json').read_text())
        self.assertFalse(any('RotationSolver' in source['plugins'] for source in sources))
        config = json.loads((root / 'testing-sources.json').read_text())
        self.assertTrue(config['plugins']['RotationSolver']['testing_only'])
        policies = json.loads((root / 'release-policies.json').read_text())
        self.assertEqual(policies['RotationSolver']['mode'], 'testing-only')


if __name__ == '__main__': unittest.main()


class FollowedTestingSourceTests(unittest.TestCase):
    def fixture(self):
        base = 'https://github.com/kaldigo/xiv-sync-manager/releases/download/v0.1.1.2'
        entry = dict(InternalName='XivSyncManager', AssemblyVersion='0.1.1.2', DalamudApiLevel=15, IsTestingExclusive=True,
                     DownloadLinkInstall=base+'/XivSyncManager.zip', DownloadLinkUpdate=base+'/XivSyncManager.zip', DownloadLinkTesting=base+'/XivSyncManager.zip')
        registration = dict(repository='kaldigo/xiv-sync-manager', testing_only=True,
                            candidate=base.replace('0.1.1.2','0.1.1.1')+'/pluginmaster.json',
                            follow_source_feed='https://raw.githubusercontent.com/kaldigo/xiv-sync-manager/testing/pluginmaster.json')
        config = dict(stable_feed='https://raw.githubusercontent.com/kaldigo/DalamudPlugins/main/pluginmaster.json', plugins={'XivSyncManager': registration})
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w') as zipped:
            zipped.writestr('XivSyncManager.dll', b'fixture')
            zipped.writestr('XivSyncManager.json',json.dumps(entry))
        archive=output.getvalue()
        data={registration['follow_source_feed']:json.dumps([entry]).encode(), base+'/pluginmaster.json':json.dumps([entry]).encode(),
              base+'/XivSyncManager.zip':archive, base+'/SHA256SUMS.txt':(hashlib.sha256(archive).hexdigest()+'  XivSyncManager.zip').encode()}
        return config, data, base

    def test_advance_only_after_immutable_archive_verification(self):
        config,data,base=self.fixture()
        refresh_followed_sources(config,data.__getitem__)
        self.assertEqual(config['plugins']['XivSyncManager']['candidate'],base+'/pluginmaster.json')
        result=compose_channels([dict(InternalName='Accord',AssemblyVersion='1.0.0.0')],config,
                                lambda name, reg: verify_candidate(name,reg,data.__getitem__))
        self.assertTrue(result[-1]['IsTestingExclusive'])
        self.assertEqual(result[-1]['TestingAssemblyVersion'],'0.1.1.2')

    def test_tampered_or_missing_publication_retains_previous_candidate(self):
        for bad in ['archive','manifest']:
            config,data,base=self.fixture()
            before=copy.deepcopy(config)
            if bad=='archive': data[base+'/XivSyncManager.zip']+=b'tampered'
            else: del data[base+'/pluginmaster.json']
            warnings=[]
            refresh_followed_sources(config,data.__getitem__,warnings.append)
            self.assertEqual(config,before)
            self.assertEqual(len(warnings),1)

    def test_downgrade_and_channel_change_do_not_advance(self):
        config,data,base=self.fixture()
        config['plugins']['XivSyncManager']['candidate']=base.replace('0.1.1.2','0.1.1.9')+'/pluginmaster.json'
        before=copy.deepcopy(config)
        refresh_followed_sources(config,data.__getitem__)
        self.assertEqual(config,before)
        config,data,base=self.fixture()
        source=config['plugins']['XivSyncManager']['follow_source_feed']
        entry=json.loads(data[source]); entry[0]['IsTestingExclusive']=False; data[source]=json.dumps(entry).encode()
        before=copy.deepcopy(config)
        refresh_followed_sources(config,data.__getitem__,lambda _:None)
        self.assertEqual(config,before)

    def test_unreviewed_auto_source_is_rejected(self):
        config,_,_=self.fixture()
        config['plugins']['XivSyncManager']['follow_source_feed']='https://example.com/feed.json'
        with self.assertRaises(ValueError): validate_config(config)
