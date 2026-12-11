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


def field_check(book, ticket):
    """Re-check a filed ticket's own approval conditions on the live assembly.

    Authorization follows the post-assembly field readback, not the revision
    number alone: a fixture move is accepted at start only when the current
    surface still satisfies the threshold/mode/insert conditions frozen on
    the ticket.  The complete effective surface and reading are returned so
    the actual start basis can be archived and later re-audited.
    """
    live = compute(book)
    reading = lookup(live['wells'],ticket['well'],'well')
    fitting = book['fitting']
    reason = evaluate(ticket['mode'],reading['depth'],ticket['threshold'],fitting['insert'])
    return {'ok':reason is None,'reason':reason,'reading':reading,
            'surface':live['surface'],'heights':live['heights'],
            'revision':fitting['revision'],
            'insert':dict(fitting['insert']) if fitting['insert'] is not None else None}


def start_basis_of(check, ticket):
    return {'revision':check['revision'],'issued_revision':ticket['revision'],
            'surface':check['surface'],'heights':check['heights'],
            'reading':check['reading'],'mode':ticket['mode'],
            'threshold':ticket['threshold'],'reason':None}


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
    if any(entry['began'] and not entry['completed'] for entry in book['permits'].values()):
        raise Refusal('another operation already occupies the tray')
    check = field_check(book,ticket)
    if not check['ok']:
        reading = check['reading']
        depth = None if reading['depth'] is None else reading['depth']
        raise Refusal(
            f"permit {ticket['permit']} cannot start on the current field readback: "
            f"{check['reason']} (measured depth {depth}, ticket limit {ticket['threshold']})")
    ticket['began'] = {'operator':operator,'station':station}
    ticket['start_basis'] = start_basis_of(check,ticket)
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
    start_check=None
    if stage_name=='issued':
        if any(item['began'] and not item['completed'] for item in book['permits'].values()):
            blockers.append('fixture-occupied')
        else:
            check=field_check(book,ticket)
            start_check={key:value for key,value in check.items() if key!='heights'}
            if not check['ok']:
                blockers.append(f"condition-{check['reason']}")
    else:
        blockers.append(stage_name)
    return {'permit':ticket['permit'],'ready':not blockers,'blockers':blockers,
            'issued_revision':ticket['revision'],'live_revision':book['fitting']['revision'],
            'revision_changed':ticket['revision']!=book['fitting']['revision'],
            'start_check':start_check}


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
