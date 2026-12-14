import subprocess
import time
import json
import urllib.request
import asyncio
import websockets

edge_path = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
p = subprocess.Popen([
    edge_path,
    '--headless',
    '--disable-gpu',
    '--remote-debugging-port=9222',
    '--window-size=1600,1000',
    'http://localhost:8018/'
])

time.sleep(2)

async def check_cdp():
    res = urllib.request.urlopen('http://localhost:9222/json').read().decode()
    pages = json.loads(res)
    ws_url = pages[0]['webSocketDebuggerUrl']
    print('WS URL:', ws_url)
    async with websockets.connect(ws_url) as ws:
        await ws.send(json.dumps({'id': 1, 'method': 'Console.enable'}))
        await ws.send(json.dumps({'id': 2, 'method': 'Runtime.enable'}))
        await ws.send(json.dumps({'id': 3, 'method': 'Page.enable'}))
        
        # Reload page so we catch all events from start
        await ws.send(json.dumps({'id': 4, 'method': 'Page.reload'}))
        
        end_time = time.time() + 4
        while time.time() < end_time:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=0.5)
                data = json.loads(msg)
                method = data.get('method')
                if method in ['Console.messageAdded', 'Runtime.consoleAPICalled', 'Runtime.exceptionThrown']:
                    print('CONSOLE / EXCEPTION:', json.dumps(data, ensure_ascii=False))
            except asyncio.TimeoutError:
                pass

        # Check DOM elements and globals
        test_js = """
        ({
            title: document.title,
            currentTab: typeof currentTab !== 'undefined' ? currentTab : 'UNDEFINED',
            lastResults: typeof lastResults !== 'undefined' ? Object.keys(lastResults) : 'UNDEFINED',
            syncBarWidth: document.querySelector('.global-sync-bar') ? document.querySelector('.global-sync-bar').offsetWidth : null,
            syncInputsWidth: document.querySelector('.sync-inputs') ? document.querySelector('.sync-inputs').offsetWidth : null,
            syncItemsCount: document.querySelectorAll('.sync-item').length,
            tabItemsCount: document.querySelectorAll('.nav-tab-item').length,
            paneActive: document.querySelector('.tab-pane.active') ? document.querySelector('.tab-pane.active').id : null,
            summaryText: document.getElementById('result-summary-stem-breasthook') ? document.getElementById('result-summary-stem-breasthook').innerText : null
        })
        """
        await ws.send(json.dumps({
            'id': 10,
            'method': 'Runtime.evaluate',
            'params': {'expression': test_js, 'returnByValue': True}
        }))
        msg = await asyncio.wait_for(ws.recv(), timeout=2.0)
        print('EVAL RESULT:', msg)

        # Capture a screenshot
        await ws.send(json.dumps({'id': 20, 'method': 'Page.captureScreenshot'}))
        while True:
            msg = await asyncio.wait_for(ws.recv(), timeout=3.0)
            data = json.loads(msg)
            if data.get('id') == 20:
                import base64
                img_data = base64.b64decode(data['result']['data'])
                with open(r'c:\Users\Administrator\Desktop\code\ShipCalcTools\browser_test.png', 'wb') as f:
                    f.write(img_data)
                print('Screenshot saved to browser_test.png')
                break

try:
    asyncio.run(check_cdp())
finally:
    p.terminate()
