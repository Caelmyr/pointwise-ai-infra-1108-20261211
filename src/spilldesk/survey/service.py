"""Overlapping survey archive, coverage checks, and immutable reference profiles."""
from ..tray.service import plan_for
from ..wire import Refusal, cell_of, coordinate, imprint, key, lookup, name, number, object_of
from .tile import Tile, merge


def survey(book):
    plan = plan_for(book)
    return [Tile.parse(raw,plan) for _,raw in sorted(book['scans'].items())]


def upload(book, body):
    plan = plan_for(book)
    tile = Tile.parse(body,plan)
    previous = book['scans'].get(tile.scan)
    if previous is not None:
        if previous != tile.wire():
            raise Refusal('scan name is already used for a different fragment')
        return {**tile.receipt(),'replayed':True}
    if book['sealed'] is not None:
        raise Refusal('the survey is sealed for this tray')
    merge([*survey(book),tile])
    book['scans'][tile.scan] = tile.wire()
    return {**tile.receipt(),'replayed':False}


def uncovered(plan, surface):
    return sorted(plan.material()-{cell_of(address) for address in surface})


def coverage(book, body):
    object_of(body, (), ('probe',))
    plan = plan_for(book)
    probe = name(body['probe'],'probe') if 'probe' in body else None
    scans = [tile for tile in survey(book) if probe is None or tile.probe == probe]
    surface = merge(scans)
    return {'scans':[tile.receipt() for tile in scans], 'cells':len(surface),
            'gaps':[list(cell) for cell in uncovered(plan,surface)],'sealed':book['sealed'] is not None}


def seal(book, body):
    object_of(body,('seal',))
    seal_id = name(body['seal'],'seal')
    plan = plan_for(book)
    surface = merge(survey(book))
    missing = uncovered(plan,surface)
    if missing:
        raise Refusal(f'survey has {len(missing)} unsampled material positions')
    record = {'seal':seal_id,'cells':len(surface),'surface':surface,
              'datum':imprint({'blueprint':plan.wire(),'surface':surface})}
    if book['sealed'] is not None and book['sealed'] != record:
        raise Refusal('this reference already has a different seal')
    book['sealed'] = record
    return {k:v for k,v in record.items() if k != 'surface'}


def reference(book):
    if book['sealed'] is None:
        raise Refusal('a complete sealed survey is required')
    return book['sealed']


def fragment(book, body):
    object_of(body,('scan',))
    raw = lookup(book['scans'],name(body['scan'],'scan'),'scan')
    tile = Tile.parse(raw,plan_for(book))
    return {'scan':tile.wire(),'receipt':tile.receipt()}


def trace(book, body):
    object_of(body, ('cell',))
    position = coordinate(body['cell'])
    plan = plan_for(book)
    if position[0]>=plan.rows or position[1]>=plan.columns:
        raise Refusal('trace falls outside the registered tray')
    sightings = []
    for tile in survey(book):
        observed = tile.observed()
        address = key(position)
        if address in observed:
            sightings.append({'scan':tile.scan,'probe':tile.probe,'height':observed[address]})
    return {'cell':list(position),'void':position in plan.voids,'sources':sightings}


def pieces(book):
    return [set(tile.observed()) for tile in survey(book)]


def compare(book,body):
    object_of(body,('first','second'))
    plan=plan_for(book)
    first=name(body['first'],'first scan')
    second=name(body['second'],'second scan')
    if first==second:
        raise Refusal('select two different scan fragments')
    before=Tile.parse(lookup(book['scans'],first,'scan'),plan).observed()
    after=Tile.parse(lookup(book['scans'],second,'scan'),plan).observed()
    shared=before.keys() & after.keys()
    shared_by_row={}
    for point in sorted(shared,key=cell_of):
        row,_=cell_of(point)
        shared_by_row.setdefault(str(row),[]).append(point)
    return {'scans':[first,second],'overlap':shared_by_row,
            'first_only':len(before.keys()-after.keys()),'second_only':len(after.keys()-before.keys())}


def inspect_strip(book,body):
    object_of(body,('row',))
    plan=plan_for(book)
    row=number(body['row'],'row',0,plan.rows-1)
    readings={}
    for tile in survey(book):
        for (r,c),value in tile.cells():
            if r==row and value is not None:
                readings.setdefault(c,{'height':value,'scans':[]})['scans'].append(tile.scan)
    cells=[]
    for c in range(plan.columns):
        shaded=readings.get(c)
        mode='void' if (row,c) in plan.voids else 'unmeasured' if shaded is None else 'measured'
        cells.append({'column':c,'condition':mode,**(shaded or {'height':None,'scans':[]})})
    return {'row':row,'positions':cells}


def seal_check(book,body):
    object_of(body,())
    current=reference(book)
    plan=plan_for(book)
    rebuilt=merge(survey(book))
    checked=imprint({'blueprint':plan.wire(),'surface':rebuilt})
    return {'seal':current['seal'],'matches':checked==current['datum'] and rebuilt==current['surface'],
            'datum':current['datum'],'readings':len(rebuilt)}


def probe_roster(book,body):
    object_of(body,())
    probes={}
    for tile in survey(book):
        counts=probes.setdefault(tile.probe,{'uploads':0,'positions':set()})
        counts['uploads']+=1
        counts['positions'].update(tile.observed())
    return {'probes':{label:{'uploads':item['uploads'],'positions':len(item['positions'])}
                      for label,item in sorted(probes.items())}}
