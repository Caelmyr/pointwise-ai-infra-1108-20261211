"""Discrete outlet levels and witness depths for a measured surface."""
from heapq import heapify, heappop, heappush

from ..wire import cell_of, key


def adjoining(address):
    r,c = cell_of(address)
    return key((r-1,c)),key((r+1,c)),key((r,c-1)),key((r,c+1))


def from_outlets(heights, outlets):
    levels = {point:heights[point] for point in outlets if point in heights}
    pending = [(value,point) for point,value in levels.items()]
    heapify(pending)
    while pending:
        water, point = heappop(pending)
        if levels[point] != water:
            continue
        for near in adjoining(point):
            if near not in heights:
                continue
            ceiling = max(water, heights[near])
            if near not in levels or ceiling < levels[near]:
                levels[near] = ceiling
                heappush(pending,(ceiling,near))
    return levels


def calculate_parts(heights, outlets, fragments=()):
    """Minimax levels over the whole merged material surface.

    Scan fragments are measurement chunks (different cuts of the same
    physical tray), not physical partitions: water may cross a fragment
    boundary wherever two solid cells adjoin.  Routing inside each fragment
    and combining the results used to make the report depend on the scanner
    cut; the fragment arguments are therefore accepted for compatibility
    but never restrict the flow graph.
    """
    return from_outlets(heights, outlets)


def readings(heights, levels, witnesses):
    result = {}
    for label, position in witnesses:
        point = key(position)
        surface = heights[point]
        ceiling = levels.get(point)
        result[label] = {'cell':list(position), 'height':surface,'waterline':ceiling,
                         'depth': ceiling-surface if ceiling is not None else None,
                         'condition':'connected' if ceiling is not None else 'isolated'}
    return result


def extent(readings):
    connected = [value['depth'] for value in readings.values() if value['depth'] is not None]
    return {'connected':len(connected),'isolated':len(readings)-len(connected),
            'max_depth':max(connected) if connected else None}


def basins(heights, levels):
    volume = 0
    cells = 0
    for point,value in levels.items():
        delta = value - heights[point]
        if delta > 0:
            cells += 1
            volume += delta
    return {'wet_positions':cells,'depth_units':volume,'unserved_positions':len(heights)-len(levels)}
