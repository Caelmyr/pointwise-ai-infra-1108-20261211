"""Permit request, use, and completion on the real fixture state."""
from ..hydraulic.service import compute
from ..wire import Refusal, decide, lookup, name, number, object_of
from .policy import Application, MODES, aggregate, evaluate, owner, stage


def evidence(book, application):
    live = compute(book)
    reading = lookup(live['wells'],application.well,'well')
    fitting = book['fitting']
    reason = evaluate(application.mode,reading['depth'],application.threshold,fitting['insert'])
    return {'status':'refused' if reason else 'issued','reason':reason,'reading':reading,
            'revision':fitting['revision'],'surface':live['surface'],**application.wire()}


def issue(book,body):
    request = Application.parse(body)
    prior = book['permits'].get(request.permit)
    if prior:
        if any(prior[k]!=value for k,value in request.wire().items()):
            raise Refusal('permit identifier belongs to a different application')
        return {**prior,'status':stage(prior)}
    result = evidence(book,request)
    if result['status']=='issued':
        book['permits'][request.permit] = {**result,'began':None,'completed':None}
    return result


def by_id(book, identifier):
    return lookup(book['permits'],identifier,'permit')


def read(book,body):
    object_of(body,('permit',))
    ticket = by_id(book,name(body['permit'],'permit'))
    return {**ticket,'status':stage(ticket)}


def start(book,body):
    object_of(body,('permit','station','operator'))
    ticket = by_id(book,name(body['permit'],'permit'))
    station = name(body['station'],'station')
    operator = name(body['operator'],'operator')
    owner(ticket,station)
    if ticket['began'] is not None:
        if ticket['began']['operator'] != operator:
            raise Refusal('permit is already assigned to a different operator')
        return {**ticket,'status':stage(ticket)}
    if book['fitting']['revision'] != ticket['revision']:
        raise Refusal('fixture changed after permit issue')
    if any(entry['began'] and not entry['completed'] for entry in book['permits'].values()):
        raise Refusal('another operation already occupies the tray')
    ticket['began'] = {'operator':operator,'station':station}
    return {**ticket,'status':stage(ticket)}


def finish(book,body):
    object_of(body,('permit','station','operator','observed'))
    ticket = by_id(book,name(body['permit'],'permit'))
    station = name(body['station'],'station')
    owner(ticket,station)
    operator = name(body['operator'],'operator')
    if ticket['began'] != {'operator':operator,'station':station}:
        raise Refusal('operation can be completed only by its starting operator')
    result = {'operator':operator,'observed':number(body['observed'],'observed depth',0,65535)}
    if ticket['completed'] is not None and ticket['completed'] != result:
        raise Refusal('completion has already been filed with another observation')
    ticket['completed'] = result
    return {**ticket,'status':stage(ticket)}


def ledger(book,body):
    object_of(body,(),('station','mode'))
    station = name(body['station'],'station') if 'station' in body else None
    mode = decide(body['mode'],MODES,'mode') if 'mode' in body else None
    relevant = [{**record,'status':stage(record)} for _,record in sorted(book['permits'].items())
                if (station is None or record['station']==station) and (mode is None or record['mode']==mode)]
    return {'permits':relevant,'counts':aggregate(relevant)}


def preview(book,body):
    request=Application.parse(body)
    return evidence(book,request)


def readiness(book,body):
    object_of(body,('permit','station'))
    ticket=by_id(book,name(body['permit'],'permit'))
    owner(ticket,name(body['station'],'station'))
    stage_name=stage(ticket)
    blockers=[]
    if stage_name=='issued':
        if ticket['revision']!=book['fitting']['revision']:
            blockers.append('fixture-changed')
        if any(item['began'] and not item['completed'] for item in book['permits'].values()):
            blockers.append('fixture-occupied')
    else:
        blockers.append(stage_name)
    return {'permit':ticket['permit'],'ready':not blockers,'blockers':blockers,
            'issued_revision':ticket['revision'],'live_revision':book['fitting']['revision']}


def operator_log(book,body):
    object_of(body,('operator',),('station',))
    operator=name(body['operator'],'operator')
    station=name(body['station'],'station') if 'station' in body else None
    records=[]
    for ticket in book['permits'].values():
        if ticket['began'] is None or ticket['began']['operator']!=operator:
            continue
        if station is not None and ticket['station']!=station:
            continue
        completion=ticket['completed']
        records.append({'permit':ticket['permit'],'station':ticket['station'],'well':ticket['well'],
                        'mode':ticket['mode'],'status':stage(ticket),'prediction':ticket['reading']['depth'],
                        'observation':completion['observed'] if completion else None})
    return {'operator':operator,'operations':sorted(records,key=lambda row:row['permit'])}


def withdrawal_margin(book,body):
    object_of(body,('permit',))
    ticket=by_id(book,name(body['permit'],'permit'))
    predicted=ticket['reading']['depth']
    observed=ticket['completed']['observed'] if ticket['completed'] else None
    threshold=ticket['threshold']
    sign=1 if ticket['mode']=='soak' else -1
    return {'permit':ticket['permit'],'stage':stage(ticket),'threshold':threshold,
            'predicted_margin':sign*(predicted-threshold),
            'observed_margin':sign*(observed-threshold) if observed is not None else None}


def shift_capacity(book,body):
    object_of(body,('station',))
    station=name(body['station'],'station')
    revision=book['fitting']['revision']
    count={'used':0,'available':0,'expired':0,'in_progress':0}
    for ticket in book['permits'].values():
        if ticket['station']!=station:
            continue
        status=stage(ticket)
        label='used' if status=='completed' else 'in_progress' if status=='running' else (
            'available' if ticket['revision']==revision else 'expired')
        count[label]+=1
    return {'station':station,'revision':revision,'permits':count}
