"""Actual MongoDB keyset/index and core readiness checks; no monitor or final F6."""
from datetime import datetime,timezone
from uuid import UUID
import pytest
from test_url_flow import create,validate

pytestmark=pytest.mark.integration


def test_real_link_pages_and_indexed_order(stack):
    stamp=datetime(2026,1,1,tzinfo=timezone.utc)
    async def seed(db):
        await db.links.insert_many([{'_id':f'T{i:07d}','original_url':'https://example.org/pagination','created_at':stamp} for i in range(105)])
    stack.database(seed)
    seen=[];cursor=None
    while True:
        r=stack.request('GET','/api/v1/links',params={'limit':100,**({'cursor':cursor} if cursor else {})})
        assert r.status_code==200;validate('link_page',r.json())
        seen += [x['code'] for x in r.json()['items']]
        cursor=r.json()['next_cursor']
        if cursor is None:break
    assert len(seen)==len(set(seen)) and all(f'T{i:07d}' in seen for i in range(105))
    assert [x for x in seen if x.startswith('T') and x[1:].isdigit()]==[f'T{i:07d}' for i in range(104,-1,-1)]
    async def indexes(db):
        links=await db.links.index_information();jobs=await db.report_jobs.index_information()
        assert 'links_created_id_desc' in links
        assert 'reports_requested_id_desc' in jobs and 'reports_code_requested_id_desc' in jobs
        for collection,query,sort,index in [('links',{}, {'created_at':-1,'_id':-1},'links_created_id_desc'),
                ('report_jobs',{}, {'requested_at':-1,'_id':-1},'reports_requested_id_desc'),
                ('report_jobs',{'code':'Ab3dE9xZ'}, {'requested_at':-1,'_id':-1},'reports_code_requested_id_desc')]:
            plan=await db.command('explain',{'find':collection,'filter':query,'sort':sort,'limit':21,'collation':{'locale':'simple'}},verbosity='queryPlanner')
            winning=plan['queryPlanner']['winningPlan']
            assert index in str(winning),winning
            stack.evidence['observations'].setdefault('query_plans',{})[index]=winning
    stack.database(indexes)


def test_real_report_filter_pages(stack):
    code=create(stack)['code'];stamp=datetime(2026,1,1,tzinfo=timezone.utc)
    async def seed(db):
        await db.report_jobs.insert_many([{'_id':str(UUID(int=1000+i,version=4)),'job_id':str(UUID(int=1000+i,version=4)),
            'code':code,'status':'pending','requested_at':stamp,'updated_at':stamp} for i in range(3)])
    stack.database(seed)
    first=stack.request('GET','/api/v1/reports',params={'code':code,'limit':2}).json();validate('report_page',first)
    second=stack.request('GET','/api/v1/reports',params={'code':code,'cursor':first['next_cursor']}).json()
    assert len(first['items'])==2 and len(second['items'])==1
    assert stack.request('GET','/api/v1/reports',params={'cursor':first['next_cursor'],'code':'ZZZZZZZZ'}).status_code==422


def test_real_core_health_and_dependency_outages(stack):
    for service,key in [('rabbitmq','rabbitmq'),('mongodb-test','mongodb')]:
        before=stack.request('GET','/readyz');assert before.status_code==200;validate('readiness',before.json())
        stack.dc('stop','--timeout','10',service)
        try:
            assert stack.request('GET','/healthz').status_code==200
            response=stack.request('GET','/readyz');assert response.status_code==503;validate('readiness',response.json())
            assert response.json()['dependencies'][key]['status']=='down'
        finally:
            stack.recover(service)
        assert stack.request('GET','/readyz').status_code==200
