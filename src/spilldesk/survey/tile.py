"""Rectangular scan fragment in physical tray coordinates."""
from dataclasses import dataclass

from ..wire import Refusal, coordinate, imprint, items, key, name, number, object_of


@dataclass(frozen=True)
class Tile:
    scan: str
    probe: str
    origin: tuple[int,int]
    rows: tuple[tuple,...]

    @classmethod
    def parse(cls, body, plan):
        object_of(body, ('scan','probe','origin','rows'))
        raw = items(body['rows'],'rows',limit=128)
        rows = tuple(tuple(read_height(value) for value in items(row,'columns',limit=128)) for row in raw)
        if any(len(row) != len(rows[0]) for row in rows):
            raise Refusal('scanner rows must form a rectangle')
        origin = coordinate(body['origin'])
        if origin[0]+len(rows)>plan.rows or origin[1]+len(rows[0])>plan.columns:
            raise Refusal('scan extends outside the registered tray')
        tile = cls(name(body['scan'],'scan'),name(body['probe'],'probe'),origin,rows)
        for point, value in tile.cells():
            if point in plan.voids and value is not None:
                raise Refusal('reported height over a blueprint void')
            if value is not None and value < plan.floor:
                raise Refusal('height below the physical floor datum')
        return tile

    def cells(self):
        r0,c0 = self.origin
        for y,row in enumerate(self.rows,r0):
            for x,height in enumerate(row,c0):
                yield (y,x),height

    def observed(self):
        return {key(cell): value for cell,value in self.cells() if value is not None}

    def wire(self):
        return {'scan':self.scan,'probe':self.probe,'origin':list(self.origin),
                'rows':[list(row) for row in self.rows]}

    def receipt(self):
        values = list(self.observed().values())
        return {'scan':self.scan,'probe':self.probe,'imprint':imprint(self.wire()),
                'origin':list(self.origin),'size':[len(self.rows),len(self.rows[0])],
                'readings':len(values),'extent':[min(values),max(values)] if values else None}


def read_height(raw):
    return None if raw is None else number(raw)


def merge(tiles):
    result = {}
    for tile in tiles:
        for address,value in tile.observed().items():
            if result.setdefault(address,value) != value:
                raise Refusal(f'competing measurements at {address}')
    return result
