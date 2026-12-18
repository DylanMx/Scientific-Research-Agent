"""Capture real installed UI. No credentials, network traces or browser profiles in exports."""
from pathlib import Path
import sys,os,time,subprocess,tempfile,json
from .showcase import Host,need,sql

def tour(out,encoder=None):
    from playwright.sync_api import sync_playwright,expect
    out.mkdir(exist_ok=True,parents=True)
    trace=[]
    errors=[]
    with tempfile.TemporaryDirectory() as d, Host(Path(d),delay=.8) as host,sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,channel='chrome' if os.name=='nt' else None,
                args=['--disable-background-networking','--disable-sync'])
        page=browser.new_page(viewport=dict(width=1440,height=920))
        page.set_default_timeout(14000)
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.on('response',lambda r: trace.append([r.request.method,r.url.replace(host.url,''),r.status]))
        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(host.url+'/') else r.abort())
        page.goto(host.url)
        page.fill('#token',host.tokens['A'])
        page.click('#auth button')
        expect(page.locator('#online')).to_contain_text('已连接')
        need(not page.input_value('#token'),'credential')
        enc=None
        if encoder:
            enc=subprocess.Popen([encoder,'-loglevel','error','-y','-framerate','4','-f','image2pipe','-vcodec','mjpeg','-i','-','-an','-map_metadata','-1','-c:v','libx264','-pix_fmt','yuv420p','-threads','3','-crf','17','-movflags','+faststart',str(out/'walkthrough.mp4')],stdin=subprocess.PIPE)
        def hold(n):
            if not enc:return
            for _ in range(n*4):
                t=time.monotonic()
                enc.stdin.write(page.screenshot(type='jpeg',quality=93))
                time.sleep(max(0,.25-(time.monotonic()-t)))
        def snap(k):
            page.evaluate('scrollTo(0,0)')
            page.screenshot(path=out/(k+'.png'))
        def done(t):
            expect(page.locator('#state')).to_have_text(t)
            expect(page.locator('#connection')).to_contain_text('已同步')
        def choose(k,ids):
            page.select_option('#kind',k)
            page.fill('#ids',ids)
        try:
            page.locator('#examples button').nth(0).click()
            hold(4)
            page.click('#send');hold(3)
            done('执行完成')
            page.locator('#proof button').first.click()
            expect(page.locator('.excerpt')).to_be_visible()
            snap('sources');hold(6)
            page.click('#form')
            choose('order','P015 P063 P127')
            page.click('#compose summary');hold(6)
            page.click('#compose summary')
            page.click('#send');hold(3)
            done('执行完成')
            expect(page.locator('#output')).to_contain_text('2.001304')
            snap('workbench');hold(7)
            page.locator('#events').scroll_into_view_if_needed()
            page.click('#stream');hold(3);page.click('#stream')
            done('执行完成');hold(4)
            page.evaluate('scrollTo(0,0)')
            choose('compare','R001 R002');page.select_option('#metric','both')
            hold(4);page.click('#send');hold(3)
            done('执行完成')
            expect(page.locator('#output')).to_contain_text('0.79939')
            snap('comparison');hold(7)
            choose('comparison_report','R001 R002')
            hold(4);page.click('#send');hold(4)
            done('等待审批')
            snap('draft');hold(8)
            page.get_by_role('button',name='批准并保存').click()
            hold(4);done('执行完成')
            with page.expect_download() as f:
                page.get_by_role('button',name='下载 HTML').click()
            need(f.value.path().stat().st_size>100,'download')
            snap('receipt');hold(6)
            page.click('#nl')
            page.fill('#q','查询 R001 v1 并修改其误差');hold(4)
            page.click('#send');hold(4);done('需要澄清')
            snap('limits');hold(6)
            page.set_viewport_size(dict(width=390,height=844))
            page.click('#form')
            choose('order','P031 P015');page.click('#send')
            expect(page.locator('#hint')).to_contain_text('粗到细')
            need(page.input_value('#ids')=='P031 P015' and page.evaluate('document.documentElement.scrollWidth<=390'),'mobile')
            snap('mobile')
            need(not errors,errors)
            need(sql(host.root/'core/business.db','select count(*) from reports')==[(1,)],'receipt')
            print('Chrome',browser.version,'HTTP',len(trace),'owner TEST A',flush=True)
        finally:
            if enc:
                enc.stdin.close()
                need(enc.wait(30)==0,'encoding')
            (out/'tour.json').write_text(json.dumps(dict(browser=browser.version,network=trace,errors=errors,actor='automated A',mode='scripted Q0'),indent=2),'utf8')
            browser.close()

if __name__=='__main__':
    if len(sys.argv)>2:sys.path.append(sys.argv[2])
    tour(Path(sys.argv[1]),sys.argv[3] if len(sys.argv)>3 else None)
