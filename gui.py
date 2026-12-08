
import json
import os
import sys
import threading
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

import assembler

assembler.QUIET = True                       # no console printing while in the GUI
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FILE = "TESTFW.txt"


def source_files():
    """The .txt files in this folder that look like source programs."""
    names = []
    for name in sorted(os.listdir(HERE)):
        if not name.lower().endswith(".txt"):
            continue
        if "_student_" in name or name.lower().endswith("_obj.txt"):
            continue                          # our outputs and answer keys
        names.append(name)
    return names


class Handler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        pass                                  # keep the terminal quiet

    def send(self, status, body, content_type):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status, obj):
        self.send(status, json.dumps(obj), "application/json")

    def do_GET(self):
        url = urlparse(self.path)

        if url.path == "/":
            page = open(os.path.join(HERE, "gui.html"), encoding="utf-8").read()
            self.send(200, page, "text/html")

        elif url.path == "/files":
            self.send_json(200, {"files": source_files(), "default": DEFAULT_FILE})

        elif url.path == "/file":
            name = os.path.basename(parse_qs(url.query).get("name", [""])[0])
            path = os.path.join(HERE, name)
            if name == "" or not os.path.isfile(path):
                self.send_json(404, {"error": "There is no file called " + name + " in this folder."})
                return
            text = open(path, encoding="utf-8", errors="replace").read()
            self.send_json(200, {"name": name, "text": text})

        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        if urlparse(self.path).path != "/assemble":
            self.send_json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", 0))
        request = json.loads(self.rfile.read(length).decode("utf-8"))
        name = os.path.basename(request.get("name") or "PROGRAM.txt")
        text = request.get("text", "")

        try:
            result = assembler.assemble(text, name)
        except Exception as e:                # never let the GUI die
            self.send_json(200, {"crash": type(e).__name__ + ": " + str(e)})
            return

        # Save the three output files next to gui.py
        base = name[:-4] if name.lower().endswith(".txt") else name
        assembler.write_outputs(result, os.path.join(HERE, base))
        result["saved"] = [base + "_student_obj.txt", base + "_student_trace.txt",
                           base + "_student_rearranged.txt"]
        self.send_json(200, result)


def main():
    global DEFAULT_FILE
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) > 0:
        DEFAULT_FILE = os.path.basename(args[0])

    server = None
    for port in range(8000, 8050):           # first free port
        try:
            server = HTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        print("Could not find a free port between 8000 and 8049.")
        return

    url = "http://127.0.0.1:" + str(server.server_port) + "/"
    print("Assembler GUI running at", url)
    print("Press Ctrl+C to stop.")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
