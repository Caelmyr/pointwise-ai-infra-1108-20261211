from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from spilldesk.__main__ import main
from spilldesk.desk import catalog, perform
from spilldesk.exercises import bench, demo, fuzz
from spilldesk.httpdesk import Server, decode, request_body
from spilldesk.store import TrayStore
from spilldesk.wire import Refusal


class TestEntry(TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path=Path(directory.name)
        self.store=TrayStore(self.path)

    def reply(self,*arguments):
        stdout=io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(('--yard',str(self.path),*arguments)),0)
        return json.loads(stdout.getvalue())

    def test_persisted_cli_commission_and_ticket_reopen(self):
        original=self.reply('demo')
        self.assertEqual(original['permit']['reading']['depth'],2)
        self.assertEqual(original['handoff']['status'],'acknowledged')
        request=self.path/'request.json'
        request.write_text(json.dumps({'tray':'commission','request':{'delivery':'dispatch'}}))
        downloaded=self.reply('op','handoff-read','--input',str(request))
        self.assertEqual(downloaded,original['handoff'])
        self.assertEqual(self.reply('demo'),original)

    def test_lock_serializes_simultaneous_scan_retries(self):
        demo(self.store)
        request={'tray':'commission','request':{'scan':'full','probe':'probe',
                 'origin':[0,0],'rows':[[8,8,8],[0,6,1],[8,8,8]]}}
        with ThreadPoolExecutor(max_workers=3) as threads:
            results=list(threads.map(lambda _:perform(self.store,'scan-upload',request),range(6)))
        self.assertTrue(all(row['replayed'] for row in results))
        self.assertEqual(len({row['imprint'] for row in results}),1)
        scans=perform(TrayStore(self.path),'scan-coverage',{'tray':'commission','request':{}})
        self.assertEqual(len(scans['scans']),1)

    def test_transaction_discards_unpublished_proposals_after_failure(self):
        demo(self.store)
        path=self.path/'commission.json'
        original=path.read_bytes()
        with self.assertRaises(RuntimeError):
            with self.store.open('commission',change=True) as data:
                data['fitting']['cuts'].clear()
                raise RuntimeError('device ruled the request out')
        self.assertEqual(path.read_bytes(),original)
        self.assertEqual(len(list(self.path.iterdir())),2)

    def test_json_input_rejects_duplicate_fields_and_incomplete_body(self):
        with self.assertRaisesRegex(Refusal,'repeated JSON field'):
            decode('{"tray":"test","tray":"other"}')
        with self.assertRaisesRegex(Refusal,'numeric value'):
            decode('{"height":Infinity}')
        with self.assertRaisesRegex(Refusal,'incomplete'):
            request_body({'Content-Length':'6'},io.BytesIO(b'{}'))
        with self.assertRaisesRegex(Refusal,'too large'):
            request_body({'Content-Length':'20000000'},io.BytesIO())

    def test_read_only_http_uses_persisted_application(self):
        demo(self.store)
        with Server(('127.0.0.1',0),self.store,log_requests=False) as server:
            thread=Thread(target=server.serve_forever,kwargs={'poll_interval':0.01},daemon=True)
            thread.start()
            base=f'http://127.0.0.1:{server.server_port}'
            try:
                with urlopen(base+'/healthz',timeout=2) as answer:
                    self.assertEqual(json.load(answer),{'status':'ready','trays':1})
                with urlopen(base+'/routes',timeout=2) as answer:
                    self.assertEqual(json.load(answer),catalog())
                payload=json.dumps({'tray':'commission','request':{'permit':'first'}}).encode()
                with urlopen(Request(base+'/ops/permit-read',data=payload),timeout=2) as answer:
                    self.assertEqual(json.load(answer)['completed']['observed'],2)
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(Request(base+'/ops/permit-read',data=b'{}'),timeout=2)
                with rejected.exception as response:
                    self.assertEqual(response.code,400)
                    self.assertIn('fields missing',json.load(response)['error'])
            finally:
                server.shutdown()
                thread.join(timeout=2)

    def test_zero_dependency_benchmark_has_p95_and_memory(self):
        data=bench(5,3)
        self.assertEqual((data['cells'],data['iterations']),(25,3))
        self.assertGreater(data['p95_ms'],0)
        self.assertGreater(data['peak_bytes'],0)
        self.assertGreater(data['throughput_per_s'],0)

    def test_fault_exercise_never_overwrites_archived_readings(self):
        result=fuzz(self.store,3,127)
        self.assertEqual(result,{'iterations':3,'seed':127,'conflicts_rejected':3})
        self.assertEqual(len(self.store.entries()),3)

    def test_registry_operation_paths_and_roles_are_consistent(self):
        items=self.reply('routes')['routes']
        self.assertEqual(len({item['path'] for item in items}),len(items))
        locks={item['action']:item['writes'] for item in items}
        self.assertTrue(locks['fixture-apply'])
        self.assertFalse(locks['fixture-log'])

    def test_invalid_journal_cannot_be_opened_as_a_different_tray(self):
        demo(self.store)
        wrong=self.path/'false.json'
        wrong.write_bytes((self.path/'commission.json').read_bytes())
        with self.assertRaisesRegex(Refusal,'could not be verified'):
            perform(self.store,'tray-read',{'tray':'false','request':{}})
