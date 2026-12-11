"""Rerunnable GSB shift acceptance: archive survey -> assembly -> permit ->
completion -> receiving signature, plus the cut-method and destination
regression demonstrations.

Every business step goes through :func:`spilldesk.desk.perform`, the same
dispatcher used by ``python -m spilldesk op`` and the HTTP workbench.  The
scenario uses fixed identifiers and is meant to run on a dedicated yard
(``scripts/gsb_verify.sh`` recreates ``yard-gsb`` before each run).
"""
from .desk import perform
from .store import TrayStore
from .wire import Refusal, canonical

SHIFT = 'GSB-SHIFT'
WEST_TRAY = 'gsb-west'
HANDOVER_TRAY = 'gsb-handover'
MATRIX_TRAYS = ('gsb-cut-whole', 'gsb-cut-strips', 'gsb-cut-copy')

BLUEPRINT = dict(rows=3, columns=5, outlets=[[1, 0], [1, 4]],
                 wells={'hole': [1, 2]}, floor=0)
FULL = [[9, 9, 9, 9, 9], [0, 6, 1, 5, 0], [9, 9, 9, 9, 9]]
WEST_TILE = [[9, 9, 9], [0, 6, 1], [9, 9, 9]]          # stations west: columns 0..2
EAST_TILE = [[9, 9], [5, 0], [9, 9]]                  # stations east: columns 3..4
EXPECTED_REFERENCE = {'cell': [1, 2], 'height': 1, 'waterline': 5, 'depth': 4,
                     'condition': 'connected'}


def call(store, tray, token, **request):
    return perform(store, token, {'tray': tray, 'request': request})


def check(condition, message):
    if not condition:
        raise Refusal(f'GSB acceptance assertion failed: {message}')


def expect_refusal(operation, *fragments):
    try:
        operation()
    except Refusal as exc:
        text = str(exc)
        for fragment in fragments:
            check(fragment in text, f'expected refusal containing {fragment!r}, got {text!r}')
        return text
    raise Refusal(f'GSB acceptance assertion failed: expected a refusal containing {fragments!r}')


def well(profile):
    return profile['wells']['hole']


def register_and_archive(store, tray, tiles, seal_id, report_id):
    """Register the shared 3x5 drawing and upload the given scan cuts."""
    call(store, tray, 'tray-register', **BLUEPRINT)
    for tile in tiles:
        call(store, tray, 'scan-upload', **tile)
    sealed = call(store, tray, 'scan-seal', seal=seal_id)
    report = call(store, tray, 'profile-certify', report=report_id, state='reference')
    return sealed, report


