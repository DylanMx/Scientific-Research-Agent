"""End-to-end browser tests. Record route, status, hash; never persist request headers."""

import sys
import hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from .host import Host, submit, sql, save, RUN


def run(d):
    d.mkdir(parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-background-networking", "--disable-sync"],
        )
        page = browser.new_page(
            viewport={"width": 1480, "height": 1000}, accept_downloads=True
        )
        page.set_default_timeout(20000)
        errors = []
        page.on(
            "response",
            lambda r: save(
                d / "network.jsonl",
                [r.request.method, r.url.split("/", 3)[-1], r.status],
            ),
        )
        page.on("pageerror", lambda e: errors.append(str(e)[:140]))

        def login(h, u="A"):
            page.goto(h.url)
            page.fill("#token", h.tokens[u])
            page.click("#auth button")
            expect(page.locator("#online")).to_contain_text("已连接 · " + u)

        def shoot(name):
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=d / (name + ".png"), full_page=True)

        def state(name):
            expect(page.locator("#state")).to_have_text(name)
            try:
                expect(page.locator("#connection")).to_contain_text(
                    "已同步", timeout=16000
                )
            except Exception:
                print(
                    page.inner_text("#error"),
                    page.inner_text("#output")[:240],
                    flush=True,
                )
                shoot("diagnostic")
                raise

        def start(which, method="bm25"):
            page.locator("#examples button").nth(which).click()
            page.select_option("#method", method)
            page.click("#send")

        def click(text):
            page.get_by_role("button", name=text, exact=True).click()

        opts = dict(vectors=True, delay=0.55)
        with Host(d / "db", **opts) as h:
            login(h)
            shoot("workspace")
            start(0, "dense")
            expect(page.locator("#events li").first).to_be_visible()
            page.click("#stream")
            expect(page.locator("#connection")).to_contain_text("已暂停")
            page.click("#stream")
            state("执行完成")
            page.locator("#proof button").first.click()
            expect(page.locator(".excerpt")).to_be_visible()
            shoot("evidence")
            start(1)
            state("执行完成")
            assert page.locator(".metric").count() == 2
            shoot("metrics")
            start(2)
            state("执行完成")
            expect(page.locator("#output")).to_contain_text("不可比")
            shoot("hardware")
            first = page.locator("#recent button")
            first.nth(1).click()
            first.nth(0).click()
            expect(page.locator("#title")).to_contain_text("R029")
            start(3, "rrf")
            state("等待审批")
            shoot("draft")
            click("拒绝草案")
            state("已拒绝")
            start(3, "rrf")
            state("等待审批")
            p = h.a.get(RUN).json()["items"][0]["id"]
            port = h.port
            page.click("#logout")
            page.fill("#token", h.tokens["B"])
            page.click("#auth button")
            expect(page.locator("#online")).to_contain_text(" · B")
            assert page.locator("#recent button").count() == 0
            assert (
                page.evaluate(
                    """async ([p,t])=>(await fetch(p,{headers:{Authorization:"Bearer "+t}})).status""",
                    [RUN + "/" + p + "/draft", h.tokens["B"]],
                )
                == 404
            )
            save(
                d / "checks.jsonl",
                dict(before=h.p.pid, task=p, identity="B", denied=True),
            )
        with Host(d / "db", port=port, **opts) as h:
            login(h)
            page.locator("#recent button").first.click()
            state("等待审批")
            click("批准并保存")
            state("执行完成")
            shoot("report")
            with page.expect_download() as info:
                click("下载 HTML")
            f = info.value.path()
            digest = hashlib.sha256(f.read_bytes()).hexdigest()
            assert (
                digest
                == h.a.get(RUN + "/" + p + "/report/export?format=html").headers[
                    "X-Content-SHA256"
                ]
            )
            assert sql(
                d / "db/core/business.db", "select count(*) from operations"
            ) == [(1,)]
            page.set_viewport_size({"width": 390, "height": 844})
            shoot("mobile")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            save(
                d / "checks.jsonl",
                dict(after=h.p.pid, download=digest, version=browser.version),
            )
            page.set_viewport_size({"width": 1360, "height": 900})
            # Duplicate clicks while request is in flight must not create another job.
            page.locator("#examples button").first.click()
            page.evaluate(
                "document.querySelector('#send').click();document.querySelector('#send').click()"
            )
            state("执行完成")
            assert len(h.a.get(RUN).json()["items"]) == 6
        with Host(d / "short", ttl=3) as h:
            login(h)
            start(3)
            state("等待审批")
            state("审批已过期")
            shoot("expired")
        with Host(d / "risk", mode="MOCK_HTTP", window="sent") as h:
            submit(h.a)
            assert h.p.wait(30) == 71
        with Host(d / "risk", mode="MOCK_HTTP") as h:
            login(h)
            page.locator("#recent button").first.click()
            state("待人工核对")
            shoot("risk")
            assert "未确认 1" in page.inner_text("#budget")
            fragments = page.evaluate("""async()=>{const mod=await import('/assets/app.js'),result=[];
   const bytes=new TextEncoder().encode('id: 1\\r\\ndata: {"seq":1,\\r\\ndata: "detail":"批准"}\\r\\n\\r\\nid: 2\\ndata: {"seq":2}\\n');
   await mod.frames(new ReadableStream({start(c){for(const b of bytes)c.enqueue(Uint8Array.of(b));c.close()}}).getReader(),e=>result.push(e));return result}""")
            assert fragments == [dict(seq=1, detail="批准")]
        save(d / "checks.jsonl", dict(errors=errors, fragment=fragments))
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]))
