"""Judge's reproductions on the isolated stack linqo-j."""
import collections, json, subprocess, sys, threading, time, urllib.request, urllib.error
from uuid import uuid4
B='http://127.0.0.1:18080'; P='linqo-j'
class N(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a): return None
O=urllib.request.build_opener(urllib.request.ProxyHandler({}),N)
def call(u,body=None,t=20,**h):
    s=time.time()
    try:
        r=O.open(urllib.request.Request(B+u,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json',**h}),timeout=t); return r.status,r.read(),time.time()-s
    except urllib.error.HTTPError as e: return e.code,e.read(),time.time()-s
    except Exception as e: return type(e).__name__,b'',time.time()-s
def d(*a): return subprocess.run(['docker',*a],capture_output=True,text=True).stdout.strip()
def c(n): return f'{P}-{n}-1'
def queues():
    o=d('exec',c('rabbitmq'),'rabbitmqctl','-q','list_queues','-p','linqo','name','messages')
    return {l.split()[0].split('.')[1]:int(l.split()[1]) for l in o.splitlines() if l.startswith('linqo.')}
def link(): return json.loads(call('/api/v1/links',{'original_url':'https://example.com/jury'})[1])['code']
def total(k): return json.loads(call(f'/api/v1/links/{k}/analytics')[1]).get('total_clicks')
def report(k):
    i=str(uuid4()); return i,call(f'/api/v1/links/{k}/reports',{'format':'csv'},**{'Idempotency-Key':i})[0]
def rs(i): return json.loads(call('/api/v1/reports/'+i)[1] or b'{}').get('status')
def status():
    j=json.loads(call('/api/v1/status')[1] or b'{}'); return j.get('status'),{x['name']:x['status'] for x in j.get('components',[]) if x['status']!='up'}
def healthy(limit=150):
    e=time.time()+limit
    while time.time()<e:
        try:
            if status()[0]=='up': return True
        except Exception: pass
        time.sleep(2)
    return False
def load(path,seconds,rate=10):
    res=[]; ts=[]
    def one(t): r=call(path,t=15); res.append((t,r[0],r[2]))
    z=time.time()
    while time.time()-z<seconds:
        x=threading.Thread(target=one,args=(time.time()-z,)); x.start(); ts.append(x); time.sleep(1/rate)
    [x.join() for x in ts]; return res
def summ(r): return dict(collections.Counter(str(x[1]) for x in r)),'max %.1fs'%max(x[2] for x in r)
def e_report_blip():
    k=link(); d('stop','-t','2',c('report-generator')); i,s=report(k); time.sleep(12); d('start',c('report-generator')); time.sleep(60)
    print('function down 12s: accepted',s,'-> final',rs(i),'queues',queues())
def e_report_flood():
    k=link(); d('pause',c('report-generator')); ids=[report(k)[0] for _ in range(10)]
    for _ in range(6): time.sleep(30); print('  frozen function, queues',queues(),flush=True)
    d('unpause',c('report-generator')); time.sleep(150); print('flood: states',collections.Counter(rs(i) for i in ids),'queues',queues())
def e_burst():
    k=link()
    for n in (50,200,500):
        res=[]; g=threading.Barrier(n)
        def one(): g.wait(); r=call('/r/'+k,t=20); res.append((0,r[0],r[2]))
        ts=[threading.Thread(target=one) for _ in range(n)]; [t.start() for t in ts]; [t.join() for t in ts]; print('  burst',n,summ(res),flush=True); time.sleep(8)
    time.sleep(15); print('burst: total counted',total(k),'status',status())
def e_pause_api():
    k=link(); L=f'/api/v1/links/{k}'; T=threading.Timer(5,lambda:d('pause',c('api-1'))); T.start(); r=load(L,45); st=status(); d('unpause',c('api-1'))
    print('frozen API: ',summ([x for x in r if x[0]>5]),'status',st)
def prim():
    return d('exec',c('mongo1'),'mongosh','--quiet','--eval','db.hello().primary').split(':')[0]
def e_pause_primary():
    k=link(); p=prim(); t=threading.Timer(5,lambda:d('pause',c(p))); t.start(); r=load(f'/api/v1/links/{k}',60,5); d('unpause',c(p))
    bad=[x[0]-5 for x in r if x[1]!=200]; print('frozen primary',p,summ(r),'failures from %.1f to %.1f s'%(min(bad),max(bad)) if bad else 'no failures'); print('  recovered',healthy())
def e_two_mongo():
    k=link(); p=prim(); v=[m for m in ('mongo1','mongo2','mongo3') if m!=p]
    [d('kill',c(m)) for m in v]; time.sleep(15); r=[call(f'/api/v1/links/{k}')[0],call('/api/v1/links',{'original_url':'https://example.com/z'})[0],call('/r/'+k)[0]]; print('two members lost: read/create/redirect',r,status()); [d('start',c(m)) for m in v]; z=time.time(); print('  recovered',healthy(),'%.0fs'%(time.time()-z),'link still there',call(f'/api/v1/links/{k}')[0])
def e_pause_rabbit():
    k=link(); d('pause',c('rabbitmq')); z=time.time(); print('  redirect',call('/r/'+k)[0::2],'create',call('/api/v1/links',{'original_url':'https://example.com/z'})[0])
    seen=None
    while time.time()-z<120:
        s=status()[1].get('worker','up')
        if s!=seen: print('  %.0fs worker shown as'%(time.time()-z),s,flush=True); seen=s
        time.sleep(3)
    d('unpause',c('rabbitmq')); z=time.time(); print('frozen broker: recovered',healthy(),'%.0fs'%(time.time()-z),'redirect',call('/r/'+k)[0]); time.sleep(20); print('  counted',total(k))
def e_topology():
    k=link(); d('exec',c('rabbitmq'),'rabbitmqctl','-q','delete_queue','-p','linqo','linqo.clicks.v1'); time.sleep(3); print('clicks queue gone: redirect',call('/r/'+k)[0],end=' '); d('restart',c('api-1'),c('api-2'),c('worker')); time.sleep(35); print('after restarting api+worker',call('/r/'+k)[0],status())
def e_clicks_outage():
    k=link(); d('pause',c('worker')); codes=[call('/r/'+k)[0] for _ in range(8)]; print('  confirmed',codes.count(302),'dead before',queues().get('dead'))
    ms=['mongo1','mongo2','mongo3']; ts=[threading.Thread(target=d,args=('stop','-t','2',c(m))) for m in ms]; [t.start() for t in ts]; [t.join() for t in ts]; d('unpause',c('worker'))
    for _ in range(6): time.sleep(30); print('  ',queues(),flush=True)
    [d('start',c(m)) for m in ms]; z=time.time(); print('  recovered',healthy())
    while time.time()-z<90 and total(k)!=8: time.sleep(2)
    print('three-minute MongoDB outage: counted',total(k),'of 8, %.0fs after restart'%(time.time()-z),'queues',queues())
def e_minio_outage():
    k=link(); d('stop','-t','2',c('minio')); i,s=report(k); time.sleep(40); d('start',c('minio')); z=time.time()
    while time.time()-z<120 and rs(i) not in ('completed','failed'): time.sleep(2)
    print('MinIO down 40s: accepted',s,'-> final',rs(i),'%.0fs after restart'%(time.time()-z))
if __name__=='__main__':
    for n in sys.argv[1:]:
        print('##',n,time.strftime('%H:%M:%S'),flush=True)
        try: globals()['e_'+n]()
        except Exception as e: print('ERR',type(e).__name__,e)
        for s in ('report-generator','api-1','mongo1','mongo2','mongo3','rabbitmq'): d('unpause',c(s))
        print('-- healthy again:',healthy(),flush=True)
