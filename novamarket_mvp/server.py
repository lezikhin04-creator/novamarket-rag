"""NovaMarket workstation for interactive local retrieval."""
from http.server import ThreadingHTTPServer
import argparse
import json
import webbrowser

from .web import Handler
from .gateway import analyse, presets
from .client import Ollama, LabError, CHAT, EMBED
from .snapshot import verify, INFO
from pathlib import Path
ROOT = Path(__file__).resolve().parent
STATIC = {"/":("live.html","text/html"), "/live.js":("live.js","text/javascript"),
          "/live.css":("live.css","text/css"), "/ui.js":("ui.js","text/javascript"),
          "/ui.css":("ui.css","text/css")}


class LiveHandler(Handler):
    def do_GET(self):
        if not self.local():
            return self.send({},403)
        if self.path=="/examples":
            with Ollama() as api:
                try:
                    tags=api.tags()
                except LabError:
                    tags={}
            data=presets()
            data["hybrid"]=tags.get(EMBED,{}).get("digest")==INFO["digest"]
            data["qwen"]=CHAT in tags
            return self.send(data)
        if self.path in STATIC:
            path,kind=STATIC[self.path]
            return self.send((ROOT/"static"/path).read_bytes(),kind=kind)
        self.send({},404)

    def do_POST(self):
        if not self.local() or self.path!="/analyse" or self.headers.get_content_type()!="application/json":
            return self.send({},403)
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=32768:
                raise ValueError
            payload=json.loads(self.rfile.read(size))
        except (ValueError,OverflowError,RecursionError):
            return self.send({"status":"invalid"},400)
        if not isinstance(payload,dict) or payload.get("profile","full")!="full":
            return self.send({"status":"invalid"},400)
        self.send(analyse(payload))


def serve(port=0, open_page=False):
    if not 0<=port<=65535 or port in (8501,8502,8503,8504,11434):
        raise ValueError("Выберите отдельный локальный порт")
    verify(documents=True)
    with ThreadingHTTPServer(("127.0.0.1",port),LiveHandler) as http:
        url=f"http://127.0.0.1:{http.server_port}/"
        print(url,flush=True)
        if open_page:
            print("NovaMarket MVP · Оставьте окно открытым. Для остановки нажмите Ctrl+C.",flush=True)
            webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--open",action="store_true")
    args=parser.parse_args()
    serve(args.port,args.open)
