"""Authorize and query physical rework orders before a technician fits them."""
from ..hydraulic.service import measure, read_report
from ..tray.service import tool_access
from ..wire import Refusal, decide, imprint, lookup, name, object_of
from .instruction import Instruction, clearance, details, status


def issue(book, body):
    instruction = Instruction.parse(body)
    report = read_report(book,{'report':instruction.report})
    if report['state'] != 'reference':
        raise Refusal('work orders need a report on the certified reference')
    position = {'cell':list(instruction.cell)}
    access = tool_access(book,position)
    baseline = measure(book,{**position,'state':'reference'})['height']
    distance = instruction.check_range(baseline,access['floor'])
    material = {'instruction':instruction.wire(),'baseline':baseline, 'certificate':imprint(report),
                'travel':distance,'approved':None,'cancelled':None}
    stored = book['orders'].setdefault(instruction.identifier,material)
    if stored['instruction'] != material['instruction'] or stored['certificate'] != material['certificate']:
        raise Refusal('work order name already belongs to a different instruction')
    return details(stored,book['fitting'])


def entry_for(book, identifier):
    return lookup(book['orders'],identifier,'work order')


def approve(book, body):
    object_of(body,('order','supervisor'))
    entry = entry_for(book,name(body['order'],'order'))
    supervisor = name(body['supervisor'],'supervisor')
    if entry['instruction']['author'] == supervisor:
        raise Refusal('technician and approving supervisor must be distinct')
    if entry['cancelled'] is not None:
        raise Refusal('a cancelled order cannot be approved')
    if entry['approved'] is not None and entry['approved'] != supervisor:
        raise Refusal('a different supervisor already approved this order')
    entry['approved'] = supervisor
    return details(entry,book['fitting'])


def cancel(book, body):
    object_of(body,('order','reason'))
    entry = entry_for(book,name(body['order'],'order'))
    reason = name(body['reason'],'reason')
    if status(entry,book['fitting']) == 'fitted':
        raise Refusal('fitted orders cannot be cancelled')
    if entry['cancelled'] is not None and entry['cancelled'] != reason:
        raise Refusal('the order already has a cancellation reason')
    entry['cancelled'] = reason
    return details(entry,book['fitting'])


def get(book, body):
    object_of(body,('order',))
    entry = entry_for(book,name(body['order'],'order'))
    return details(entry,book['fitting'])


def ready(book, identifier):
    entry = entry_for(book,identifier)
    if entry['approved'] is None or entry['cancelled'] is not None:
        raise Refusal('work order is not approved for fitting')
    return Instruction.parse(entry['instruction']),entry


def ledger(book, body):
    object_of(body,(),('status',))
    selected = decide(body['status'],('waiting','approved','cancelled','fitted'),'status') if 'status' in body else None
    rows = [details(entry,book['fitting']) for _,entry in sorted(book['orders'].items())]
    return {'orders':[row for row in rows if selected is None or row['status']==selected]}


def clearance_report(book,body):
    object_of(body,('order',))
    entry = entry_for(book,name(body['order'],'order'))
    permit = tool_access(book,{'cell':entry['instruction']['cell']})
    return {'order':entry['instruction']['order'],**clearance(entry,permit['floor'])}


def stock_sheet(book,body):
    object_of(body,('report',),('method',))
    report=read_report(book,{'report':body['report']})
    wanted=decide(body['method'],('cut','insert'),'method') if 'method' in body else None
    quoted=[]
    for identifier,entry in sorted(book['orders'].items()):
        instruction=entry['instruction']
        if instruction['report']!=report['report'] or wanted is not None and instruction['method']!=wanted:
            continue
        quoted.append({'order':identifier,'cell':instruction['cell'],'method':instruction['method'],
                       'status':status(entry,book['fitting']),'travel':entry['travel'],
                       'max_removal':instruction['max_removal'],'author':instruction['author']})
    return {'report':report['report'],'certificate':imprint(report),'orders':quoted}


def compare(book,body):
    object_of(body,('first','second'))
    first=entry_for(book,name(body['first'],'first order'))
    second=entry_for(book,name(body['second'],'second order'))
    options=[first['instruction'],second['instruction']]
    return {'orders':[item['order'] for item in options],
            'shares_certificate':first['certificate']==second['certificate'],
            'shares_cell':options[0]['cell']==options[1]['cell'],
            'travel_difference':second['travel']-first['travel'],
            'permanent_orders':[item['order'] for item in options if item['method']=='cut']}


def operator_queue(book,body):
    object_of(body,('operator',))
    operator=name(body['operator'],'operator')
    states={'waiting':[],'approved':[],'fitted':[],'cancelled':[]}
    for identifier,entry in sorted(book['orders'].items()):
        if entry['instruction']['author']==operator:
            states[status(entry,book['fitting'])].append(identifier)
    return {'operator':operator,'orders':states}


def approval_check(book,body):
    object_of(body,('order',))
    entry=entry_for(book,name(body['order'],'order'))
    source=read_report(book,{'report':entry['instruction']['report']})
    return {'order':entry['instruction']['order'],'approved':entry['approved'] is not None,
            'certificate_matches':entry['certificate']==imprint(source),
            'live_status':status(entry,book['fitting'])}


def supervisor_sheet(book,body):
    object_of(body,('supervisor',),('report',))
    supervisor=name(body['supervisor'],'supervisor')
    report=name(body['report'],'report') if 'report' in body else None
    docket=[]
    for identifier,entry in sorted(book['orders'].items()):
        reference=entry['instruction']['report']
        if entry['approved']==supervisor and (report is None or reference==report):
            docket.append({'order':identifier,'author':entry['instruction']['author'],'report':reference,
                           'status':status(entry,book['fitting'])})
    return {'supervisor':supervisor,'orders':docket}


def tooling_conflicts(book,body):
    object_of(body,())
    grouped={}
    for identifier,entry in sorted(book['orders'].items()):
        if status(entry,book['fitting']) in ('approved','fitted'):
            grouped.setdefault(tuple(entry['instruction']['cell']),[]).append(identifier)
    return {'positions':[{'cell':list(position),'orders':orders}
                         for position,orders in sorted(grouped.items()) if len(orders)>1]}
