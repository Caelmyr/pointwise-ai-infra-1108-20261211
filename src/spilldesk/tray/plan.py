"""Mechanical blueprint and the reference points known before any scan."""
from dataclasses import dataclass

from ..wire import Refusal, coordinate, items, key, name, number, object_of


@dataclass(frozen=True)
class Blueprint:
    rows: int
    columns: int
    voids: frozenset
    outlets: frozenset
    wells: tuple
    protected: frozenset
    floor: int

    @classmethod
    def parse(cls, body):
        object_of(body, ('rows', 'columns', 'outlets', 'wells', 'floor'), ('voids', 'protected'))
        rows = number(body['rows'], 'rows', 1, 128)
        columns = number(body['columns'], 'columns', 1, 128)
        voids = read_points(body.get('voids', []), 'voids')
        outlets = read_points(body['outlets'], 'outlets', empty=False)
        protected = read_points(body.get('protected', []), 'protected')
        wells = read_wells(body['wells'])
        selected = voids | outlets | {cell for _, cell in wells} | protected
        if any(r >= rows or c >= columns for r, c in selected):
            raise Refusal('blueprint coordinate is outside the tray')
        if voids & (outlets | protected | {cell for _, cell in wells}):
            raise Refusal('voids have no outlets, witnesses or protected tooling positions')
        return cls(rows, columns, voids, outlets, wells, protected, number(body['floor']))

    def material(self):
        return {(r, c) for r in range(self.rows) for c in range(self.columns)} - self.voids

    def witness(self, witness):
        for label, cell in self.wells:
            if label == witness:
                return cell
        raise Refusal(f'unknown well {witness}')

    def wire(self):
        return {'rows': self.rows, 'columns': self.columns, 'floor': self.floor,
                'voids': pack_points(self.voids), 'outlets': pack_points(self.outlets),
                'protected': pack_points(self.protected),
                'wells': {label: list(cell) for label, cell in self.wells}}


def pack_points(data):
    return [list(cell) for cell in sorted(data)]


def read_points(values, label, *, empty=True):
    clean = [coordinate(value) for value in items(values, label, limit=16384, empty=empty)]
    if len(clean) != len(set(clean)):
        raise Refusal(f'duplicate {label} coordinate')
    return frozenset(clean)


def read_wells(data):
    if not isinstance(data, dict) or not 1 <= len(data) <= 128:
        raise Refusal('wells must be a nonempty map of witness coordinates')
    result = tuple(sorted((name(label, 'well'), coordinate(value)) for label, value in data.items()))
    if len({cell for _, cell in result}) != len(result):
        raise Refusal('each well needs a distinct witness position')
    return result


def view_mark(plan, cell):
    if cell in plan.voids:
        return 'void'
    if cell in plan.outlets:
        return 'outlet'
    if any(cell == witness for _, witness in plan.wells):
        return 'well'
    if cell in plan.protected:
        return 'protected'
    return 'bed'


def cut_allowed(plan, cell):
    r, c = cell
    if r >= plan.rows or c >= plan.columns:
        raise Refusal('tool assignment is outside the tray')
    if view_mark(plan, cell) != 'bed':
        raise Refusal(f'{key(cell)} is not an approved tooling position')
