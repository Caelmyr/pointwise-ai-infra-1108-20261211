"""Register, inspect and check physical tooling access for a tray."""
from ..wire import Refusal, coordinate, imprint, key, name, number, object_of
from .plan import Blueprint, cut_allowed, view_mark


def register(book, body):
    plan = Blueprint.parse(body)
    normalized = plan.wire()
    if book['blueprint'] is not None and book['blueprint'] != normalized:
        raise Refusal('registered tooling references cannot be changed in place')
    book['blueprint'] = normalized
    return description(book, {})


def plan_for(book):
    if book['blueprint'] is None:
        raise Refusal('tray blueprint has not been registered')
    return Blueprint.parse(book['blueprint'])


def description(book, body):
    object_of(body, ())
    plan = plan_for(book)
    return {'tray': book['tray'], 'blueprint': plan.wire(),
            'imprint': imprint(plan.wire()), 'material_cells': plan.rows*plan.columns-len(plan.voids)}


def marks(book, body):
    object_of(body, (), ('row', 'column'))
    plan = plan_for(book)
    row = number(body['row'], 'row', 0, plan.rows-1) if 'row' in body else None
    column = number(body['column'], 'column', 0, plan.columns-1) if 'column' in body else None
    labels = []
    for r in range(plan.rows) if row is None else [row]:
        for c in range(plan.columns) if column is None else [column]:
            position = (r,c)
            labels.append({'cell': list(position), 'mark': view_mark(plan,position)})
    return {'tray':book['tray'],'marks':labels}


def tool_access(book, body):
    object_of(body, ('cell',))
    plan = plan_for(book)
    position = coordinate(body['cell'])
    cut_allowed(plan, position)
    return {'cell':list(position),'floor':plan.floor,'mark':view_mark(plan,position)}


def cross_section(book, body):
    object_of(body, ('axis','index'))
    plan = plan_for(book)
    axis = body['axis']
    if axis == 'row':
        index = number(body['index'],'row',0,plan.rows-1)
        cells = [(index,c) for c in range(plan.columns)]
    elif axis == 'column':
        index = number(body['index'],'column',0,plan.columns-1)
        cells = [(r,index) for r in range(plan.rows)]
    else:
        raise Refusal('cross section axis must be row or column')
    material = [key(cell) for cell in cells if cell not in plan.voids]
    outlets = [key(cell) for cell in cells if cell in plan.outlets]
    witnesses = {label:key(cell) for label,cell in plan.wells if cell in cells}
    return {'axis':axis,'index':index,'material':material,'outlets':outlets,'witnesses':witnesses}


def witness_info(book, body):
    object_of(body, ('well',))
    plan = plan_for(book)
    label = name(body['well'],'well')
    cell = plan.witness(label)
    return {'well':label,'cell':list(cell),'floor':plan.floor,'coincident_outlet':cell in plan.outlets}


def tooling_map(book,body):
    object_of(body,(),('from','to'))
    plan = plan_for(book)
    start = coordinate(body.get('from',[0,0]))
    end = coordinate(body.get('to',[plan.rows-1,plan.columns-1]))
    if start[0]>end[0] or start[1]>end[1] or end[0]>=plan.rows or end[1]>=plan.columns:
        raise Refusal('tooling envelope is reversed or outside the fixture')
    selected = {}
    for row in range(start[0],end[0]+1):
        usable=[]
        for col in range(start[1],end[1]+1):
            if view_mark(plan,(row,col))=='bed':
                usable.append(col)
        selected[str(row)] = intervals(usable)
    return {'from':list(start),'to':list(end),'floor':plan.floor,'usable_columns':selected}


def intervals(sorted_values):
    spans=[]
    for position in sorted_values:
        if spans and spans[-1][1]==position-1:
            spans[-1][1]=position
        else:
            spans.append([position,position])
    return spans


def control_marks(book,body):
    object_of(body,())
    plan=plan_for(book)
    footer=[]
    for r,c in sorted(plan.outlets):
        exposed=[]
        if r==0:
            exposed.append('north')
        if r==plan.rows-1:
            exposed.append('south')
        if c==0:
            exposed.append('west')
        if c==plan.columns-1:
            exposed.append('east')
        footer.append({'outlet':[r,c],'edge_seats':exposed,'drill_through':not exposed})
    return {'floor':plan.floor,'outlets':footer,'wells':{label:list(cell) for label,cell in plan.wells}}
