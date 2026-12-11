"""Install authorized changes, operate the gate, and read back tool receipts."""
from ..hydraulic.service import read_report
from ..tray.service import tool_access
from ..wire import Refusal, imprint, lookup, name, object_of
from ..workorder.service import ready
from .mount import (GateMovement, configuration, idle, machining_pass, physical_bounds,
                    place_insert, target_height)


def apply(book,body):
    object_of(body,('order','operator'))
    order = name(body['order'],'order')
    operator = name(body['operator'],'operator')
    fitting = book['fitting']
    previous = fitting['receipt'].get(order)
    if previous is not None:
        if previous['operator'] != operator:
            raise Refusal('work order receipt belongs to a different operator')
        return previous
    idle(book)
    instruction,entry = ready(book,order)
    if instruction.author != operator:
        raise Refusal('only the assigned technician may fit the order')
    source = read_report(book,{'report':instruction.report})
    if entry['certificate'] != imprint(source):
        raise Refusal('work order certificate no longer matches the archive')
    access = tool_access(book,{'cell':list(instruction.cell)})
    original = entry['baseline']
    fitted = target_height(instruction,original)
    physical_bounds(instruction,original,fitted,access['floor'])
    operation = machining_pass if instruction.method=='cut' else place_insert
    operation(fitting,instruction,fitted)
    fitting['revision'] += 1
    receipt = {'order':order,'operator':operator,'method':instruction.method,'cell':list(instruction.cell),
               'nominal':instruction.destination,'before':original,'readback':fitted,
               'removal':original-fitted,'datum':'absolute-elevation',
               'certificate':entry['certificate'],'revision':fitting['revision']}
    fitting['receipt'][order] = receipt
    return receipt


def gate(book,body):
    action = GateMovement.parse(body)
    fitting = book['fitting']
    events = fitting.setdefault('movements',{})
    known = events.get(action.identifier)
    if known is not None:
        if known['request'] != action.wire():
            raise Refusal('gate movement name already belongs to another operation')
        return known
    idle(book)
    insert = fitting['insert']
    if insert is None or action.order != insert['order']:
        raise Refusal('this gate movement does not name the fitted insert')
    order,_ = ready(book,action.order)
    if order.author != action.operator:
        raise Refusal('gate movement must be made by the assigned technician')
    if insert['position'] != action.position:
        fitting['revision'] += 1
        insert['position'] = action.position
    response = {'request':action.wire(),'revision':fitting['revision'],'insert':dict(insert)}
    events[action.identifier] = response
    return response


def inspect(book,body):
    object_of(body,())
    return {'tray':book['tray'],**configuration(book['fitting'])}


def receipt(book,body):
    object_of(body,('order',))
    return lookup(book['fitting']['receipt'],name(body['order'],'order'),'fit receipt')


def log(book,body):
    object_of(body,(),('operator',))
    filter_by = name(body['operator'],'operator') if 'operator' in body else None
    current = book['fitting']
    work = sorted(current['receipt'].values(),key=lambda receipt:receipt['revision'])
    movements = list(current.get('movements',{}).values())
    return {'fixture':configuration(current),
            'work':[row for row in work if filter_by is None or row['operator']==filter_by],
            'movements':[row for row in movements if filter_by is None or row['request']['operator']==filter_by]}


def detach(book,body):
    object_of(body,('operation','order','operator'))
    action=name(body['operation'],'operation')
    order_id=name(body['order'],'order')
    operator=name(body['operator'],'operator')
    fitting=book['fitting']
    operations=fitting.setdefault('detachments',{})
    prior=operations.get(action)
    if prior is not None:
        if prior['order']!=order_id or prior['operator']!=operator:
            raise Refusal('detach identifier belongs to another operation')
        return prior
    idle(book)
    mounted=fitting['insert']
    if mounted is None or mounted['order']!=order_id:
        raise Refusal('no matching insert is fitted')
    instruction,_=ready(book,order_id)
    if instruction.author!=operator or mounted['position']!='closed':
        raise Refusal('only the assigned technician may detach the insert from its closed position')
    fitting['insert']=None
    fitting['revision']+=1
    result={'operation':action,'order':order_id,'operator':operator,
            'old_insert':mounted,'revision':fitting['revision']}
    operations[action]=result
    return result


def occupancy(book,body):
    object_of(body,())
    users=[]
    for ticket in book['permits'].values():
        if ticket['began'] and not ticket['completed']:
            users.append({'permit':ticket['permit'],'operator':ticket['began']['operator'],
                          'mode':ticket['mode'],'well':ticket['well']})
    return {'tray':book['tray'],'occupied':bool(users),'operations':users,'revision':book['fitting']['revision']}


def detachments(book,body):
    object_of(body,(),('order',))
    order=name(body['order'],'order') if 'order' in body else None
    return {'detachments':[event for _,event in sorted(book['fitting'].get('detachments',{}).items())
                           if order is None or event['order']==order]}


def maintenance(book,body):
    object_of(body,())
    mounted=book['fitting']['insert']
    live=occupancy(book,{})
    return {'tray':book['tray'],'revision':live['revision'],
            'can_service':not live['occupied'],
            'gate_needs_closing':mounted is not None and mounted['position']=='open',
            'permanent_positions':sorted(book['fitting']['cuts'])}
