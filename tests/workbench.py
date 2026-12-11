"""Small in-memory trays for logic tests; entrypoint tests use TrayStore."""
from unittest import TestCase

from spilldesk.desk import ROUTES
from spilldesk.store import fresh


class Workbench(TestCase):
    def setUp(self):
        self.book = fresh('tile')

    def op(self, token, **body):
        return ROUTES[token].handler(self.book,body)

    def plan(self, **updates):
        default=dict(rows=3,columns=3,outlets=[[1,0]],wells={'cup':[1,2]},floor=0)
        return self.op('tray-register',**{**default,**updates})

    def scan(self, rows=None, origin=(0,0), scan='whole', probe='probe'):
        if rows is None:
            rows=[[8,8,8],[0,6,1],[8,8,8]]
        return self.op('scan-upload',scan=scan,probe=probe,origin=list(origin),rows=rows)

    def prepared(self):
        self.plan()
        self.scan()
        self.op('scan-seal',seal='sealed')
        return self.op('profile-certify',report='reference')

    def order(self, label='tool', method='cut', cell=None, destination=3, approve=True, **changes):
        request=dict(order=label,report='reference',author='fitter',method=method,
                     cell=cell or [1,1],destination=destination,max_removal=5)
        result=self.op('order-issue',**{**request,**changes})
        if approve:
            return self.op('order-approve',order=label,supervisor='lead')
        return result

    def issue(self, label='run', mode='drain', threshold=5, station='wash'):
        return self.op('permit-issue',permit=label,mode=mode,threshold=threshold,well='cup',station=station)

    def complete(self, label='run', mode='drain', threshold=5, observed=5):
        ticket=self.issue(label,mode,threshold)
        self.assertEqual(ticket['status'],'issued')
        self.op('permit-start',permit=label,station='wash',operator='hands')
        return self.op('permit-finish',permit=label,station='wash',operator='hands',observed=observed)

    def delivery(self, label='run', shift='day', receiver='desk'):
        self.complete(label)
        return self.op('handoff-file',delivery=label,permit=label,receiver=receiver,shift=shift)
