"""Bind a completed permit to the receiver's shift and acknowledgement."""
from ..permit.service import by_id, ledger as permits
from ..hydraulic.flood import from_outlets
from ..tray.service import plan_for
from ..wire import Refusal, imprint, items, key, lookup, name, number, object_of
from .manifest import Delivery, contents, document, tally


def verify_start_basis(book, ticket):
    """Re-solve the minimax waterline on the surface frozen at actual start."""
    basis = ticket.get('start_basis')
    if not basis:
        return None
    plan = plan_for(book)
    point = key(plan.witness(ticket['well']))
    heights = basis['heights']
    if point not in heights:
        raise Refusal('start basis is missing the witness surface')
    levels = from_outlets(heights, {key(cell) for cell in plan.outlets})
    level = levels.get(point)
    height = heights[point]
    depth = None if level is None else level-height
    stored = basis.get('reading') or {}
    recomputed = {'cell':list(plan.witness(ticket['well'])), 'height':height,
                  'waterline':level, 'depth':depth,
                  'condition':'connected' if level is not None else 'isolated'}
    matches = (stored.get('height')==height and stored.get('waterline')==level
               and stored.get('depth')==depth and stored.get('condition')==recomputed['condition'])
    return {'recomputed':recomputed, 'archived':{k:stored.get(k) for k in
                                                ('height','waterline','depth','condition')},
            'matches':matches, 'surface':basis.get('surface'),
            'revision':basis.get('revision')}


def file_delivery(book,body):
    request = Delivery.parse(body)
    ticket = by_id(book,request.permit)
    drafted = document(book['tray'],request,ticket)
    current = book['handoffs'].get(request.delivery)
    if current is not None:
        if current['document'] != drafted['document']:
            raise Refusal('handoff name is already used by another delivery')
        return contents(current)
    if any(row['document']['permit']==request.permit for row in book['handoffs'].values()):
        raise Refusal('permit has already been handed off in this tray journal')
    book['handoffs'][request.delivery] = drafted
    return contents(drafted)


def acknowledge(book,body):
    object_of(body,('delivery','receiver','digest','ack'))
    record = lookup(book['handoffs'],name(body['delivery'],'delivery'),'delivery')
    if record['document']['receiver'] != name(body['receiver'],'receiver'):
        raise Refusal('delivery is assigned to a different receiver')
    if record['digest'] != body['digest'] or imprint(record['document'])!=record['digest']:
        raise Refusal('delivery digest disagrees with its contents')
    ack = name(body['ack'],'acknowledgement')
    if record['acknowledgement'] is not None and record['acknowledgement'] != ack:
        raise Refusal('delivery has already received a different acknowledgement')
    record['acknowledgement'] = ack
    return contents(record)


def read(book,body):
    object_of(body,('delivery',))
    return contents(lookup(book['handoffs'],name(body['delivery'],'delivery'),'delivery'))


def ledger(book,body):
    object_of(body,(),('shift','receiver'))
    shift = name(body['shift'],'shift') if 'shift' in body else None
    receiver = name(body['receiver'],'receiver') if 'receiver' in body else None
    rows = [contents(row) for _,row in sorted(book['handoffs'].items())
            if (shift is None or row['document']['shift']==shift)
            and (receiver is None or row['document']['receiver']==receiver)]
    return {'deliveries':rows,'summary':tally(rows)}


def pending(book,body):
    object_of(body,(),('station',))
    tickets = permits(book,body)['permits']
    delivered = {row['document']['permit'] for row in book['handoffs'].values()}
    unfinished = [ticket['permit'] for ticket in tickets if ticket['status']=='completed' and ticket['permit'] not in delivered]
    return {'ready_to_deliver':unfinished,
            'awaiting_receiver':[key for key,row in sorted(book['handoffs'].items()) if row['acknowledgement'] is None
                                 and ('station' not in body or body['station']==row['document']['station'])]}


