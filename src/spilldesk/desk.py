"""Tray-centered work orders shared by the terminal and inspection network."""
from dataclasses import dataclass
from typing import Callable

from .fixture import service as fixture
from .handover import service as handover
from .hydraulic import service as hydraulic
from .permit import service as permit
from .survey import service as survey
from .tray import service as tray
from .workorder import service as workorder
from .wire import Refusal, name, object_of


@dataclass(frozen=True)
class Action:
    token: str
    title: str
    handler: Callable
    change: bool = False

    def info(self):
        return {'action':self.token,'title':self.title,'path':f'/ops/{self.token}',
                'writes':self.change}


ACTIONS = (
    Action('tray-register','Register the tray and fixture blueprint',tray.register,True),
    Action('tray-read','Read the registered blueprint',tray.description),
    Action('tray-marks','List fixture marks in a row or column',tray.marks),
    Action('tray-section','Read the materials in one cross section',tray.cross_section),
    Action('well-read','Read location of a witness well',tray.witness_info),
    Action('scan-upload','Append a portable scan tile',survey.upload,True),
    Action('scan-coverage','Read coverage and missing positions',survey.coverage),
    Action('scan-trace','Trace a measurement to its scan files',survey.trace),
    Action('scan-seal','Seal a complete tray survey',survey.seal,True),
    Action('scan-read','Read a scan tile and receipt',survey.fragment),
    Action('profile','Measure residual waterlines',hydraulic.profile),
    Action('profile-certify','Certify a profile for rework',hydraulic.certify,True),
    Action('profile-read','Read an earlier profile certificate',hydraulic.read_report),
    Action('profile-trend','Compare the profile with the current fixture',hydraulic.trend),
    Action('height-read','Read measured or fitted height at one position',hydraulic.measure),
    Action('profile-changes','Compare the physical heights in two states',hydraulic.changes),
    Action('order-issue','File a rework instruction',workorder.issue,True),
    Action('order-approve','Approve an instruction as supervisor',workorder.approve,True),
    Action('order-cancel','Cancel an uninstalled order',workorder.cancel,True),
    Action('order-read','Read a rework instruction and approvals',workorder.get),
    Action('order-ledger','List instructions of a tray',workorder.ledger),
    Action('order-clearance','Read floor and stock margins',workorder.clearance_report),
    Action('fixture-apply','Fit an approved instruction at the controller',fixture.apply,True),
    Action('fixture-gate','Operate a fitted reversible insert',fixture.gate,True),
    Action('fixture-read','Inspect physical fixture state',fixture.inspect),
    Action('fixture-receipt','Read the fitted measurement from an order',fixture.receipt),
    Action('fixture-log','Read physical changes and movements',fixture.log),
    Action('permit-issue','Request a drainage or cleaning permit',permit.issue,True),
    Action('permit-start','Start a permitted operation',permit.start,True),
    Action('permit-finish','File observed depth at completion',permit.finish,True),
    Action('permit-read','Read a persisted permit',permit.read),
    Action('permit-ledger','List permits by station or mode',permit.ledger),
    Action('handoff-file','Send a completed operation to the receiver',handover.file_delivery,True),
    Action('handoff-ack','Confirm receipt with document digest',handover.acknowledge,True),
    Action('handoff-read','Read the signed handoff document',handover.read),
    Action('handoff-ledger','Review a shift handoff register',handover.ledger),
    Action('handoff-pending','Review work awaiting delivery or receipt',handover.pending),
    Action('handoff-compare','Compare two observations for the same well',handover.compare),
    Action('tray-tooling','Show approved tooling intervals',tray.tooling_map),
    Action('tray-controls','List mechanical control points',tray.control_marks),
    Action('scan-compare','Compare overlapping tray surveys',survey.compare),
    Action('scan-strip','Read the state of positions in a physical row',survey.inspect_strip),
    Action('scan-check','Verify a sealed reference against original scans',survey.seal_check),
    Action('profile-contour','Show measured residuals in an inspection window',hydraulic.contour),
    Action('profile-check','Compare frozen and current witness readings',hydraulic.certificate_matches),
    Action('order-stock','Review approved stock for a reference',workorder.stock_sheet),
    Action('order-compare','Compare two worksheets',workorder.compare),
    Action('order-queue','List orders assigned to a technician',workorder.operator_queue),
    Action('order-check','Check approval against the archived report',workorder.approval_check),
    Action('fixture-detach','Withdraw a closed fitted insert',fixture.detach,True),
    Action('fixture-detachments','Read the closed-insert withdrawal log',fixture.detachments),
    Action('fixture-occupancy','Read tray operation occupancy',fixture.occupancy),
    Action('permit-preview','Check likely clearance without filing a permit',permit.preview),
    Action('permit-ready','Check whether an issued permit can start',permit.readiness),
    Action('permit-operator','Read operations performed by a named technician',permit.operator_log),
    Action('permit-margin','Measure predicted and observed clearance against the permit',permit.withdrawal_margin),
    Action('handoff-audit','Verify the signed record from the completed operation',handover.audit),
    Action('handoff-shift','Collect a shift handoff sheet',handover.shift_sheet),
    Action('handoff-well','Read observed residuals for a witness well',handover.result_book),
    Action('handoff-receiving','List work waiting for a receiver',handover.receiving_queue),
    Action('scan-probes','Read probe contributions',survey.probe_roster),
    Action('outlet-readback','Inspect effective outlet heights',hydraulic.outlet_readback),
    Action('order-supervisor','Inspect issued supervisor approvals',workorder.supervisor_sheet),
    Action('order-conflicts','List orders competing for a tooling position',workorder.tooling_conflicts),
    Action('fixture-maintenance','Check access for fixture servicing',fixture.maintenance),
    Action('permit-capacity','Read current permit capacity for a shift',permit.shift_capacity),
    Action('handoff-reopen','Verify a batch of archived delivery receipts',handover.reopen_receipts),
    Action('handoff-deviations','List observation deviations in a shift',handover.deviations),
)
ROUTES = {action.token:action for action in ACTIONS}


def catalog():
    return {'routes':[action.info() for action in ACTIONS]}


def perform(store, token, raw):
    action = ROUTES.get(token)
    if action is None:
        raise Refusal('unknown operation')
    object_of(raw,('tray','request'))
    tray_name = name(raw['tray'],'tray')
    with store.open(tray_name,change=action.change) as book:
        if book['blueprint'] is None and token != 'tray-register':
            raise Refusal('tray is not registered')
        return action.handler(book,raw['request'])
