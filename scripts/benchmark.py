import sys, os, threading, tempfile, logging
from pathlib import Path
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import create_app

def workload(n):
    rows = ['user_id,activity_name,timestamp,course_id']
    for u in range(n):
        for j in range(20):
            minute = j * (1, 12, 31, 50)[u%4]
            activity = (j*j + u*j + u)%12
            rows.append(f'u{u},Module {activity},2026-01-01T{minute//60:02}:{minute%60:02}:00Z,one')
    return dict(name='test.csv',mimeType='text/csv',buffer=('\n'.join(rows)+'\n').encode())

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    app=create_app({'TESTING':True,'TEMP_RUNS_ROOT':tmp})
    server=make_server('127.0.0.1',0,app,threaded=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    root='http://127.0.0.1:'+str(server.server_port)
    b=pw.chromium.launch(executable_path=os.getenv("TNA_CHROMIUM") or None)
    print(b.version)
    page=b.new_page(viewport={'width':1366,'height':850})
    page.on('pageerror',lambda e:print('ERROR',e))
    for n in [500]*5+[50,100]:
        page.goto(root)
        if page.locator("details.fold").count(): page.locator("details.fold summary").first.click()
        page.set_input_files('#dataset',workload(n))
        page.click('.upload-form button')
        page.wait_for_selector('.alert')
        result,=app.extensions['run_cache'].values()
        assert result.metrics.total_transition_weight==19*n
        page.goto(root+'/dashboard')
        page.wait_for_function('''() => document.querySelectorAll('.js-plotly-plot .cartesianlayer .subplot').length >= 4 && document.querySelectorAll('.kpi-value').length>=6''',timeout=6500)
        print(n,result.timings_seconds['total_pipeline_s'],page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(performance.now()/1000))))"))
    page.click('.btn-clear')
    page.wait_for_url('**/upload')
    page.goto(root+'/dashboard')
    assert page.url.endswith('/upload') and not app.extensions['run_cache']
    print('clear pass')
    page.set_input_files('#dataset','data/sample/course-demo.csv')
    page.click('.upload-form button')
    page.wait_for_selector('.alert')
    assert len(app.extensions['run_cache'])==1
    # Indexed ticks must never replace activity names in the cell tooltip.
    page.goto(root+'/dashboard#matrix', wait_until='networkidle')
    page.wait_for_selector('.matrix-canvas')
    page.evaluate("""() => {
        const g = document.querySelector('.card:has(#matrix) .js-plotly-plot');
        const i = g.data[0].y.indexOf('feedback viewed');
        const j = g.data[0].x.indexOf('course viewed');
        Plotly.Fx.hover(g, {xval:j, yval:i});
    }""")
    page.wait_for_function("""() => {
        const tip = document.querySelector('.card:has(#matrix) .hoverlayer').textContent;
        return ['From: feedback viewed', 'To: course viewed', 'Frequency: 66']
            .every(label => tip.includes(label));
    }""", timeout=5000)
    print('matrix hover pass')
    port=server.server_port
    server.shutdown()
    server.server_close()
    second=create_app({'TESTING':True,'TEMP_RUNS_ROOT':tmp})
    server=make_server('127.0.0.1',port,second,threaded=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    page.goto(root+'/dashboard')
    assert page.url.endswith('/upload') and not second.extensions['run_cache'] and not list(Path(tmp).rglob('*.sqlite*'))
    print('restart pass')
    server.shutdown()
    b.close()
