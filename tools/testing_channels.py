"""Verify opt-in testing downloads for entries in the ordinary main feed."""
import argparse
import copy
import hashlib
import io
import json
from pathlib import Path
import re
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REVIEWED_SHARED_TESTING = {'Avarice': 'kaldigo/Avarice', 'XivSyncManager': 'kaldigo/xiv-sync-manager', 'AetherSync': 'kaldigo/AetherSync'}


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d+(?:\.\d+){2,3}', value):
        raise ValueError('Invalid version')
    parts = tuple(map(int, value.split('.')))
    if any(part > 65535 for part in parts):
        raise ValueError('Version exceeds assembly limits')
    return parts + (0,) * (4 - len(parts))


def validate_config(config):
    if config['stable_feed'] != 'https://raw.githubusercontent.com/kaldigo/DalamudPlugins/main/pluginmaster.json':
        raise ValueError('Stable feed must follow the live main branch')
    for name, entry in config['plugins'].items():
        if not re.fullmatch(r'kaldigo/[A-Za-z0-9_.-]+', entry['repository']):
            raise ValueError('Unexpected candidate repository')
        if 'testing_only' in entry and not isinstance(entry['testing_only'], bool):
            raise ValueError('testing_only must be a boolean')
        follow = entry.get('follow_source_feed')
        if follow is not None and (REVIEWED_SHARED_TESTING.get(name) != entry['repository']
                or follow != 'https://raw.githubusercontent.com/' + entry['repository'] + '/testing/pluginmaster.json'
                or not entry.get('testing_only')):
            raise ValueError('Unreviewed automatic testing source')
        candidate = entry.get('candidate')
        shared_testing = (REVIEWED_SHARED_TESTING.get(name) == entry['repository']
                          and entry.get('testing_only') and candidate is not None and re.fullmatch(
                              re.escape('https://github.com/' + entry['repository']) + r'/releases/download/v\d+\.\d+\.\d+\.\d+/pluginmaster\.json', candidate))
        if candidate is not None and not shared_testing and not re.fullmatch(
                re.escape('https://github.com/' + entry['repository'] + '/releases/download/testing-v') +
                r'\d+\.\d+\.\d+\.\d+/testing-release\.json', candidate):
            raise ValueError('Candidate must reference an immutable testing release')
        extra = entry.get('stable_feed')
        if extra is not None and (name != 'RotationSolver' or extra !=
                'https://raw.githubusercontent.com/FFXIV-CombatReborn/CombatRebornRepo/main/pluginmaster.json'):
            raise ValueError('Unreviewed additional stable source')


def overlay(stable, candidates):
    if not isinstance(stable, list) or not stable:
        raise ValueError('Expected stable entries')
    names = [entry['InternalName'] for entry in stable]
    if len(names) != len(set(names)):
        raise ValueError('Duplicate stable identities')
    result = copy.deepcopy(stable)
    for name, candidate in candidates.items():
        if name not in names or candidate['InternalName'] != name:
            raise ValueError('Candidate identity missing or changed')
        entry = next(item for item in result if item['InternalName'] == name)
        if entry.get('IsTestingExclusive'):
            raise ValueError('Expected an ordinary stable identity')
        if version(candidate['AssemblyVersion']) <= version(entry['AssemblyVersion']):
            continue
        if not isinstance(candidate['DalamudApiLevel'], int) or candidate['DalamudApiLevel'] < 1:
            raise ValueError('Invalid testing API level')
        entry.update(TestingAssemblyVersion=candidate['AssemblyVersion'],
                     TestingDalamudApiLevel=candidate['DalamudApiLevel'],
                     DownloadLinkTesting=candidate['DownloadLinkTesting'])
    return result


def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'kaldigo-DalamudPlugins-testing'})
    # Aetherform embeds the verified overlay catalogue; keep its larger package
    # bounded without raising the limit for other plugins or manifest files.
    limit = 128 * 1024 * 1024
    if url.startswith('https://github.com/kaldigo/FFXIVAetherform/releases/download/testing-v') and url.endswith('/Aetherform.zip'):
        limit = 256 * 1024 * 1024
    with urllib.request.urlopen(request, timeout=45) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Unexpected artifact size')
    return data


