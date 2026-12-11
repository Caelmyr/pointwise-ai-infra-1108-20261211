#!/usr/bin/env bash
# GSB shift acceptance — rerunnable verification from the repository normal entry.
#
#   bash scripts/gsb_verify.sh
#
# It runs, fully offline and with the Python standard library only:
#   1. the whole unittest suite (including the two fault regression tests and
#      the end-to-end GSB scenario);
#   2. the duty-officer walkthrough through `python -m spilldesk gsb`, which
#      drives the same perform() dispatcher as `op` and the HTTP desk:
#      archived west/east scans -> sealed reference -> cut-invariance matrix
#      -> west absolute target 2 assembly -> threshold-1 manned drainage
#      -> completion -> receiver acknowledgement -> plug-tray shift handover
#      with start-time field re-check and restart audit;
#   3. historical/read-only queries through the normal `op` entry against the
#      persisted yard, with hard assertions on the signed start evidence;
#   4. the legacy commission demo and README example query, proving existing
#      commands and historical reads still work.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/src"

YARD="${GSB_YARD:-yard-gsb}"
WORK="${GSB_WORK:-run-gsb}"
rm -rf "$WORK"
mkdir -p "$WORK/resp"

OP=(python3 -m spilldesk --yard "$YARD" op)

query() {  # query <response-file> <envelope-json>
  local out="$1" envelope="$2"
  printf '%s' "$envelope" | "${OP[@]}" "$3" > "$WORK/resp/$out"
}

echo "======================================================================"
echo "STEP 1/4  unittest suite (fault regressions + GSB scenario)"
echo "======================================================================"
python3 -m unittest discover -s tests

echo "======================================================================"
echo "STEP 2/4  GSB walkthrough via the normal module entry: gsb --reset"
echo "======================================================================"
python3 -m spilldesk --yard "$YARD" gsb --reset > "$WORK/gsb-report.json"
python3 - "$WORK/gsb-report.json" <<'PY'
import json, sys
report = json.load(open(sys.argv[1], encoding='utf-8'))
s = report['summary']
expected = {
    'fault1_cut_invariant': True,
    'fault2_absolute_target_readback': True,
    'manned_drain_signed': True,
    'handover_cap4_started_and_signed': True,
    'previous_receipt_preserved': True,
}
for key, want in expected.items():
    assert s[key] is want, (key, s[key])
assert s['modes_on_west_tray'] == {
    'manned_drain': 'completed-and-signed',
    'unmanned_overnight': 'issued',
    'immersion_soak': 'refused'}, s['modes_on_west_tray']
print('[PASS] gsb report ok; summary =', json.dumps(s, ensure_ascii=False))
f1 = report['fault1_cut_invariance']
print('[PASS] fault-1 cut invariance across', len(f1['variants']),
      're-cuts + prescribed west3/east2 split; all depth = 4 at threshold 4')
strat = report['delivery_strategy']
print('[PASS] fault-2 west order receipt:', json.dumps(strat['receipt'], ensure_ascii=False),
      '-> live [1,1] =', strat['field_readback_at_1_1'],
      '; post-cut residual =', strat['live_well']['depth'])
h = report['handover']
print('[PASS] handover cap-1 refused at closed-plug start:',
      h['pending_tickets']['GSB-H-CAP1']['start_time_field_evidence'])
print('[PASS] handover cap-4 started on original ticket and restart audit depth =',
      h['pending_tickets']['GSB-H-CAP4']['restart_audit']['recomputed']['depth'])
PY

