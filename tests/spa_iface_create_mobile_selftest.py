#!/usr/bin/env python3
"""Load the real create sheet in a phone-sized Chromium with a mock API."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time

from cdp_pipe import Browser, Tab

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = b"""<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/app.css"><link rel="stylesheet" href="/m/m.css">
<script type="importmap">{"imports":{"preact":"/vendor/preact.module.js","preact/hooks":"/vendor/hooks.module.js","htm":"/vendor/htm.module.js"}}</script>
<div id="root"></div><script type="module">
import {h, render} from "/vendor/preact.module.js";
import {LoadIfaceSheet} from "/js/iface.js";
import {Store} from "/js/store.js";
import {setModalRenderer} from "/js/ui.js";
Store.nodes = [{id:"fixture", name:"fixture", endpoint_host:"192.0.2.1"}];
Store.apply = () => {};
Store.poll = () => new Promise(() => {}); // success should not wait for a fresh poll
setModalRenderer(() => render(null, document.querySelector("#root")));
const origFetch = fetch;
window.requests = 0;
window.fetch = (url, opts) => {
  if (!String(url).endsWith("/api/iface/create")) return origFetch(url, opts);
  window.requests++;
  if (window.requests === 1) return Promise.reject(new TypeError("Mock network error"));
  return Promise.resolve(new Response(JSON.stringify({ok:true}), {headers:{"Content-Type":"application/json"}}));
};
render(h(LoadIfaceSheet, {node:"fixture", pre:{proto:"wg",iface:"wgtest",subnet:"10.91.0.0/24",port:51123}}), document.querySelector("#root"));
</script>"""


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path == "/fixture":
            return self.respond(FIXTURE, "text/html")
        if self.path.startswith("/api/"):
            return self.respond(json.dumps({"ok": True, "categories": []}).encode(), "application/json")
        return super().do_GET()

    def respond(self, body, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def wait(tab, expression):
    until = time.monotonic() + 8
    while time.monotonic() < until:
        result = tab.ev(expression)
        if result:
            return result
        time.sleep(0.05)
    errors = tab.mine("Runtime.exceptionThrown")
    raise AssertionError(f"Mobile form did not reach expected state: {expression}; {errors[-2:]}")


def main():
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=ROOT)) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        browser = None
        try:
            browser = Browser()
            tab = Tab(browser)
            browser.send("Emulation.setDeviceMetricsOverride",
                         {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True},
                         session=tab.s)
            tab.goto(f"http://127.0.0.1:{server.server_port}/fixture")
            button = """[...document.querySelectorAll("button")].find(b => b.textContent.trim() === "Create")"""
            wait(tab, f"!!({button}) && !({button}).disabled")
            assert tab.ev("innerWidth === 390")
            tab.ev(f"{{const b = {button}; b.click(); b.click();}}")
            wait(tab, f"""document.querySelector('[role="alert"]')?.textContent.includes('Mock network error')
                          && !({button}).disabled""")
            assert tab.ev("window.requests") == 1, "double tap issued a duplicate request"
            assert tab.ev("""[...document.querySelectorAll('input')].some(i => i.value === 'wgtest')""")
            tab.ev(f"({button}).click()")
            wait(tab, "window.requests === 2 && !document.querySelector('#root').firstChild")
            print("PASS: phone-sized create sheet recovers, preserves input, suppresses double tap and closes on retry")
        finally:
            if browser:
                browser.close()
            server.shutdown()


if __name__ == "__main__":
    main()
