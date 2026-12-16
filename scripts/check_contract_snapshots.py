"""Verify test snapshots against immutable canonical Git contracts; no runtime mutation."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main():
    reference = json.loads((ROOT / 'tests/contracts/reference.json').read_text())
    revision = reference['revision']
    def source(path, digest):
        try:
            data = subprocess.check_output(['git','show',revision+':'+path],cwd=ROOT,stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError:
            raise SystemExit(f'Canonical Git object unavailable. Run: git fetch origin {revision}') from None
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit('Canonical source checksum mismatch: '+path)
        return data.decode()
    if reference.get('source_mode') == 'tracked':
        source('api/openapi.yaml',reference['original_openapi_sha256'])
        data = (ROOT/'api/openapi.yaml').read_bytes()
        if hashlib.sha256(data).hexdigest() != reference['openapi_sha256']:
            raise SystemExit('Tracked canonical OpenAPI checksum mismatch')
        api = yaml.safe_load(data)
    else:
        api = yaml.safe_load(source('api/openapi.yaml',reference['openapi_sha256']))
    original = source('api/messages.md', reference['original_messages_sha256'])
    data = (ROOT / 'api/messages.md').read_bytes()
    if hashlib.sha256(data).hexdigest() != reference['messages_sha256']:
        raise SystemExit('Tracked message contract checksum mismatch')
    messages = data.decode()
    # Revision 1.1 is a policy correction. Pin all five wire schemas and examples.
    pattern = r'### (Schema|Example): (\w+)\s+```json\s+(.*?)\s+```'
    blocks = re.findall(pattern, messages, re.S)
    if len(blocks) != 10 or blocks != re.findall(pattern, original, re.S):
        raise SystemExit('Wire contract drift from original revision')
    if f"Contract revision **{reference['messages_version']}**" not in messages:
        raise SystemExit('Unexpected message contract revision')
    def resolve(obj):
        if isinstance(obj,list): return [resolve(value) for value in obj]
        if not isinstance(obj,dict): return obj
        if '$ref' in obj:
            value = api
            for item in obj['$ref'].split('/')[1:]: value = value[item]
            return resolve(value)
        result = {key:resolve(value) for key,value in obj.items() if key not in ['nullable','discriminator']}
        return {'anyOf':[result,{'type':'null'}]} if obj.get('nullable') else result
    checked = []
    for schema,filename in [('Link','link'),('Error','error'),('Analytics','analytics'),
                            ('ReportJob','report_job'),('ReportAccepted','report_accepted'),('LinkPage','link_page'),('ReportPage','report_page'),('Liveness','liveness'),('Readiness','readiness')]:
        actual = json.loads((ROOT/'tests/contracts'/f'{filename}.json').read_text())
        if actual != resolve(api['components']['schemas'][schema]):
            raise SystemExit('FAIL snapshot drift: '+filename)
        checked.append(filename)
    for schema,filename in [('ClickEvent','click'),('ReportRequested','report_requested')]:
        expected = json.loads(re.search('### Schema: '+schema+r'\s+```json\s+(.*?)\s+```',messages,re.S).group(1))
        actual = json.loads((ROOT/'tests/contracts'/f'{filename}.json').read_text())
        if actual != expected: raise SystemExit('FAIL snapshot drift: '+filename)
        checked.append(filename)
    print(json.dumps({'status':'PASS','checked_at':datetime.now(timezone.utc).isoformat(),
                      'revision':revision,'snapshots':checked,'source_hashes_verified':True},indent=2))


if __name__ == '__main__':
    main()
