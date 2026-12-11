"""Rework instruction tied to one measured reference, tool position and operator."""
from dataclasses import dataclass

from ..wire import Refusal, coordinate, decide, name, number, object_of


METHODS = ('cut','insert')


@dataclass(frozen=True)
class Instruction:
    identifier: str
    report: str
    author: str
    method: str
    cell: tuple[int,int]
    destination: int
    maximum_removal: int

    @classmethod
    def parse(cls, body):
        object_of(body,('order','report','author','method','cell','destination','max_removal'))
        return cls(name(body['order'],'order'),name(body['report'],'report'),name(body['author'],'author'),
                   decide(body['method'],METHODS,'method'),coordinate(body['cell']),
                   number(body['destination']), number(body['max_removal'],'maximum removal',1,65535))

    def wire(self):
        return {'order':self.identifier,'report':self.report,'author':self.author,'method':self.method,
                'cell':list(self.cell),'destination':self.destination,'max_removal':self.maximum_removal}

    def check_range(self, baseline, floor):
        distance = baseline - self.destination
        if distance <= 0:
            raise Refusal('tool destination must be below the certified surface')
        if distance > self.maximum_removal:
            raise Refusal('tool distance exceeds the approved stock allowance')
        if self.destination < floor:
            raise Refusal('tool destination violates the fixture floor')
        return distance


def status(entry, fittings):
    if entry['instruction']['order'] in fittings['receipt']:
        return 'fitted'
    if entry['cancelled'] is not None:
        return 'cancelled'
    if entry['approved'] is not None:
        return 'approved'
    return 'waiting'


def details(entry, fittings):
    return {**entry,'status':status(entry,fittings)}


def clearance(entry, floor):
    return {'difference':entry['baseline']-entry['instruction']['destination'],
            'margin':entry['instruction']['destination']-floor,
            'remaining_stock_allowance':entry['instruction']['max_removal']-entry['travel']}
