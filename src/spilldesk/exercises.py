"""Commissioning walkthrough, profile benchmarks, and field fault exercises."""
import math
from random import Random
import time
import tracemalloc

from .desk import perform
from .hydraulic import service as hydraulic
from .wire import Refusal, number


def invoke(store, tray, operation, **request):
    return perform(store,operation,{'tray':tray,'request':request})


def demo(store):
    def work(operation, **request):
        return invoke(store,'commission',operation,**request)

    work('tray-register',rows=3,columns=3,outlets=[[1,0]],wells={'vat':[1,2]},floor=0)
    work('scan-upload',scan='full',probe='probe',origin=[0,0],rows=[[8,8,8],[0,6,1],[8,8,8]])
    work('scan-seal',seal='commission-seal')
    source=work('profile-certify',report='base')
    work('order-issue',order='notch',report='base',author='mill',method='cut',cell=[1,1],destination=3,max_removal=4)
    work('order-approve',order='notch',supervisor='foreman')
    fitted=work('fixture-apply',order='notch',operator='mill')
    work('permit-issue',permit='first',well='vat',mode='drain',threshold=2,station='wash')
    work('permit-start',permit='first',station='wash',operator='operator')
    work('permit-finish',permit='first',station='wash',operator='operator',observed=2)
    slip=work('handoff-file',delivery='dispatch',permit='first',receiver='shipping',shift='morning')
    accepted=work('handoff-ack',delivery='dispatch',receiver='shipping',digest=slip['digest'],ack='stamp')
    ticket=work('permit-read',permit='first')
    return {'certificate':source,'fitted':fitted,'permit':ticket,'handoff':accepted}


def fixture_data(width, seed):
    generator = Random(seed)
    surface = {f'{r},{c}':generator.randint(0,32) for r in range(width) for c in range(width)}
    return surface, {f'0,{col}' for col in range(width)}


def bench(width, iterations):
    width=number(width,'width',3,128)
    iterations=number(iterations,'iterations',1,200)
    surface,outlets=fixture_data(width,42)
    fragments=[set(surface)]
    timings=[]
    tracemalloc.start()
    try:
        start=time.perf_counter()
        for _ in range(iterations):
            begin=time.perf_counter()
            solved=hydraulic.solve(surface,outlets,fragments)
            timings.append(time.perf_counter()-begin)
        duration=time.perf_counter()-start
        _,peak=tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    rank=math.ceil(0.95*iterations)-1
    return {'width':width,'cells':len(solved),'iterations':iterations,
            'p95_ms':round(1000*sorted(timings)[rank],5),
            'throughput_per_s':round(iterations/duration,2),'peak_bytes':peak}


def fuzz(store,count,seed):
    count=number(count,'iterations',1,200)
    rejected=0
    for index in range(count):
        tray=f'audit-{seed}-{index}' if seed>=0 else f'audit-n{abs(seed)}-{index}'
        surface,_=fixture_data(3,seed+index)
        matrix=[[surface[f'{r},{c}'] for c in range(3)] for r in range(3)]
        invoke(store,tray,'tray-register',rows=3,columns=3,outlets=[[1,0]],wells={'vat':[1,2]},floor=0)
        record={'scan':'whole','probe':'field','origin':[0,0],'rows':matrix}
        initial=invoke(store,tray,'scan-upload',**record)
        conflicting=[row.copy() for row in matrix]
        conflicting[2][2]+=1
        try:
            invoke(store,tray,'scan-upload',**{**record,'scan':'overlap','rows':conflicting})
        except Refusal as exc:
            if 'competing measurements' not in str(exc) and 'sealed' not in str(exc):
                raise
            rejected+=1
        else:
            raise Refusal('conflicting scan was unexpectedly stored')
        replay=invoke(store,tray,'scan-upload',**record)
        if not replay['replayed'] or replay['imprint']!=initial['imprint']:
            raise Refusal('scan receipt changed after conflicting tile')
        if len(invoke(store,tray,'scan-coverage')['scans'])!=1:
            raise Refusal('conflicting survey contaminated the coverage journal')
    return {'iterations':count,'seed':seed,'conflicts_rejected':rejected}
