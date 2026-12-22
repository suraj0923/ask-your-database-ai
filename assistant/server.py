"""Small local web page. Listens on this computer only: python -m assistant.server"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .service import answer
from .warehouse import ensure

PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ask the hospital warehouse</title>
<style>body{font:16px/1.5 system-ui;max-width:760px;margin:auto;padding:20px;color:#162538}
input{width:100%;box-sizing:border-box;padding:10px;font:inherit}button{margin:10px 0;padding:9px 16px}
td,th{padding:6px 10px;border-bottom:1px solid #ddd;text-align:left}div{overflow:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>
<h1>Ask the hospital warehouse</h1><p>Fictional data, 2024 and 2025.</p>
<form><input id="q" maxlength="500" value="top 3 departments by return rate in 2025"><button>Ask</button></form>
<p id="note" aria-live="polite"></p><div><table id="out"></table></div><pre id="sql"></pre>
<script>
const $=id=>document.getElementById(id);
document.querySelector('form').onsubmit=async e=>{e.preventDefault();$('out').textContent='';$('sql').textContent='';
const r=await (await fetch('/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:$('q').value})})).json();
if(r.status!=='ok'){$('note').textContent=r.message;return}
$('note').textContent='Understood as: '+r.understood+(r.suppressed?' ('+r.suppressed+' small groups hidden)':'');
for(const row of [r.columns,...r.rows]){const tr=$('out').insertRow();for(const v of row)tr.insertCell().textContent=v===null?'hidden':v}
$('sql').textContent=r.sql};
</script>"""


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def local_host(self):
        # Refusing other Host names blocks DNS rebinding from websites you visit.
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"localhost:{port}", f"127.0.0.1:{port}")

    def do_GET(self):
        if self.path != "/" or not self.local_host():
            return self.reply(404, "{}")
        self.reply(200, PAGE, "text/html")

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if (self.path != "/ask" or not self.local_host() or not 0 < length <= 4000
                    or self.headers.get("Content-Type") != "application/json"):
                return self.reply(400, "{}")
            question = json.loads(self.rfile.read(length))["question"]
            if not isinstance(question, str):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.reply(400, "{}")
        self.reply(200, json.dumps(answer(question)))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ensure()
    print("Open http://localhost:8000  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