echo "======================================================================"
echo 'STEP 3/4  persisted-yard historical queries through the op entry'
echo "======================================================================"
query audit-main.json      '{"tray":"gsb-west","request":{"delivery":"GSB-MAIN-D1"}}' handoff-audit
query audit-h-d1.json      '{"tray":"gsb-handover","request":{"delivery":"GSB-H-D1"}}' handoff-audit
query audit-h-d2.json      '{"tray":"gsb-handover","request":{"delivery":"GSB-H-D2"}}' handoff-audit
query report-w-ref.json    '{"tray":"gsb-west","request":{"report":"GSB-W-REF"}}' profile-read
query receipt-w-cut2.json  '{"tray":"gsb-west","request":{"order":"GSB-W-CUT2"}}' fixture-receipt
query permit-cap4.json     '{"tray":"gsb-handover","request":{"permit":"GSB-H-CAP4"}}' permit-read
query fixture-h.json       '{"tray":"gsb-handover","request":{}}' fixture-read
query reopen-batch.json    '{"tray":"gsb-handover","request":{"deliveries":["GSB-H-D2","GSB-H-D1"]}}' handoff-reopen
query ledger-west.json     '{"tray":"gsb-west","request":{}}' permit-ledger
python3 - "$WORK/resp" <<'PY'
import json, sys
from pathlib import Path
r = Path(sys.argv[1])
def load(name): return json.loads((r/name).read_text(encoding='utf-8'))
a_main = load('audit-main.json')
a_d1 = load('audit-h-d1.json')
a_d2 = load('audit-h-d2.json')
assert a_main['verified'] and a_main['start_basis']['matches']
assert a_main['start_basis']['recomputed']['depth'] == 1
assert a_d1['verified'] and a_d1['start_basis']['matches']
assert a_d1['start_basis']['recomputed']['depth'] == 1 and a_d1['start_basis']['revision'] == 2
assert a_d2['verified'] and a_d2['start_basis']['matches']
assert a_d2['start_basis']['recomputed'] == {'cell':[1,2],'height':1,'waterline':5,
                                            'depth':4,'condition':'connected'}
assert a_d2['start_basis']['revision'] == 3
ref = load('report-w-ref.json')
assert ref['state'] == 'reference' and ref['wells']['hole']['depth'] == 4
receipt = load('receipt-w-cut2.json')
assert (receipt['nominal'], receipt['readback'], receipt['removal']) == (2, 2, 4)
cap4 = load('permit-cap4.json')
assert cap4['status'] == 'completed' and cap4['began']['operator'] == 'op-zhao'
assert cap4['completed']['observed'] == 4
assert cap4['start_basis']['reading']['depth'] == 4
fixture = load('fixture-h.json')
assert fixture['revision'] == 4 and fixture['insert']['position'] == 'open'
batch = load('reopen-batch.json')
assert batch['all_verified'] is True and len(batch['receipts']) == 2
ledger = load('ledger-west.json')
assert {row['permit']: row['status'] for row in ledger['permits']}['GSB-MAIN-DRAIN'] == 'completed'
print('[PASS] op historical queries: receipts, reference report, absolute receipt,')
print('       cap-4 start basis, final reopened fixture and batch reopen all verified')
PY

echo "======================================================================"
echo "STEP 4/4  legacy commission demo + README example + routes"
echo "======================================================================"
python3 -m spilldesk --yard yard demo > "$WORK/demo.json"
python3 -m spilldesk --yard yard op profile --input examples/profile.json > "$WORK/profile-commission.json"
python3 -m spilldesk routes > "$WORK/routes.json"
python3 - "$WORK" <<'PY'
import json, sys
from pathlib import Path
w = Path(sys.argv[1])
demo = json.loads((w/'demo.json').read_text(encoding='utf-8'))
assert demo['permit']['reading']['depth'] == 2
assert demo['handoff']['status'] == 'acknowledged'
profile = json.loads((w/'profile-commission.json').read_text(encoding='utf-8'))
assert profile['wells']['vat']['depth'] == 2
routes = json.loads((w/'routes.json').read_text(encoding='utf-8'))
assert len(routes['routes']) >= 60
print('[PASS] legacy demo (depth 2, signed), examples/profile.json and routes still work')
PY

echo
echo "======================================================================"
echo "ALL GSB VERIFICATION STEPS PASSED (offline, stdlib only)"
echo "Report: $WORK/gsb-report.json   Yard: $YARD/"
echo "Fault 1 fix: hydraulic flood solves the merged grid (cut-independent)"
echo "Fault 2 fix: order destination is an absolute elevation (readback == 2)"
echo "======================================================================"
