"""Run real browser journeys against an isolated Docker stack, then dispose only it."""
from datetime import datetime,timedelta,timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from preview_frontend import load_stack

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'services/api'),str(ROOT/'tests/integration')]
from test_reports_flow import seed_completed


def main():
    stack=load_stack()(frontend=True)
    folder=ROOT/'logs/frontend';folder.mkdir(parents=True,exist_ok=True)
    environment=dict(os.environ,LINQO_BROWSER_URL=stack.base_url)
    def browser(stage):
        environment['LINQO_BROWSER_RESULT']='../logs/frontend/browser-'+stage.replace('|','-')+'.json'
        result=subprocess.run(['npm','run','test:e2e','--','--grep',('empty workspace is honest' if stage=='empty' else stage)],cwd=ROOT/'frontend',env=environment)
        if result.returncode:raise RuntimeError('Browser stage failed: '+stage)
    try:
        stack.start()
        browser('empty')
        links=[]
        destinations=['https://docs.python.org/3/','https://fastapi.tiangolo.com/','https://www.mongodb.com/docs/','https://www.rabbitmq.com/docs','https://github.com/vesta-12/Linqo','https://nginx.org/en/docs/','https://developer.mozilla.org/en-US/docs/Web','https://www.docker.com/']
        for i in range(23):
            response=stack.request('POST','/api/v1/links',json={'original_url':destinations[i%len(destinations)]+('#fixture-'+str(i))})
            assert response.status_code==201
            links.append(response.json())
        code=links[-1]['code'];counts=[4,8,6,13,9,17,11,23,18,29,22,33,27,41]
        days=[{'date':(datetime(2026,11,27)+timedelta(days=i)).strftime('%Y-%m-%d'),'clicks':n} for i,n in enumerate(counts)]
        async def seed(db):
            await db.link_totals.insert_one({'_id':code,'total_clicks':sum(counts),'last_processed_at':datetime(2026,12,10,0,0,1,tzinfo=timezone.utc)})
            await db.daily_counts.insert_many([dict(code=code,**day) for day in days])
        stack.database(seed)
        job=str(uuid4());assert stack.request('POST',f'/api/v1/links/{code}/reports',json={'format':'csv'},headers={'Idempotency-Key':job}).status_code==202
        csv=seed_completed(stack,job,code)
        meta={'code':code,'job':job,'clicks':sum(counts),'csv_sha256':hashlib.sha256(csv).hexdigest(),'url':stack.base_url,'fixture_origin':'TEST-SEEDED analytics and completed CSV; no Worker/function executed'}
        (folder/'fixture.json').write_text(json.dumps(meta,indent=2)+'\n')
        stack.evidence['observations']['frontend_fixtures']=meta
        environment['LINQO_BROWSER_FIXTURE']=json.dumps(meta)
        browser('journey|responsive')
        stack.dc('stop','--timeout','10','rabbitmq')
        try:browser('broker-down')
        finally:stack.recover('rabbitmq')
        stack.dc('stop','--timeout','10','mongodb-test')
        try:browser('database-down')
        finally:stack.recover('mongodb-test')
        assert stack.request('GET','/readyz').status_code==200
        print('PASS frontend browser stages and dependency recovery',flush=True)
    finally:
        stack.finish()


if __name__=='__main__':main()
