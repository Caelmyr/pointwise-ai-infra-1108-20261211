"""Local JSON workbench for shop-floor dispatch and acknowledgement."""
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import urlsplit

from .desk import ROUTES, catalog, perform
from .wire import Refusal


MAX_BODY = 2_097_152


def decode(data):
    def exclusive(pairs):
        result = {}
        for key,value in pairs:
            if key in result:
                raise Refusal(f'repeated JSON field {key}')
            result[key] = value
        return result

    def refuse_number(token):
        raise Refusal(f'not a JSON numeric value: {token}')

    return json.loads(data,object_pairs_hook=exclusive,parse_constant=refuse_number)


def request_body(headers, stream):
    size = headers.get('Content-Length','')
    if not size.isdecimal() or len(size)>8:
        raise Refusal('valid Content-Length required')
    count = int(size)
    if count>MAX_BODY:
        raise Refusal('request too large')
    raw = stream.read(count)
    if len(raw)!=count:
        raise Refusal('incomplete JSON request body')
    return decode(raw)


class Handler(BaseHTTPRequestHandler):
    def respond(self,status,body):
        raw = (json.dumps(body,ensure_ascii=False,allow_nan=False)+'\n').encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/healthz':
            self.respond(HTTPStatus.OK,{'status':'ready','trays':len(self.server.desk.entries())})
        elif path == '/routes':
            self.respond(HTTPStatus.OK,catalog())
        else:
            self.respond(HTTPStatus.NOT_FOUND,{'error':'unknown route'})

    def do_POST(self):
        path = urlsplit(self.path).path
        operation = path.removeprefix('/ops/') if path.startswith('/ops/') else None
        if operation not in ROUTES:
            self.respond(HTTPStatus.NOT_FOUND,{'error':'unknown operation'})
            return
        try:
            request = request_body(self.headers,self.rfile)
            answer = perform(self.server.desk,operation,request)
        except (ValueError,UnicodeError) as exc:
            self.respond(HTTPStatus.BAD_REQUEST,{'error':str(exc)})
        except OSError:
            self.respond(HTTPStatus.SERVICE_UNAVAILABLE,{'error':'tray journal unavailable'})
        else:
            self.respond(HTTPStatus.OK,answer)

    def log_message(self,format,*args):
        if self.server.log_requests:
            super().log_message(format,*args)


class Server(ThreadingHTTPServer):
    def __init__(self,address,desk,*,log_requests=True):
        self.desk = desk
        self.log_requests = log_requests
        super().__init__(address,Handler)
