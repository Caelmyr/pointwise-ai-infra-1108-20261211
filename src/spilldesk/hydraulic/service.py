"""Read back actual waterlines and archive reproducible profile certificates."""
from ..tray.service import plan_for
from ..wire import Refusal, coordinate, decide, key, lookup, name, number, object_of, once
from .flood import basins, extent, from_outlets, readings
from .overlay import STATES, build_height, changed_points, stamp, surface


def solve(heights, outlets, fragments=None):
    # The water graph is the merged physical grid; scan cuts do not split it.
    return from_outlets(heights, outlets)


def compute(book, state='live'):
    plan = plan_for(book)
    heights = surface(book,state)
    outlets = {key(cell) for cell in plan.outlets}
    levels = solve(heights,outlets)
    wells = readings(heights,levels,plan.wells)
    return {'tray':book['tray'],'state':state,'surface':stamp(book,state,heights),
            'heights':heights,'levels':levels,'wells':wells,'summary':extent(wells),
            'basin':basins(heights,levels)}


def profile(book, body):
    object_of(body, (), ('state',))
    return compute(book, decide(body.get('state','live'),STATES,'state'))


def certify(book, body):
    object_of(body, ('report',), ('state',))
    label = name(body['report'],'report')
    state = decide(body.get('state','reference'),STATES,'state')
    material = {'report':label,**compute(book,state)}
    return once(book['reports'],label,material,'report')


def read_report(book, body):
    object_of(body,('report',))
    return lookup(book['reports'],name(body['report'],'report'),'report')


def trend(book, body):
    object_of(body,('report',))
    historical = read_report(book,body)
    current = compute(book)
    compared = {}
    for well,now in current['wells'].items():
        then = historical['wells'][well]
        difference = None if then['depth'] is None or now['depth'] is None else now['depth']-then['depth']
        compared[well] = {'before':then['depth'],'after':now['depth'],'difference':difference}
    return {'report':historical['report'],'changed_surface':historical['surface']!=current['surface'],
            'wells':compared}


def measure(book, body):
    object_of(body,('cell',),('state',))
    point = coordinate(body['cell'])
    state = decide(body.get('state','live'),STATES,'state')
    return {'cell':list(point),'state':state,'height':build_height(book,state,key(point))}


def changes(book, body):
    object_of(body,(),('first','second'))
    first = decide(body.get('first','reference'),STATES,'first state')
    second = decide(body.get('second','live'),STATES,'second state')
    return {'first':first,'second':second,'changes':changed_points(surface(book,first),surface(book,second))}


def contour(book,body):
    object_of(body,('from','to'),('state','minimum'))
    plan=plan_for(book)
    start,end=coordinate(body['from']),coordinate(body['to'])
    if start[0]>end[0] or start[1]>end[1] or end[0]>=plan.rows or end[1]>=plan.columns:
        raise Refusal('contour envelope is reversed or outside the fixture')
    state=decide(body.get('state','live'),STATES,'state')
    minimum=number(body.get('minimum',0),'minimum depth',0,65535)
    heights=surface(book,state)
    outlets={key(cell) for cell in plan.outlets}
    levels=solve(heights,outlets)
    points=[]
    for r in range(start[0],end[0]+1):
        for c in range(start[1],end[1]+1):
            address=key((r,c))
            if address not in heights:
                continue
            level=levels.get(address)
            depth=None if level is None else level-heights[address]
            if depth is None or depth>=minimum:
                points.append({'cell':[r,c],'depth':depth,'waterline':level})
    return {'surface':stamp(book,state,heights),'minimum':minimum,'points':points}


def certificate_matches(book,body):
    frozen=read_report(book,body)
    current=compute(book,frozen['state'])
    difference=[label for label,reading in current['wells'].items() if reading!=frozen['wells'][label]]
    return {'report':frozen['report'],'same_surface':frozen['surface']==current['surface'],
            'changed_wells':difference,'live_state':frozen['state']=='live'}


def outlet_readback(book,body):
    object_of(body,(),('state',))
    state=decide(body.get('state','live'),STATES,'state')
    plan=plan_for(book)
    heights=surface(book,state)
    return {'state':state,'outlets':[{'cell':list(point),'height':heights[key(point)]}
                                    for point in sorted(plan.outlets)]}
