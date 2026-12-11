"""Types shared by scanner and workstation requests."""
import hashlib
import json
import re


class Refusal(ValueError):
    """An operation refused without modifying stored material."""


def object_of(data, mandatory, optional=()):
    if not isinstance(data, dict):
        raise Refusal('expected a request object')
    missing = set(mandatory) - data.keys()
    excess = data.keys() - set(mandatory) - set(optional)
    if missing or excess:
        raise Refusal(f'fields missing {sorted(missing)}, unexpected {sorted(excess)}')
    return data


def name(value, label='identifier'):
    if not isinstance(value, str) or re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', value) is None:
        raise Refusal(f'invalid {label}')
    return value


def number(value, label='height', low=-32768, high=32767):
    if type(value) is not int or not low <= value <= high:
        raise Refusal(f'{label} must be an integer in [{low}, {high}]')
    return value


def items(value, label, limit=256, *, empty=False):
    if not isinstance(value, list) or not (0 if empty else 1) <= len(value) <= limit:
        raise Refusal(f'{label} has invalid length')
    return value


def coordinate(value):
    if not isinstance(value, list) or len(value) != 2:
        raise Refusal('a coordinate is [row, column]')
    return tuple(number(axis, 'coordinate', 0, 127) for axis in value)


def key(cell):
    return f'{cell[0]},{cell[1]}'


def cell_of(address):
    row, column = address.split(',')
    return int(row), int(column)


def decide(value, permitted, label):
    if value not in permitted:
        raise Refusal(f'{label} must be one of {", ".join(permitted)}')
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def imprint(data):
    return hashlib.sha256(canonical(data).encode('utf-8')).hexdigest()


def lookup(records, item, label):
    try:
        return records[item]
    except KeyError as exc:
        raise Refusal(f'unknown {label} {item}') from exc


def once(records, key_, body, label):
    prior = records.setdefault(key_, body)
    if prior != body:
        raise Refusal(f'{label} {key_} is already filed with different details')
    return prior