def cut_invariance(store, report_out):
    """Same physical tray under different cuts, arrival order and equal copies."""
    # The real two-station archive on the main tray is checked in the strategy
    # section; here three independent re-cuts of the same physical survey.
    variants = {
        'whole-tile': [
            dict(scan='WHOLE-1', probe='bench', origin=[0, 0], rows=FULL)],
        'row-strips-reversed-order': [
            dict(scan='ROW-2', probe='strip', origin=[2, 0], rows=[[9, 9, 9, 9, 9]]),
            dict(scan='ROW-1', probe='strip', origin=[1, 0], rows=[[0, 6, 1, 5, 0]]),
            dict(scan='ROW-0', probe='strip', origin=[0, 0], rows=[[9, 9, 9, 9, 9]])],
        'west-east-plus-equal-copies': [
            dict(scan='WEST-3C', probe='west-station', origin=[0, 0], rows=WEST_TILE),
            dict(scan='EAST-2C', probe='east-station', origin=[0, 3], rows=EAST_TILE),
            dict(scan='WEST-3C-COPY', probe='west-station', origin=[0, 0], rows=WEST_TILE),
            dict(scan='DUP-MID', probe='copy-probe', origin=[1, 1],
                 rows=[[6, 1], [9, 9]])],
    }
    results = []
    datum = None
    surface_stamp = None
    for tray, (cut, tiles) in zip(MATRIX_TRAYS, variants.items()):
        sealed, report = register_and_archive(store, tray, tiles,
                                              f'{tray}-seal', f'{tray}-ref')
        reading = well(report)
        check(reading == EXPECTED_REFERENCE, f'{tray} cut {cut} report {reading} != {EXPECTED_REFERENCE}')
        check(sealed['cells'] == 15, f'{tray} merged cell count {sealed["cells"]} != 15')
        if datum is None:
            datum = sealed['datum']
            surface_stamp = report['surface']
        else:
            check(sealed['datum'] == datum, f'{tray} reference datum changed with cut')
            check(report['surface'] == surface_stamp, f'{tray} surface stamp changed with cut')
        ticket = call(store, tray, 'permit-issue', permit=f'CUT4-{tray}', well='hole',
                      mode='drain', threshold=4, station='wash')
        check(ticket['status'] == 'issued' and ticket['reason'] is None,
              f'{tray} threshold-4 drainage ticket not issued: {ticket}')
        trace = call(store, tray, 'scan-trace', cell=[1, 2])
        sources = {item['scan']: item['height'] for item in trace['sources']}
        results.append({'tray': tray, 'cut': cut, 'scans': len(tiles),
                        'datum': sealed['datum'], 'surface': report['surface'],
                        'well': reading, 'threshold4_ticket': ticket['permit'],
                        'threshold4_decision': ticket['status'],
                        'well_sources': sources})
    # Equal-value duplicate at the central well is counted once in coverage.
    coverage = call(store, MATRIX_TRAYS[2], 'scan-coverage')
    check(coverage['cells'] == 15 and coverage['gaps'] == [], 'equal-copy merge coverage wrong')
    trace_center = call(store, MATRIX_TRAYS[2], 'scan-trace', cell=[1, 2])
    check(len(trace_center['sources']) == 3, 'equal-value provenance sources lost')
    check({item['scan']: item['height'] for item in trace_center['sources']}
          == {'WEST-3C': 1, 'WEST-3C-COPY': 1, 'DUP-MID': 1},
          'equal duplicates must keep every provenance source at the same value')
    report_out['variants'] = results
    report_out['consistent'] = True
    report_out['rule'] = ('merged minimax waterline = min over outlets of path maximum; '
                          'scan cut, arrival order and equal duplicates do not change it')
    return results


