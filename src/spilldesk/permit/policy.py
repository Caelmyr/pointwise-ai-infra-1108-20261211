"""Operations allowed by the physical configuration and measured waterline."""
from dataclasses import dataclass

from ..wire import Refusal, decide, name, number, object_of


MODES = ('drain','soak','overnight')


@dataclass(frozen=True)
class Application:
    permit: str
    well: str
    mode: str
    threshold: int
    station: str

    @classmethod
    def parse(cls,body):
        object_of(body,('permit','well','mode','threshold','station'))
        return cls(name(body['permit'],'permit'),name(body['well'],'well'),decide(body['mode'],MODES,'mode'),
                   number(body['threshold'],'threshold',0,65535),name(body['station'],'station'))

    def wire(self):
        return {'permit':self.permit,'well':self.well,'mode':self.mode,'threshold':self.threshold,
                'station':self.station}


def evaluate(mode, depth, threshold, insert):
    if depth is None:
        return 'no-outlet-reading'
    if mode == 'soak':
        if insert is not None and insert['position']=='open':
            return 'gate-not-closed'
        return None if depth >= threshold else 'insufficient-hold'
    if mode == 'overnight' and insert is not None:
        return 'requires-attended-insert'
    return None if depth <= threshold else 'standing-liquid'


def stage(ticket):
    if ticket['completed']:
        return 'completed'
    if ticket['began']:
        return 'running'
    return 'issued'


def owner(ticket, station):
    if ticket['station'] != station:
        raise Refusal('this permit belongs to another station')


def aggregate(tickets):
    stages = dict.fromkeys(('issued','running','completed'),0)
    for ticket in tickets:
        stages[stage(ticket)] += 1
    return stages
