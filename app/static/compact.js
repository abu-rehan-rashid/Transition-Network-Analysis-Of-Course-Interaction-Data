// Progressive navigation. Without JS the complete document remains available.
(() => {
  // A fixed chart height can leave Plotly holding the previous pixel width
  // after zoom or a tab switch. Measure the visible host after layout.
  const plots = [...document.querySelectorAll('.card > .plot-container .js-plotly-plot')];
  let queued = false;
  function scheduleFit() {
    if (queued || !plots.length || !window.Plotly) return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      for (const plot of plots) {
        const width = plot.clientWidth;
        if (width && plot.data && !sizeChart(plot,width) && plot._fullLayout?.width !== width) {
          Plotly.relayout(plot, {width});
        }
      }
    });
  }
  if (plots.length) {
    if (window.ResizeObserver) {
      const observer = new ResizeObserver(scheduleFit);
      plots.forEach(plot => observer.observe(plot));
    }
    window.addEventListener('resize', scheduleFit);
    window.addEventListener('pageshow', scheduleFit);
    scheduleFit();
  }

  const nav = document.querySelector('.jump');
  if (nav) {
    const links = [...nav.querySelectorAll('a')];
    for (const a of links) {
      const target = document.getElementById(a.hash.slice(1));
      if (target) (target.closest('.two-col') || target.closest('.card')).dataset.view = target.id;
    }
    function showView() {
      const current = links.find(a => a.hash === location.hash) || links[0];
      links.forEach(a => {
        if (a === current) a.setAttribute('aria-current','location');
        else a.removeAttribute('aria-current');
      });
      document.querySelectorAll('[data-view]').forEach(el => {
        el.classList.toggle('inactive', el.dataset.view !== current.hash.slice(1));
      });
      scheduleFit();
    }
    nav.addEventListener('click', e => {
      const link = e.target.closest('a');
      if (!link || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      if (location.hash !== link.hash) history.pushState(null,'',link.hash);
      showView();
      if (nav.getBoundingClientRect().top < 0) nav.scrollIntoView({block:'start'});
    });
    window.addEventListener('hashchange', showView);
    showView();
  }

  function paginate(wrap) {
    const rows = [...wrap.querySelectorAll('tbody tr')];
    const size = 10;
    const students = wrap.closest('.card')?.querySelector('#students');
    if (!students && rows.length <= size) return;
    let filtered = rows;
    const bar = document.createElement('div');
    bar.className = 'pager no-print';
    bar.innerHTML = '<span aria-live="polite"></span><button type="button">Previous</button><button type="button">Next</button>';
    const [prev,next] = bar.querySelectorAll('button');
    if (students) {
      const search = document.createElement('input');
      search.type = 'search';
      search.placeholder = 'Search preview by student ID';
      search.setAttribute('aria-label',search.placeholder);
      bar.insertBefore(search,prev);
      search.oninput = () => {
        const query = search.value.trim().toLowerCase();
        filtered = rows.filter(r => r.cells[0].textContent.toLowerCase().includes(query));
        select(0);
      };
      const headers = wrap.querySelectorAll('thead th');
      headers.forEach((th,i) => {
        const sort = document.createElement('button');
        sort.type = 'button';
        sort.className = 'sort-col';
        sort.textContent = th.textContent;
        th.replaceChildren(sort);
        sort.onclick = () => {
          const dir = th.getAttribute('aria-sort') === 'ascending' ? -1 : 1;
          headers.forEach(h => h.removeAttribute('aria-sort'));
          th.setAttribute('aria-sort',dir === 1 ? 'ascending' : 'descending');
          rows.sort((a,b) => {
            const x = a.cells[i].textContent.replaceAll(',',''), y = b.cells[i].textContent.replaceAll(',','');
            return dir * (i && isFinite(x) && isFinite(y) ? Number(x)-Number(y) : x.localeCompare(y,undefined,{numeric:true}));
          });
          wrap.querySelector('tbody').append(...rows);
          search.oninput();
        };
      });
    }
    wrap.before(bar);
    function select(start) {
      const visible = new Set(filtered.slice(start,start+size));
      rows.forEach(r => r.classList.toggle('inactive', !visible.has(r)));
      bar.firstChild.textContent = filtered.length ? (start+1)+'–'+Math.min(start+size,filtered.length)+' of '+filtered.length : 'No matching students';
      prev.disabled = start === 0;
      next.disabled = start + size >= filtered.length;
      prev.onclick = () => select(start-size);
      next.onclick = () => select(start+size);
      wrap.scrollTop = 0;
    }
    select(0);
  }
  document.querySelectorAll('.fold .table-wrap, .page-dashboard .card:has(#students) .table-wrap').forEach(paginate);

  for (const plot of plots) {
    const card = plot.closest('.card');
    const title = card.querySelector('h2');
    if (!title || !document.fullscreenEnabled) continue;
    const expand = document.createElement('button');
    expand.type = 'button';
    expand.className = 'expand-chart no-print';
    expand.textContent = 'Full screen';
    title.append(expand);
    expand.onclick = async () => {
      if (document.fullscreenElement === card) await document.exitFullscreen();
      else await card.requestFullscreen();
    };
    document.addEventListener('fullscreenchange', () => {
      expand.textContent = document.fullscreenElement === card ? 'Exit full screen' : 'Full screen';
      scheduleFit();
    });
  }

  // Keep the full matrix in both modes. Only the label density changes.
  const matrix = document.querySelector('.card:has(#matrix) .js-plotly-plot');
  let detail = false;
  if (matrix && matrix.data?.[0]?.x?.length) {
    const host = matrix.closest('.plot-container');
    const title = matrix.closest('.card').querySelector('h2');
    const scale = document.createElement('div');
    scale.className = 'matrix-scale';
    scale.textContent = 'Transitions · nonlinear scale';
    for (const stop of matrix.layout.annotations || []) {
      const label = document.createElement('span');
      label.textContent = stop.text;
      label.style.backgroundColor = stop.bgcolor;
      label.style.color = stop.font.color;
      scale.append(label);
    }
    host.before(scale);
    const names = matrix.data[0].x;
    const canvas = document.createElement('div');
    canvas.className = 'matrix-canvas';
    host.append(canvas);
    // Keep the original Plotly node and its modebar and event handlers.
    canvas.append(host.firstElementChild);
    const key = document.createElement('aside');
    key.className = 'activity-key no-print';
    const heading = document.createElement('strong');
    heading.textContent = 'Row and column key · ' + names.length + ' activities';
    const list = document.createElement('div');
    list.className = 'activity-index';
    key.append(heading,list);
    host.append(key);
    const row = document.createElement('i'), col = document.createElement('i');
    row.className = col.className = 'matrix-guide';
    canvas.append(row,col);
    const reading = matrix.closest('.card').querySelector('.matrix-reading');
    const example = reading.textContent;
    let selected = [];
    function clearGuides() {
      reading.textContent = example;
      row.hidden = col.hidden = true;
      selected.forEach(item => item.classList.remove('lit'));
      selected = [];
    }
    function highlight(i,j) {
      clearGuides();
      const axes = matrix._fullLayout;
      function guide(el,axis,k,across) {
        const start = axis._offset + axis.l2p(k);
        const half = Math.abs(axis.l2p(k+0.5)-axis.l2p(k));
        const lo = Math.max(axis._offset,start-half);
        const hi = Math.min(axis._offset+axis._length,start+half);
        if (hi <= lo) return;
        const a = axes.xaxis, b = axes.yaxis;
        el.style.left = (across ? a._offset : lo)+'px';
        el.style.top = (across ? lo : b._offset)+'px';
        el.style.width = (across ? a._length : hi-lo)+'px';
        el.style.height = (across ? hi-lo : b._length)+'px';
        el.hidden = false;
      }
      guide(row,axes.yaxis,i,true);
      guide(col,axes.xaxis,j,false);
      selected = [list.children[i],list.children[j]].filter(Boolean);
      selected.forEach(item => item.classList.add('lit'));
    }
    names.forEach((name,i) => {
      const button = document.createElement('button');
      button.type = 'button';
      const num = document.createElement('b');
      num.textContent = String(i+1);
      button.append(num,document.createTextNode(name));
      button.onmouseenter = button.onfocus = button.onclick = () => highlight(i,i);
      button.onmouseleave = button.onblur = clearGuides;
      list.append(button);
    });
    clearGuides();
    matrix.on('plotly_hover',event => {
      const p = event.points[0];
      if (!p) return;
      const [i,j] = Array.isArray(p.pointNumber) ? p.pointNumber : [names.indexOf(p.y),names.indexOf(p.x)];
      if (i < 0 || j < 0) return;
      highlight(i,j);
      reading.textContent = 'Row '+(i+1)+' ('+names[i]+') → Column '+(j+1)+' ('+names[j]+') · '+
        Number(p.z).toLocaleString('en-US')+' transition'+(p.z===1?'':'s');
    });
    matrix.on('plotly_unhover',clearGuides);
    matrix.on('plotly_relayout',clearGuides);
    // Indexed axis ticks can replace category names in Plotly's default hover.
    const pairs = names.map(source => names.map(target => [source, target]));
    Plotly.restyle(matrix,{
      customdata: [pairs],
      hovertemplate: 'From: %{customdata[0]}<br>To: %{customdata[1]}<br>Frequency: %{z:,}<extra></extra>',
      'xgap':0.8,'ygap':0.8,'hoverlabel.bgcolor':'#102f44','hoverlabel.font.color':'white',
      'hoverlabel.font.size':14,'hoverlabel.align':'left'});

    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'expand-chart matrix-switch no-print';
    title.append(toggle);
    function mode() {
      host.classList.toggle('matrix-fit',!detail);
      host.classList.toggle('matrix-detail',detail);
      clearGuides();
      host.querySelector('.matrix-canvas').scrollTop = host.querySelector('.matrix-canvas').scrollLeft = 0;
      host.scrollTop = host.scrollLeft = 0;
      toggle.textContent = detail ? 'Fit to screen' : 'Detailed view';
      scheduleFit();
    }
    toggle.onclick = () => {
      detail = !detail;
      Plotly.relayout(matrix, {'xaxis.autorange':true,'yaxis.autorange':'reversed'});
      mode();
    };
    mode();
  }
  function sizeChart(plot,width) {
    const card = plot.closest('.card');
    const host = plot.closest('.plot-container');

    const room = window.innerHeight - (host.getBoundingClientRect().top -
      card.getBoundingClientRect().top) - 32;
    const layout = {width};
    if (plot === matrix && plot.data[0]?.x?.length) {
      const names = plot.data[0].x, n = names.length;
      const target = Math.max(310,Math.floor(room));
      const total = host.clientWidth;
      const indexed = !detail && (n>12 || total<700 || target<Math.max(480,242+n*24));
      const split = indexed && total>=645;
      const side = split ? Math.min(total-282, Math.max(target,Math.min(Math.round(total*0.54),document.fullscreenElement ? target : 720))) : Math.min(total,target);
      const small = side < 420;
      const l = indexed ? (small ? 30 : 54) : 236;
      const b = indexed ? (small ? 28 : 52) : 208;
      const edge = detail ? Math.max(330,26*n,total-l-18) :
        Math.max(100,Math.min(side-l-18,(split ? side : target)-b-34));
      const w = edge+l+18, height = edge+b+34;
      host.classList.toggle('split-key',split);
      host.querySelector('.activity-key').hidden = !indexed;
      host.style.setProperty('--matrix-w',w+'px');
      host.style.setProperty('--matrix-h',height+'px');
      const stride = Math.ceil(25*n/edge);
      const ids = names.map((_,i)=>i).filter(i=>!indexed || stride<=1 || i%stride===0);
      const labels = ids.map(i=>indexed ? String(i+1) : names[i]);
      Object.assign(layout,{width:w,height,annotations:[],'title.text':'',
        'margin.t':34,'margin.l':l,'margin.b':b,'margin.r':18,
        'margin.autoexpand':false,'xaxis.tickangle':indexed ? 0 : -55,
        'xaxis.title.text':small && indexed ? '' : 'Target activity',
        'yaxis.title.text':small && indexed ? '' : 'Source activity'});
      for (const axis of ['xaxis','yaxis']) {
        layout[axis+'.automargin'] = !indexed;
        layout[axis+'.tickmode'] = 'array';
        layout[axis+'.tickvals'] = ids;
        layout[axis+'.ticktext'] = labels;
        layout[axis+'.tickfont.size'] = indexed ? 12 : 13;
        layout[axis+'.title.standoff'] = 8;
      }
    } else if (card.querySelector('#activities') && plot.layout.legend) {
      const height = Math.max(565,Math.min(870,room));
      Object.assign(layout,{height,'margin.b':92,'legend.y':-65/(height-142),'legend.yanchor':'middle'});
    } else if (card.querySelector('#clusters')) {
      layout.height = Math.max(340,Math.min(document.fullscreenElement ? 880 : 510,room));
    } else return false;
    const key = JSON.stringify(layout);
    if (plot.dataset.chartSize !== key) {
      plot.dataset.chartSize = key;
      Plotly.relayout(plot,layout);
    }
    return true;
  }

  const download = document.getElementById('download-exclusions');
  if (download) {
    download.hidden = false;
    download.onclick = () => {
      const csv = document.getElementById('exclusion-data').textContent;
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
      a.download = 'excluded_row_reasons.csv';
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href),30000);
    };
  }
  const field = document.getElementById('dataset');
  if (field) {
    const panel = field.closest('.file-panel');
    const submit = field.form.querySelector('button');
    const hint = document.createElement('div');
    hint.className = 'drop-note';
    hint.setAttribute('role','status');
    field.form.before(hint);
    function ready() {
      const f = field.files[0];
      hint.textContent = f ? f.name + ' · ' + (f.size/1048576).toFixed(2) + ' MB' :
        'Drop one file here or choose it below';
      panel.classList.remove('working');
      submit.disabled = false;
    }
    ready();
    window.addEventListener('pageshow',ready);
    field.onchange = ready;
    panel.ondragover = e => { e.preventDefault(); panel.classList.add('over'); };
    panel.ondragleave = e => { if (!panel.contains(e.relatedTarget)) panel.classList.remove('over'); };
    panel.ondrop = e => {
      e.preventDefault();
      panel.classList.remove('over');
      if (submit.disabled) return;
      if (e.dataTransfer.files.length !== 1) {
        field.value = '';
        hint.textContent = 'Please choose one course file.';
        return;
      }
      field.files = e.dataTransfer.files;
      ready();
    };
    field.form.addEventListener('submit', e => {
      if (submit.disabled) return e.preventDefault();
      submit.disabled = true;
      panel.classList.add('working');
      hint.textContent = 'Processing your course log… Keep this tab open.';
    });
  }
  // Only the initial viewport changes. Keep every node available on demand.
  const graph = document.querySelector('.card:has(#network) .js-plotly-plot, #diagram .js-plotly-plot');
  if (!graph || !window.Plotly || !graph.data) return;
  const edges = graph.data.filter(d => Array.isArray(d.meta));
  if (edges.length && edges.length === graph.layout.annotations?.length) {
    const picker = document.createElement('select');
    picker.className = 'focus-link no-print';
    picker.setAttribute('aria-label','Highlight transitions by activity');
    picker.add(new Option('Highlight an activity…',''));
    const decoder = document.createElement('textarea');
    for (const name of [...new Set(edges.flatMap(d => d.meta))].sort()) {
      decoder.innerHTML = name;
      picker.add(new Option(decoder.value,name));
    }
    graph.closest('.plot-container').before(picker);
    picker.onchange = () => {
      const opacity = edges.map(d => !picker.value || d.meta.includes(picker.value) ? 1 : 0.07);
      const annotations = graph.layout.annotations.map((a,i) => ({...a, opacity:opacity[i]}));
      Plotly.update(graph,{opacity},{annotations},edges.map(d => graph.data.indexOf(d)));
    };
  }
  const other = graph.data.map((d,i) =>
    ['Links outside top edges','Isolated activity'].includes(d.name) ? i : -1).filter(i=>i>=0);
  const active = graph.data.find(d=>d.name === 'Linked activity');
  const card = graph.closest('.card');
  const host = graph.closest('.plot-container');
  if (active && active.textposition instanceof Array) {
    // Reserve air around labels without changing node positions or hover data.
    const labels = active.text.map((text,i) => {
      const side = active.textposition[i];
      if (side === 'middle left') return text.split('<br>').map(t=>t+'  ').join('<br>');
      if (side === 'middle right') return text.split('<br>').map(t=>'  '+t).join('<br>');
      return active.x[i] === 0 && active.y[i] === 0 ? '<br>'+text : text;
    });
    Plotly.restyle(graph,{text:[labels]},[graph.data.indexOf(active)]);
  }
  const report = card.id === 'diagram';
  card.classList.add('network-view');
  const count = other.reduce((n,i)=>n+graph.data[i].x.length,0);
  const originalHeight = graph.layout.height;
  let all = !active, enlarged = false;
  function fitNetwork(reset = false) {
    if (!card.clientWidth) return;
    const available = window.innerHeight;
    const height = Math.round(enlarged ? Math.max(650,available*1.25)
      : all ? Math.max(originalHeight,530)
      : Math.max(390,Math.min(1260,available - (document.fullscreenElement ? 166 : 54))));
    graph.style.height = height+'px';
    if (!enlarged && host.dataset.fitWidth !== String(host.clientWidth)) {
      host.dataset.fitWidth = String(host.clientWidth);
      host.scrollLeft = (host.scrollWidth-host.clientWidth)/2;
    }
    const layout = {height,width:graph.clientWidth,'title.text':'',
      'margin.t':30,'margin.b':85,'margin.l':116,'margin.r':116,
      'legend.y':-55/Math.max(150,height-115),'legend.yanchor':'middle'};
    if (reset) Object.assign(layout,{'yaxis.autorange':true,'xaxis.autorange':true});
    if (other.length && reset) Plotly.update(graph,{visible:all},layout,other);
    else Plotly.relayout(graph,layout);
  }
  if (report) {
    const zoom = document.createElement('button');
    zoom.type = 'button';
    zoom.className = 'expand-chart zoom-report no-print';
    zoom.textContent = 'Enlarge diagram';
    zoom.onclick = () => {
      enlarged = !enlarged;
      host.classList.toggle('detail-view',enlarged);
      zoom.textContent = enlarged ? 'Fit to width' : 'Enlarge diagram';
      fitNetwork(true);
      host.scrollLeft = (host.scrollWidth-host.clientWidth)/2;
      host.scrollTop = 0;
    };
    card.querySelector('h2').append(zoom);
  } else if (active && count) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'scope no-print';
    host.before(button);
    function caption() {
      button.textContent = all ? 'Focus on linked activities' : 'Show all activities (+'+count+' outside these links)';
      button.setAttribute('aria-expanded',String(all));
    }
    button.onclick = () => { all = !all; caption(); fitNetwork(true); };
    caption();
  }
  let pending;
  function queueNetwork() {
    cancelAnimationFrame(pending);
    pending = requestAnimationFrame(() => fitNetwork());
  }
  window.addEventListener('resize',queueNetwork);
  document.addEventListener('fullscreenchange',queueNetwork);
  // Initialize hidden tabs too, so the first visit has the correct scope.
  if (!card.clientWidth && window.ResizeObserver) {
    const first = new ResizeObserver(() => {
      if (card.clientWidth) { first.disconnect(); fitNetwork(true); }
    });
    first.observe(card);
  } else fitNetwork(true);
})();