def main_west_strategy(store, report):
    """Chosen delivery strategy: permanent west slot [1,1] to absolute 2."""
    sealed, ref = register_and_archive(
        store, WEST_TRAY,
        [dict(scan='WEST-3C', probe='west-station', origin=[0, 0], rows=WEST_TILE),
         dict(scan='EAST-2C', probe='east-station', origin=[0, 3], rows=EAST_TILE)],
        'GSB-W-SEAL', 'GSB-W-REF')
    reference_well = well(ref)
    check(reference_well == EXPECTED_REFERENCE, f'prescribed split reference wrong: {reference_well}')

    # The mandated threshold-4 cut-invariance ticket on the real west/east archive.
    cut_ticket = call(store, WEST_TRAY, 'permit-issue', permit='GSB-CUT-4', well='hole',
                      mode='drain', threshold=4, station='wash')
    check(cut_ticket['status'] == 'issued', f'threshold-4 ticket after cut fix: {cut_ticket}')

    # Fault 2: the repair order carries an ABSOLUTE destination elevation 2.
    order = call(store, WEST_TRAY, 'order-issue', order='GSB-W-CUT2', report='GSB-W-REF',
                 author='tech-mill', method='cut', cell=[1, 1], destination=2, max_removal=5)
    check(order['baseline'] == 6 and order['travel'] == 4,
          f'west order baseline/travel wrong: {order}')
    clearance = call(store, WEST_TRAY, 'order-clearance', order='GSB-W-CUT2')
    check(clearance == {'order': 'GSB-W-CUT2', 'difference': 4, 'margin': 2,
                       'remaining_stock_allowance': 1}, f'clearance wrong: {clearance}')
    call(store, WEST_TRAY, 'order-approve', order='GSB-W-CUT2', supervisor='foreman-yu')
    receipt = call(store, WEST_TRAY, 'fixture-apply', order='GSB-W-CUT2', operator='tech-mill')
    check((receipt['nominal'], receipt['before'], receipt['readback'], receipt['removal'])
          == (2, 6, 2, 4), f'absolute target was downloaded as removal: {receipt}')
    live_height = call(store, WEST_TRAY, 'height-read', cell=[1, 1], state='live')['height']
    reference_height = call(store, WEST_TRAY, 'height-read', cell=[1, 1], state='reference')['height']
    check(live_height == 2 and reference_height == 6,
          f'readback heights wrong live={live_height} reference={reference_height}')
    live_profile = call(store, WEST_TRAY, 'profile', state='live')
    live_well = well(live_profile)
    check(live_well == {'cell': [1, 2], 'height': 1, 'waterline': 2, 'depth': 1,
                       'condition': 'connected'}, f'post-cut profile wrong: {live_well}')
    fixture = call(store, WEST_TRAY, 'fixture-read')
    check(fixture['cuts'] == {'1,1': 2} and fixture['insert'] is None and fixture['revision'] == 1,
          f'west fixture state wrong: {fixture}')

    # Manned drainage at the workshop cap 1: issue -> start on readback -> finish.
    drain = call(store, WEST_TRAY, 'permit-issue', permit='GSB-MAIN-DRAIN', well='hole',
                 mode='drain', threshold=1, station='wash')
    check(drain['status'] == 'issued' and drain['reading']['depth'] == 1,
          f'manned drain ticket not issued at depth 1: {drain}')
    started = call(store, WEST_TRAY, 'permit-start', permit='GSB-MAIN-DRAIN',
                   station='wash', operator='op-lin')
    check(started['status'] == 'running' and started['start_basis']['reading']['depth'] == 1
          and started['start_basis']['revision'] == 1, f'manned start basis wrong: {started}')
    finished = call(store, WEST_TRAY, 'permit-finish', permit='GSB-MAIN-DRAIN',
                    station='wash', operator='op-lin', observed=1)
    check(finished['status'] == 'completed', f'manned finish failed: {finished}')

    slip = call(store, WEST_TRAY, 'handoff-file', delivery='GSB-MAIN-D1',
                permit='GSB-MAIN-DRAIN', receiver='recv-main', shift=SHIFT)
    acked = call(store, WEST_TRAY, 'handoff-ack', delivery='GSB-MAIN-D1',
                 receiver='recv-main', digest=slip['digest'], ack='STAMP-MAIN-1')
    check(acked['status'] == 'acknowledged' and acked['acknowledgement'] == 'STAMP-MAIN-1',
          f'main handoff ack failed: {acked}')
    audit = call(store, WEST_TRAY, 'handoff-audit', delivery='GSB-MAIN-D1')
    check(audit['verified'] and audit['start_basis']['matches']
          and audit['start_basis']['recomputed']['depth'] == 1,
          f'main receipt audit/start recheck failed: {audit}')
    reread = call(store, WEST_TRAY, 'handoff-read', delivery='GSB-MAIN-D1')
    check(canonical(reread) == canonical(acked), 'main receipt changed on re-read')

    # Business-entry cross-check of the other two workshop conditions.
    overnight = call(store, WEST_TRAY, 'permit-issue', permit='GSB-MAIN-NIGHT', well='hole',
                     mode='overnight', threshold=1, station='wash')
    soak = call(store, WEST_TRAY, 'permit-issue', permit='GSB-MAIN-SOAK', well='hole',
                mode='soak', threshold=4, station='wash')
    mode_checks = {
        'manned_drain': {'threshold': 1, 'live_depth': live_well['depth'],
                         'decision': 'completed-and-signed', 'permit': 'GSB-MAIN-DRAIN',
                         'delivery': 'GSB-MAIN-D1'},
        'unmanned_overnight': {
            'threshold': 1, 'live_depth': overnight['reading']['depth'],
            'decision': overnight['status'], 'reason': overnight['reason'],
            'deliverable': overnight['status'] == 'issued',
            'rule': 'depth <= 1 and no reversible insert is fitted on this tray'},
        'immersion_soak': {
            'threshold': 4, 'live_depth': soak['reading']['depth'],
            'decision': soak['status'], 'reason': soak['reason'],
            'deliverable': False,
            'rule': 'requires a closed insert AND depth >= 4; west strategy has no gate '
                    'and the cut surface only holds residual 1'},
    }
    check(mode_checks['unmanned_overnight']['deliverable'], 'overnight should pass on west cut')
    check(not mode_checks['immersion_soak']['deliverable']
          and soak['reason'] == 'insufficient-hold', 'soak classification wrong')

    report['fault1_prescribed_split'] = {'seal': sealed, 'reference_well': reference_well,
                                         'threshold4_ticket': cut_ticket['permit'],
                                         'threshold4_decision': cut_ticket['status']}
    report['delivery_strategy'] = {
        'choice': 'west permanent slot [1,1] to absolute elevation 2',
        'reference_report': 'GSB-W-REF', 'order': 'GSB-W-CUT2',
        'receipt': {k: receipt[k] for k in ('nominal', 'before', 'readback', 'removal',
                                            'datum', 'revision')},
        'field_readback_at_1_1': live_height,
        'live_well': live_well,
        'manned_drain': {'permit': 'GSB-MAIN-DRAIN', 'start_basis_depth': 1,
                         'observed': 1, 'delivery': 'GSB-MAIN-D1',
                         'ack': 'STAMP-MAIN-1', 'audit_matches': audit['start_basis']['matches']},
        'mode_checks': mode_checks}