def compare(book,body):
    object_of(body,('earlier','later'))
    earlier = read(book,{'delivery':body['earlier']})['document']
    later = read(book,{'delivery':body['later']})['document']
    if (earlier['well'],earlier['mode']) != (later['well'],later['mode']):
        raise Refusal('comparison requires the same well and operation mode')
    return {'earlier':earlier['delivery'],'later':later['delivery'],'same_surface':earlier['surface']==later['surface'],
            'observed_change':later['observed']-earlier['observed'],
            'predicted_change':later['predicted']-earlier['predicted']}


def audit(book,body):
    object_of(body,('delivery',))
    filed=read(book,body)
    material=filed['document']
    ticket=by_id(book,material['permit'])
    request=Delivery.parse({key:material[key] for key in ('delivery','permit','receiver','shift')})
    rebuilt=document(book['tray'],request,ticket)
    trusted=rebuilt['document']==material and rebuilt['digest']==filed['digest']
    live_revision=book['fitting']['revision']
    historical=ticket['revision']!=live_revision
    start_verification=verify_start_basis(book,ticket)
    return {'delivery':request.delivery,'verified':trusted,'acknowledged':filed['acknowledgement'] is not None,
            'revision':ticket['revision'],'surface':ticket['surface'],'historical_fixture':historical,
            'start_basis':start_verification}


def shift_sheet(book,body):
    object_of(body,('shift',))
    shift=name(body['shift'],'shift')
    report=ledger(book,{'shift':shift})
    desks={}
    for record in report['deliveries']:
        item=record['document']
        station=desks.setdefault(item['station'],{'submitted':[],'received':[],'witnesses':set()})
        target='received' if record['acknowledgement'] is not None else 'submitted'
        station[target].append(item['delivery'])
        station['witnesses'].add(item['well'])
    for station in desks.values():
        station['witnesses']=sorted(station['witnesses'])
    return {'shift':shift,'stations':desks,'summary':report['summary']}


def result_book(book,body):
    object_of(body,('well',),('shift',))
    well=name(body['well'],'well')
    shift=name(body['shift'],'shift') if 'shift' in body else None
    records=[]
    for entry in book['handoffs'].values():
        item=entry['document']
        if item['well']!=well or shift is not None and item['shift']!=shift:
            continue
        records.append({'delivery':item['delivery'],'surface':item['surface'],
                        'mode':item['mode'],'depth':item['observed'],'accepted':entry['acknowledgement'] is not None})
    return {'well':well,'shift':shift,'readings':sorted(records,key=lambda row:row['delivery'])}


def receiving_queue(book,body):
    object_of(body,('receiver',))
    receiver=name(body['receiver'],'receiver')
    report=ledger(book,{'receiver':receiver})
    waiting=[row['document']['delivery'] for row in report['deliveries'] if row['acknowledgement'] is None]
    return {'receiver':receiver,'waiting':waiting,'signed':report['summary']['acknowledged']}


def reopen_receipts(book,body):
    object_of(body,('deliveries',))
    labels=[name(label,'delivery') for label in items(body['deliveries'],'deliveries',limit=128)]
    if len(labels)!=len(set(labels)):
        raise Refusal('deliveries must name distinct receipts')
    observed=[]
    for label in labels:
        row=audit(book,{'delivery':label})
        entry=read(book,{'delivery':label})
        observed.append({'delivery':label,'digest':entry['digest'],'verified':row['verified'],
                         'receiver':entry['document']['receiver'],'status':entry['status']})
    return {'receipts':observed,'all_verified':all(item['verified'] for item in observed)}


def deviations(book,body):
    object_of(body,('shift','minimum'))
    minimum=number(body['minimum'],'depth deviation',0,65535)
    report=ledger(book,{'shift':body['shift']})
    marked=[]
    for item in report['deliveries']:
        content=item['document']
        difference=content['observed']-content['predicted']
        if abs(difference)>=minimum:
            marked.append({'delivery':content['delivery'],'well':content['well'],'difference':difference,
                           'mode':content['mode'],'status':item['status']})
    return {'shift':body['shift'],'minimum':minimum,'deviations':marked}
