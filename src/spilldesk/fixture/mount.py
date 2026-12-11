"""Tool and gate state transitions for a physical tray fixture."""
from dataclasses import dataclass

from ..wire import Refusal, decide, key, name, object_of


POSITIONS = ('open','closed')


@dataclass(frozen=True)
class GateMovement:
    identifier: str
    order: str
    operator: str
    position: str

    @classmethod
    def parse(cls,body):
        object_of(body,('movement','order','operator','position'))
        return cls(name(body['movement'],'movement'),name(body['order'],'order'),
                   name(body['operator'],'operator'),decide(body['position'],POSITIONS,'position'))

    def wire(self):
        return {'movement':self.identifier,'order':self.order,'operator':self.operator,'position':self.position}


def idle(book):
    active = [item['permit'] for item in book['permits'].values() if item['began'] and not item['completed']]
    if active:
        raise Refusal(f'fixture is occupied by permit {sorted(active)[0]}')


def target_height(instruction, original):
    """Absolute controller target for the fitted state.

    ``Instruction.destination`` is the absolute elevation the tool must
    reach (the approved target datum), never a removal amount.  The material
    removed from the certified original surface is ``original -
    destination`` and is checked against ``max_removal`` by
    ``Instruction.check_range`` at issue and by ``physical_bounds`` here.
    """
    return instruction.destination


def physical_bounds(instruction, original, result, floor):
    displacement = original - result
    if result < floor or displacement <= 0 or displacement > instruction.maximum_removal:
        raise Refusal('tool response is outside physical stock clearance')


def machining_pass(settings,instruction,result):
    address = key(instruction.cell)
    if address in settings['cuts']:
        raise Refusal('stock has already been permanently cut at that coordinate')
    insert = settings['insert']
    if insert is not None and insert['address']==address:
        raise Refusal('cannot cut an occupied gate fitting')
    settings['cuts'][address] = result


def place_insert(settings,instruction,result):
    address = key(instruction.cell)
    if settings['insert'] is not None:
        raise Refusal('the tray already carries a reversible insert')
    if address in settings['cuts']:
        raise Refusal('insert seat is unavailable after cutting')
    settings['insert'] = {'order':instruction.identifier,'address':address,'height':result,'position':'closed'}


def configuration(settings):
    return {'revision':settings['revision'],'cuts':dict(settings['cuts']),
            'insert':dict(settings['insert']) if settings['insert'] is not None else None}