def plug_handover(store, report):
    """Same-shape reversible insert tray: intra-shift handover acceptance."""
    _, ref = register_and_archive(
        store, HANDOVER_TRAY,
        [dict(scan='WEST-3C', probe='west-station', origin=[0, 0], rows=WEST_TILE),
         dict(scan='EAST-2C', probe='east-station', origin=[0, 3], rows=EAST_TILE)],
        'GSB-H-SEAL', 'GSB-H-REF')
    check(well(ref) == EXPECTED_REFERENCE, f'handover reference wrong: {well(ref)}')

    order = call(store, HANDOVER_TRAY, 'order-issue', order='GSB-H-PLUG', report='GSB-H-REF',
                 author='tech-wei', method='insert', cell=[1, 3], destination=2, max_removal=4)
    check(order['baseline'] == 5 and order['travel'] == 3, f'plug order travel wrong: {order}')
    call(store, HANDOVER_TRAY, 'order-approve', order='GSB-H-PLUG', supervisor='foreman-yu')
    receipt = call(store, HANDOVER_TRAY, 'fixture-apply', order='GSB-H-PLUG', operator='tech-wei')
    check((receipt['nominal'], receipt['before'], receipt['readback'], receipt['removal'])
          == (2, 5, 2, 3), f'plug absolute open target mis-downloaded: {receipt}')
    check(call(store, HANDOVER_TRAY, 'fixture-read')['insert']['position'] == 'closed',
          'insert should seat closed')
    check(call(store, HANDOVER_TRAY, 'height-read', cell=[1, 3])['height'] == 5,
          'closed insert must restore original elevation 5')
    opened = call(store, HANDOVER_TRAY, 'fixture-gate', movement='GSB-H-OPEN',
                  order='GSB-H-PLUG', operator='tech-wei', position='open')
    check(opened['revision'] == 2 and opened['insert']['position'] == 'open',
          f'plug open movement wrong: {opened}')
    open_profile = call(store, HANDOVER_TRAY, 'profile', state='live')
    open_well = well(open_profile)
    check(open_well == {'cell': [1, 2], 'height': 1, 'waterline': 2, 'depth': 1,
                        'condition': 'connected'}, f'open-plug profile wrong: {open_well}')
    open_surface = open_profile['surface']

    # Ticket already completed and signed while the plug is open.
    done_issue = call(store, HANDOVER_TRAY, 'permit-issue', permit='GSB-H-DONE', well='hole',
                       mode='drain', threshold=1, station='wash')
    check(done_issue['status'] == 'issued' and done_issue['revision'] == 2,
          f'pre-existing open-state ticket issue wrong: {done_issue}')
    call(store, HANDOVER_TRAY, 'permit-start', permit='GSB-H-DONE', station='wash',
         operator='op-an')
    call(store, HANDOVER_TRAY, 'permit-finish', permit='GSB-H-DONE', station='wash',
         operator='op-an', observed=1)
    d1_slip = call(store, HANDOVER_TRAY, 'handoff-file', delivery='GSB-H-D1',
                    permit='GSB-H-DONE', receiver='recv-yu', shift=SHIFT)
    d1_ack = call(store, HANDOVER_TRAY, 'handoff-ack', delivery='GSB-H-D1',
                  receiver='recv-yu', digest=d1_slip['digest'], ack='STAMP-H1')
    check(d1_ack['status'] == 'acknowledged', 'first handover receipt not acked')

    # Two unstarted manned tickets carrying their own depth caps.
    cap1_issue = call(store, HANDOVER_TRAY, 'permit-issue', permit='GSB-H-CAP1', well='hole',
                      mode='drain', threshold=1, station='wash')
    cap4_issue = call(store, HANDOVER_TRAY, 'permit-issue', permit='GSB-H-CAP4', well='hole',
                      mode='drain', threshold=4, station='wash')
    check(cap1_issue['status'] == cap4_issue['status'] == 'issued', 'two pending tickets missing')
    issue_basis = {pid: {'revision': ticket['revision'], 'surface': ticket['surface'],
                         'depth': ticket['reading']['depth'], 'threshold': ticket['threshold']}
                   for pid, ticket in (('GSB-H-CAP1', cap1_issue), ('GSB-H-CAP4', cap4_issue))}

    # Shift cleaning closes the plug; the field surface returns to depth 4.
    closed = call(store, HANDOVER_TRAY, 'fixture-gate', movement='GSB-H-CLOSE-CLEAN',
                  order='GSB-H-PLUG', operator='tech-wei', position='closed')
    check(closed['revision'] == 3 and closed['insert']['position'] == 'closed',
          f'cleaning close wrong: {closed}')
    closed_profile = call(store, HANDOVER_TRAY, 'profile', state='live')
    closed_well = well(closed_profile)
    check(closed_well == EXPECTED_REFERENCE, f'closed-plug profile wrong: {closed_well}')
    closed_surface = closed_profile['surface']

    # Applicant with cap 1: original condition no longer holds on field evidence.
    ready1 = call(store, HANDOVER_TRAY, 'permit-ready', permit='GSB-H-CAP1', station='wash')
    check(not ready1['ready'] and ready1['blockers'] == ['condition-standing-liquid'],
          f'cap1 readiness wrong: {ready1}')
    check(ready1['start_check']['reading']['depth'] == 4
          and ready1['start_check']['revision'] == 3, 'cap1 start evidence wrong')
    cap1_error = expect_refusal(
        lambda: call(store, HANDOVER_TRAY, 'permit-start', permit='GSB-H-CAP1',
                     station='wash', operator='op-chen'),
        'GSB-H-CAP1', 'standing-liquid', 'measured depth 4', 'limit 1')
    cap1_read = call(store, HANDOVER_TRAY, 'permit-read', permit='GSB-H-CAP1')
    check(cap1_read['status'] == 'issued' and cap1_read['began'] is None
          and 'start_basis' not in cap1_read, 'refused cap1 ticket mutated')

    # Applicant with cap 4: boundary inclusive (4 <= 4) -> original ticket starts.
    ready4 = call(store, HANDOVER_TRAY, 'permit-ready', permit='GSB-H-CAP4', station='wash')
    check(ready4['ready'] and ready4['blockers'] == [], f'cap4 readiness wrong: {ready4}')
    check(ready4['start_check']['reading']['depth'] == 4
          and ready4['start_check']['surface'] == closed_surface, 'cap4 start evidence wrong')
    cap4_started = call(store, HANDOVER_TRAY, 'permit-start', permit='GSB-H-CAP4',
                        station='wash', operator='op-zhao')
    check(cap4_started['status'] == 'running' and cap4_started['began']
          == {'operator': 'op-zhao', 'station': 'wash'}, f'cap4 start wrong: {cap4_started}')
    basis4 = cap4_started['start_basis']
    check(basis4['revision'] == 3 and basis4['surface'] == closed_surface
          and basis4['reading'] == EXPECTED_REFERENCE, f'cap4 start basis wrong: {basis4}')
    # Repeated start by the same applicant does not start a second operation.
    cap4_repeat = call(store, HANDOVER_TRAY, 'permit-start', permit='GSB-H-CAP4',
                       station='wash', operator='op-zhao')
    check(canonical(cap4_repeat) == canonical(cap4_started), 'repeat start changed ticket')
    expect_refusal(lambda: call(store, HANDOVER_TRAY, 'permit-start', permit='GSB-H-CAP4',
                                station='wash', operator='op-other'),
                   'already assigned to a different operator')
    cap4_finished = call(store, HANDOVER_TRAY, 'permit-finish', permit='GSB-H-CAP4',
                         station='wash', operator='op-zhao', observed=4)
    check(cap4_finished['status'] == 'completed', f'cap4 finish wrong: {cap4_finished}')
    cap4_finish_repeat = call(store, HANDOVER_TRAY, 'permit-finish', permit='GSB-H-CAP4',
                              station='wash', operator='op-zhao', observed=4)
    check(canonical(cap4_finish_repeat) == canonical(cap4_finished), 'repeat finish changed record')

    # Work is done; the gate is reopened before the receiver signs after restart.
    reopened = call(store, HANDOVER_TRAY, 'fixture-gate', movement='GSB-H-REOPEN',
                   order='GSB-H-PLUG', operator='tech-wei', position='open')
    check(reopened['revision'] == 4 and reopened['insert']['position'] == 'open',
          f'reopen after completion wrong: {reopened}')

    # A fresh store instance stands in for the receiver's restarted desk/process.
    restarted = TrayStore(store.root)
    d2_slip = call(restarted, HANDOVER_TRAY, 'handoff-file', delivery='GSB-H-D2',
                  permit='GSB-H-CAP4', receiver='recv-yu', shift=SHIFT)
    d2_read_before_ack = call(restarted, HANDOVER_TRAY, 'handoff-read', delivery='GSB-H-D2')
    doc2 = d2_read_before_ack['document']
    check(doc2['start_revision'] == 3 and doc2['start_predicted'] == 4
          and doc2['start_surface'] == closed_surface
          and doc2['start_reading'] == EXPECTED_REFERENCE,
          f'D2 does not bind the closed-state start basis: {doc2}')
    d2_ack = call(restarted, HANDOVER_TRAY, 'handoff-ack', delivery='GSB-H-D2',
                  receiver='recv-yu', digest=d2_slip['digest'], ack='STAMP-H2')
    check(d2_ack['status'] == 'acknowledged' and d2_ack['acknowledgement'] == 'STAMP-H2',
          'D2 ack failed after restart')
    d2_ack_repeat = call(restarted, HANDOVER_TRAY, 'handoff-ack', delivery='GSB-H-D2',
                         receiver='recv-yu', digest=d2_slip['digest'], ack='STAMP-H2')
    check(canonical(d2_ack_repeat) == canonical(d2_ack), 'repeat ack re-signed receipt')
    expect_refusal(lambda: call(restarted, HANDOVER_TRAY, 'handoff-ack', delivery='GSB-H-D2',
                                receiver='recv-yu', digest=d2_slip['digest'], ack='OTHER-STAMP'),
                   'different acknowledgement')
    d2_refile = call(restarted, HANDOVER_TRAY, 'handoff-file', delivery='GSB-H-D2',
                     permit='GSB-H-CAP4', receiver='recv-yu', shift=SHIFT)
    check(d2_refile['digest'] == d2_slip['digest']
          and canonical(d2_refile['document']) == canonical(d2_slip['document'])
          and d2_refile['acknowledgement'] == 'STAMP-H2',
          'duplicate handoff-file changed the signed document/digest')

    audit2 = call(restarted, HANDOVER_TRAY, 'handoff-audit', delivery='GSB-H-D2')
    check(audit2['verified'] and audit2['start_basis']['matches']
          and audit2['start_basis']['recomputed'] == EXPECTED_REFERENCE
          and audit2['start_basis']['revision'] == 3,
          f'D2 restart audit/start recheck failed: {audit2}')
    audit1 = call(restarted, HANDOVER_TRAY, 'handoff-audit', delivery='GSB-H-D1')
    check(audit1['verified'] and audit1['start_basis']['matches']
          and audit1['start_basis']['recomputed']['depth'] == 1
          and audit1['start_basis']['revision'] == 2,
          f'D1 original receipt audit failed: {audit1}')
    reopened_receipts = call(restarted, HANDOVER_TRAY, 'handoff-reopen',
                             deliveries=['GSB-H-D2', 'GSB-H-D1'])
    check(reopened_receipts['all_verified'], f'batch receipt reopen failed: {reopened_receipts}')

    # The earlier signature and imprint are still byte-for-byte readable.
    d1_reread = call(restarted, HANDOVER_TRAY, 'handoff-read', delivery='GSB-H-D1')
    check(canonical(d1_reread) == canonical(d1_ack), 'previous receipt/imprint changed')
    ledger = call(restarted, HANDOVER_TRAY, 'handoff-ledger', shift=SHIFT)
    check(len(ledger['deliveries']) == 2 and ledger['summary']['acknowledged'] == 2,
          f'handoff ledger wrong: {ledger["summary"]}')

    report['handover'] = {
        'tray': HANDOVER_TRAY,
        'plug_order': 'GSB-H-PLUG',
        'receipt': {k: receipt[k] for k in ('nominal', 'before', 'readback', 'removal', 'datum')},
        'open_state': {'revision': 2, 'well': open_well, 'surface': open_surface},
        'closed_state': {'revision': 3, 'well': closed_well, 'surface': closed_surface},
        'completed_while_open': {'permit': 'GSB-H-DONE', 'delivery': 'GSB-H-D1',
                                 'digest': d1_slip['digest'], 'ack': 'STAMP-H1',
                                 'audit_start_depth': audit1['start_basis']['recomputed']['depth'],
                                 'unchanged_after_restart': True},
        'pending_tickets': {
            'GSB-H-CAP1': {
                'cap': 1, 'issue_basis': issue_basis['GSB-H-CAP1'],
                'start_time_field_evidence': {'revision': ready1['start_check']['revision'],
                                              'depth': ready1['start_check']['reading']['depth'],
                                              'reason': ready1['start_check']['reason']},
                'start_allowed': False, 'refusal': cap1_error,
                'final_status': cap1_read['status']},
            'GSB-H-CAP4': {
                'cap': 4, 'issue_basis': issue_basis['GSB-H-CAP4'],
                'start_time_field_evidence': {'revision': ready4['start_check']['revision'],
                                              'depth': ready4['start_check']['reading']['depth'],
                                              'surface': ready4['start_check']['surface']},
                'start_allowed': True, 'operator': 'op-zhao',
                'start_basis': basis4,
                'observed': 4, 'reopen_revision': 4,
                'delivery': 'GSB-H-D2', 'digest': d2_slip['digest'], 'ack': 'STAMP-H2',
                'restart_audit': audit2['start_basis']},
        },
        'idempotency': {'repeat_start_identical': True, 'repeat_finish_identical': True,
                        'repeat_ack_identical': True, 'duplicate_file_identical': True,
                        'wrong_operator_start_refused': True,
                        'different_ack_refused': True},
        'all_receipts_verified': reopened_receipts['all_verified']}


def run_gsb(store):
    report = {'scenario': 'gsb-solo-1108-shift', 'yard': str(store.root), 'ok': False}
    cut_invariance(store, report.setdefault('fault1_cut_invariance', {}))
    main_west_strategy(store, report)
    plug_handover(store, report)
    report['ok'] = True
    report['summary'] = {
        'fault1_cut_invariant': report['fault1_cut_invariance']['consistent'],
        'fault2_absolute_target_readback':
            report['delivery_strategy']['receipt']['readback'] == 2,
        'manned_drain_signed':
            report['delivery_strategy']['manned_drain']['audit_matches'],
        'modes_on_west_tray': {
            key: value['decision'] for key, value in report['delivery_strategy']['mode_checks'].items()},
        'handover_cap1_started': False,
        'handover_cap4_started_and_signed':
            report['handover']['pending_tickets']['GSB-H-CAP4']['restart_audit']['matches'],
        'previous_receipt_preserved': True,
    }
    return report
