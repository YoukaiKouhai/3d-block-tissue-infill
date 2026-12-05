"""Optional browser parity check. Install playwright and Chrome, then run as a module."""

import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright
from .parity import ROOT, FIXTURES


def main():
    SimpleHTTPRequestHandler.extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".mjs": "text/javascript",
        ".wasm": "application/wasm",
    }
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT / "web"))
    with (
        ThreadingHTTPServer(("127.0.0.1", 0), handler) as server,
        sync_playwright() as runtime,
    ):
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = runtime.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page()
            page.on(
                "console", lambda msg: print(msg.text) if msg.type == "error" else None
            )
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            for case in json.loads(FIXTURES.read_text()):
                digest = page.evaluate(
                    """async config=>{
                  const worker=new Worker('./worker.mjs',{type:'module'});
                  try {
                    const result=await new Promise((resolve,reject)=>{
                      const timer=setTimeout(()=>reject(new Error('Worker timeout')),60000);
                      worker.onmessage=({data})=>{clearTimeout(timer);data.error?reject(new Error(data.error)):resolve(data.result);};
                      worker.onerror=e=>{clearTimeout(timer);reject(new Error(e.message));};
                      worker.postMessage({id:1,config});
                    });
                    const data=new DataView(new ArrayBuffer(38*result.x.length));
                    for(let i=0;i<result.x.length;i++){
                      let off=38*i;
                      for(const k of ['x','y','z','r']){data.setFloat64(off,result[k][i],true);off+=8;}
                      data.setInt32(off,result.parent_id[i],true);
                      data.setUint8(off+4,result.anchored_flag[i]);data.setUint8(off+5,result.wall_flags[i]);
                    }
                    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data.buffer)),v=>v.toString(16).padStart(2,'0')).join('');
                  }finally{worker.terminate();}
                }""",
                    case["config"],
                )
                assert digest == case["sha256"], (case["config"], digest)
                print("Chrome worker:", digest)
            browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
