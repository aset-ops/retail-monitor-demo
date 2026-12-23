import sys, threading, socket, tempfile
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from app import Handler, ThreadingHTTPServer
from agent import collect, send
from collector import Telemetry
from playwright.sync_api import sync_playwright
Path("docs").mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as d:
    class Live(Handler):
        mode="live"
        token="local-qa-token-only"
        telemetry=Telemetry(Path(d)/"qa.db")
    live=ThreadingHTTPServer(("127.0.0.1",0),Live)
    sample=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    for server in (live,sample):
        threading.Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{live.server_port}"
    good={"host":"127.0.0.1","port":live.server_port}
    with socket.socket() as offline:
        offline.bind(("127.0.0.1",0))
        bad={"host":"127.0.0.1","port":offline.getsockname()[1]}
        # Each lab agent performs actual local TCP and disk probes.
        for name, cameras, pos, link in (
            ("Lab-01",[good,good],[good],good),
            ("Lab-02",[good,bad],[good],good),
            ("Lab-03",[good],[bad],bad)):
            config={"site":name,"region":"Local lab","network_probe":link,"cameras":cameras,"pos":pos}
            for _ in range(4):
                send(url,Live.token,collect(config))
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
        page=browser.new_page(viewport={"width":1440,"height":1000},device_scale_factor=1)
        for port, name, select, expected in (
            (sample.server_port,"dashboard","Branch 03","8"),
            (live.server_port,"live-agents","Lab-02","3")):
            page.goto(f"http://127.0.0.1:{port}")
            page.get_by_role("button",name=select,exact=True).click()
            assert page.locator("#summary .tile:first-child strong").inner_text()==expected
            page.screenshot(path=f"docs/{name}.jpg",type="jpeg",quality=88,full_page=True)
            # Verify filter actually changes the visible list.
            page.locator("#filter").select_option("critical")
            assert page.locator("#rows tr").count()>0
            assert all("Critical" in row for row in page.locator("#rows tr").all_text_contents())
            page.locator("#filter").select_option("all")
        page.goto(f"http://127.0.0.1:{sample.server_port}/smart")
        page.get_by_role("button",name="Branch 01 HDD Normal").click()
        assert page.locator("#detail .status").inner_text()=="Normal"
        page.screenshot(path="docs/smart-normal.jpg",type="jpeg",quality=88,full_page=True)
        page.get_by_role("button",name="Branch 04 HDD Critical").click()
        assert page.locator("#detail .status").inner_text()=="Critical"
        assert "Pending sectors: 4" in page.locator("#detail .callout").inner_text()
        page.screenshot(path="docs/smart-critical.jpg",type="jpeg",quality=88,full_page=True)
        browser.close()
    for server in (live,sample):server.shutdown();server.server_close()
print("Browser QA and screenshots passed.")
