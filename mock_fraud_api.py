# mock_fraud_api.py
# Mock REST API for the fraud project. It mimics a real data source that
# 1) accepts a CSV upload via POST /upload and
# 2) serves the records back in paginated batches via GET /data?page=1&page_size=100
# 3) supports incremental extraction via GET /data?since=<purchase_time>
#    (returns only records with purchase_time newer than the watermark)

import csv
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

_mock_server = None  # global handle so a re-run can stop the previous instance


def start_mock_fraud_api(port=8002, page_size=100):
    """Start the mock fraud API on a background thread."""
    store = {'records': []}

    class FraudApiHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            if not self.path.startswith('/upload'):
                self.send_response(404)
                self.end_headers()
                return

            length = int(self.headers.get('Content-Length', 0))
            raw = self.rfile.read(length)
            try:
                text = raw.decode('utf-8')
                reader = csv.DictReader(io.StringIO(text))
                store['records'] = [row for row in reader]
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'status': 'ok', 'records': len(store['records'])}).encode())
            except Exception as e:
                self.send_response(400)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'error': str(e)}).encode())

        def do_GET(self):
            if not self.path.startswith('/data'):
                self.send_response(404)
                self.end_headers()
                return

            qs = parse_qs(urlparse(self.path).query)
            page = int(qs.get('page', ['1'])[0])
            size = int(qs.get('page_size', [str(page_size)])[0])
            # Incremental fetch: ?since=<purchase_time> returns only newer records
            since = qs.get('since', [None])[0]
            records = [r for r in store['records'] if not since or r.get('purchase_time', '') > since]
            start = (page - 1) * size
            body = json.dumps(records[start:start + size]).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    global _mock_server
    # stop any previous instance so code changes take effect on re-run
    try:
        _mock_server.shutdown()
        print('Stopped previous mock API instance')
    except Exception:
        pass

    try:
        _mock_server = ThreadingHTTPServer(('127.0.0.1', port), FraudApiHandler)
        threading.Thread(target=_mock_server.serve_forever, daemon=True).start()
        print(f'Mock fraud API running on http://127.0.0.1:{port}')
        print('POST /upload  -> upload CSV text')
        print('GET  /data    -> paginated JSON records (?since=<purchase_time> for incremental)')
    except OSError:
        print(f'Mock fraud API already running on port {port}')