def verify_candidate(name, registration, read=fetch):
    location = registration['candidate']
    candidate = json.loads(read(location))
    base = location.rsplit('/', 1)[0]
    shared_testing = (location.endswith('/pluginmaster.json') and name in REVIEWED_SHARED_TESTING
                      and REVIEWED_SHARED_TESTING[name] == registration.get('repository'))
    if shared_testing:
        if not isinstance(candidate, list) or len(candidate) != 1 or not candidate[0].get('IsTestingExclusive'):
            raise ValueError('Expected exactly one testing-only source entry')
        candidate = candidate[0]
    tag_version = base.rsplit('/v' if shared_testing else '/testing-v', 1)[1]
    expected = base + '/' + name + '.zip'
    if candidate['InternalName'] != name or candidate['AssemblyVersion'] != tag_version or candidate['DownloadLinkTesting'] != expected:
        raise ValueError('Candidate manifest differs from registered identity/version/artifact')
    archive = read(expected)
    if read(base + '/SHA256SUMS.txt').decode().split() != [hashlib.sha256(archive).hexdigest(), name + '.zip']:
        raise ValueError('Candidate checksum mismatch')
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        if zipped.testzip() or name + '.dll' not in zipped.namelist():
            raise ValueError('Invalid candidate archive')
        packaged = json.loads(zipped.read(name + '.json'))
        if any(packaged.get(key) != candidate.get(key) for key in ['InternalName', 'AssemblyVersion', 'DalamudApiLevel']):
            raise ValueError('Packaged identity/version/API differs')
        if any(packaged.get(key) != expected for key in ['DownloadLinkInstall', 'DownloadLinkUpdate', 'DownloadLinkTesting']):
            raise ValueError('Packaged links differ from immutable artifact')
    return candidate


def refresh_followed_sources(config, read=fetch, warn=print):
    validate_config(config)
    for name, registration in config['plugins'].items():
        source = registration.get('follow_source_feed')
        if not source:
            continue
        try:
            entries = json.loads(read(source))
            if not isinstance(entries, list) or len(entries) != 1:
                raise ValueError('Expected one source entry')
            entry = entries[0]
            if entry.get('InternalName') != name or not entry.get('IsTestingExclusive'):
                raise ValueError('Source identity or testing channel changed')
            selected = version(entry['AssemblyVersion'])
            current = registration.get('candidate')
            if current and selected <= version(current.rsplit('/v', 1)[1].split('/')[0]):
                continue
            expected = f"https://github.com/{registration['repository']}/releases/download/v{entry['AssemblyVersion']}/{name}.zip"
            if entry.get('DownloadLinkTesting') != expected:
                raise ValueError('Source does not point to its immutable fork release')
            proposal = dict(registration, candidate=expected.rsplit('/', 1)[0] + '/pluginmaster.json')
            verify_candidate(name, proposal, read)
            registration['candidate'] = proposal['candidate']
        except Exception as error:
            warn(f'Keeping previous testing candidate for {name}: {error}')


def compose_channels(stable, config, verify=verify_candidate, warn=print):
    validate_config(config)
    candidates = {}
    exclusive = []
    for name, registration in config['plugins'].items():
        if not registration.get('candidate'):
            continue
        try:
            candidate = verify(name, registration)
            if not isinstance(candidate.get('DalamudApiLevel'), int) or candidate['DalamudApiLevel'] < 1:
                raise ValueError('Invalid testing API level')
            if registration.get('testing_only'):
                if any(entry['InternalName'] == name for entry in stable):
                    raise ValueError('Testing-only identity also has a stable source')
                candidate = dict(candidate, IsTestingExclusive=True,
                                 TestingAssemblyVersion=candidate['AssemblyVersion'],
                                 TestingDalamudApiLevel=candidate['DalamudApiLevel'],
                                 DownloadLinkInstall=candidate['DownloadLinkTesting'],
                                 DownloadLinkUpdate=candidate['DownloadLinkTesting'])
                exclusive.append(candidate)
            else:
                candidates[name] = candidate
        except Exception as error:
            # A failed testing-only release is omitted; existing stable channels still refresh.
            warn(f'Testing candidate unavailable for {name}; not advertising it: {error}')
    return overlay(stable, candidates) + exclusive
