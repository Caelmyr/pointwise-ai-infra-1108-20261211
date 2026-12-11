"""Profiles that correspond to actual states of the hardware."""
from ..survey.service import reference
from ..wire import Refusal, decide, imprint


STATES = ('reference','live','closed')


def surface(book, state):
    decide(state,STATES,'surface')
    sealed = reference(book)
    heights = dict(sealed['surface'])
    if state != 'reference':
        fitting = book['fitting']
        heights.update(fitting['cuts'])
        insert = fitting['insert']
        if state == 'live' and insert is not None and insert['position'] == 'open':
            heights[insert['address']] = insert['height']
    return heights


def stamp(book, state, heights):
    reference_record = reference(book)
    return imprint({'datum':reference_record['datum'],'state':state,'heights':heights})


def changed_points(first, second):
    changed = []
    for address in sorted(first, key=lambda point: tuple(map(int,point.split(',')))):
        after = second[address]
        if first[address] != after:
            changed.append({'coordinate':address,'before':first[address],'after':after,'delta':after-first[address]})
    return changed


def build_height(book, state, point):
    heights = surface(book,state)
    if point not in heights:
        raise Refusal('there is no measured material at this coordinate')
    return heights[point]
