"""Evidence presented at the receiving desk after a completed operation."""
from dataclasses import dataclass

from ..wire import Refusal, imprint, name, object_of


@dataclass(frozen=True)
class Delivery:
    delivery: str
    permit: str
    receiver: str
    shift: str

    @classmethod
    def parse(cls,body):
        object_of(body,('delivery','permit','receiver','shift'))
        return cls(name(body['delivery'],'delivery'),name(body['permit'],'permit'),
                   name(body['receiver'],'receiver'),name(body['shift'],'shift'))

    def wire(self):
        return {'delivery':self.delivery,'permit':self.permit,'receiver':self.receiver,'shift':self.shift}


def document(tray, request, ticket):
    completion = ticket['completed']
    if completion is None:
        raise Refusal('receiver requires a completed operation')
    if completion['operator'] == request.receiver:
        raise Refusal('the operator cannot also receive this handoff')
    material = {'tray':tray,**request.wire(),'mode':ticket['mode'],'well':ticket['well'],
                'operator':completion['operator'],'predicted':ticket['reading']['depth'],
                'observed':completion['observed'],'surface':ticket['surface'],'station':ticket['station']}
    return {'document':material,'digest':imprint(material),'acknowledgement':None}


def contents(record):
    return {**record,'status':'acknowledged' if record['acknowledgement'] else 'awaiting-receiver'}


def tally(records):
    modes = {}
    total_deviation = 0
    for entry in records:
        item = entry['document']
        modes[item['mode']] = modes.get(item['mode'],0)+1
        total_deviation += item['observed']-item['predicted']
    return {'by_mode':modes,'signed_deviation':total_deviation,
            'acknowledged':sum(row['acknowledgement'] is not None for row in records)}
