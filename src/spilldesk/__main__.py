"""Terminal interface for the drainage workbench."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .desk import ROUTES, catalog, perform
from .exercises import bench, demo, fuzz
from .gsb import run_gsb
from .httpdesk import Server, decode
from .store import TrayStore


def parser():
    root=argparse.ArgumentParser(description='Drainage survey workbench')
    root.add_argument('--yard',default='yard',help='directory holding tray journals')
    actions=root.add_subparsers(dest='command',required=True)
    operation=actions.add_parser('op',help='run an operation from a JSON envelope')
    operation.add_argument('token',choices=tuple(ROUTES))
    operation.add_argument('--input',default='-',help='file with request, or stdin')
    actions.add_parser('routes',help='list the accepted actions')
    actions.add_parser('demo',help='run commission and handoff')
    gsb=actions.add_parser('gsb',help='run the GSB shift acceptance walkthrough')
    gsb.add_argument('--reset',action='store_true',
                     help='clear the gsb-* tray journals in the yard before running')
    metric=actions.add_parser('bench',help='measure the profile calculation')
    metric.add_argument('--width',type=int,default=31)
    metric.add_argument('--count',type=int,default=12)
    fault=actions.add_parser('fuzz',help='challenge tile conflict isolation')
    fault.add_argument('--count',type=int,default=20)
    fault.add_argument('--seed',type=int,default=12)
    server=actions.add_parser('serve',help='start the HTTP workbench')
    server.add_argument('--host',default='127.0.0.1')
    server.add_argument('--port',type=int,default=8080)
    return root


def execute(args):
    if args.command=='bench':
        return bench(args.width,args.count)
    if args.command=='routes':
        return catalog()
    if args.command=='fuzz':
        with TemporaryDirectory(prefix='spilldesk-audit-') as directory:
            return fuzz(TrayStore(directory),args.count,args.seed)
    store=TrayStore(args.yard)
    if args.command=='op':
        payload=sys.stdin.read() if args.input=='-' else Path(args.input).read_bytes()
        return perform(store,args.token,decode(payload))
    if args.command=='demo':
        return demo(store)
    if args.command=='gsb':
        if args.reset:
            for tray in store.entries():
                if tray.startswith('gsb-'):
                    (store.root/f'{tray}.json').unlink(missing_ok=True)
                    (store.root/f'{tray}.lock').unlink(missing_ok=True)
        return run_gsb(store)
    with Server((args.host,args.port),store) as server:
        print(json.dumps({'status':'ready','port':server.server_port}),flush=True)
        try:
            server.serve_forever(poll_interval=0.05)
        except KeyboardInterrupt:
            pass
    return None


def main(argv=None):
    args=parser().parse_args(argv)
    try:
        result=execute(args)
    except (ValueError,OSError) as exc:
        print(json.dumps({'error':str(exc)},ensure_ascii=False),file=sys.stderr)
        return 1
    if result is not None:
        print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
