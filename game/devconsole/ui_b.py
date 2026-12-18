"""Second half of the Dev Console page (the rest of the HTML and the inline script)."""

HTML_B = r"""        <div class="card">
          <h3>Place / edit prop</h3>
          <div class="grid" style="grid-template-columns:1fr 1fr">
            <label class="f"><span>ID</span><input id="pe_id" type="text" placeholder="auto"></label>
            <label class="f"><span>Model key</span><input id="pe_model" type="text" class="mono" placeholder="x/dev/props/crate.lma"></label>
            <label class="f"><span>Label</span><input id="pe_label" type="text" placeholder="Ammo Crate"></label>
            <label class="f"><span>Map</span><input id="pe_map" type="text" placeholder="crossroad"></label>
            <label class="f"><span>Behaviour</span><select id="pe_behaviour"><option>static</option><option>pickup</option><option>weapon_spawn</option><option>loot_spawn</option><option>door</option><option>cover</option></select></label>
            <label class="f"><span>Weapon (weapon_spawn / pickup)</span><input id="pe_weapon" type="text" placeholder="ak74"></label>
            <label class="f"><span>X</span><input id="pe_x" type="number" value="0"></label>
            <label class="f"><span>Y</span><input id="pe_y" type="number" value="0"></label>
            <label class="f"><span>Z</span><input id="pe_z" type="number" value="0"></label>
            <label class="f"><span>Yaw</span><input id="pe_yaw" type="number" value="0"></label>
            <label class="f"><span>Scale</span><input id="pe_scale" type="number" step="0.05" value="1"></label>
          </div>
          <div class="row" style="margin-top:10px"><button class="small primary" onclick="saveProp()">Save prop</button><button class="small danger" onclick="deleteProp()">Delete</button><span class="muted" id="propmsg"></span></div>
        </div>
      </div>
    </section>

    <!-- JOBS -->
    <section id="v-jobs" class="view">
      <div class="row between" style="margin-bottom:8px"><div><h2>Jobs &amp; Log</h2><div class="sub">Every batch export and import runs as a job. One bad file never stops the rest: each failure is listed here.</div></div><button class="small" onclick="loadJobs()">Refresh</button></div>
      <div id="jobslist"></div>
    </section>

    <!-- HELP -->
    <section id="v-help" class="view">
      <h2>How it works</h2>
      <div class="split">
        <div class="card">
          <h3>1 &middot; Export</h3>
          <p>Open the data folder (game\bin\data if the junction is there, or play-soldier-front\data). Filter, tick, pick an output folder, press <b>Export selected</b>. Each LMA/FXA/FXM becomes <span class="mono">name.obj + name.mtl + name.png + name.gltf + name.glb + name.json</span>. Textures are decoded to PNG (TGA, BMP, DDS DXT1/3/5); JPEG stays JPEG. Models are written in metres (native units &times; the game's cm-per-unit &times; 0.01), and the sidecar records the exact scale.</p>
          <h3>2 &middot; Edit in Blender</h3>
          <p>Use <span class="mono">devconsole/blender/fb_import.py</span> (File &rarr; Scripting &rarr; Run Script) to open an exported OBJ or glTF with its textures, or just File &rarr; Import &rarr; Wavefront/glTF. Edit. Then <span class="mono">fb_export.py</span> or File &rarr; Export &rarr; Wavefront OBJ with its MTL and texture.</p>
          <h3>3 &middot; Import</h3>
          <p>Weapon: give a new name, pick the template weapon (its rig, hands and clips are borrowed), pick the OBJ/glTF and optionally a texture. Tick "Replace base weapon code" to take over an existing slot (AK-74 = A013); leave blank for a new slot. Character: pick template character and which piece the mesh replaces. Prop: any mesh, with its placement. Everything lands in <span class="mono">game\bin\devdata</span> and <span class="mono">game\bin\dev_registry.json</span>.</p>
        </div>
        <div class="card">
          <h3>4 &middot; In the game</h3>
          <p>Start the game with the dev flag: <span class="mono">legacysf.exe --dev</span> (or set <span class="mono">FRONTBORNE_DEV=1</span>). Without it, the registry and dev layer are not read at all: the game runs exactly as today.</p>
          <ul style="margin:6px 0 0;padding-left:18px;line-height:1.8">
            <li><b>Weapons</b>: a registry weapon with <span class="mono">replace</span> overrides that base weapon's model, name and stats; without it, a new slot is registered (code <span class="mono">x:dev:name</span>).</li>
            <li><b>Characters</b>: a registry character adds a soldier skin (code <span class="mono">x:dev:name</span>) whose model is the new dev folder.</li>
            <li><b>Props</b>: in a map, press <span class="keyhint">F8</span> to toggle placement mode. <span class="keyhint">F10</span> spawns a new prop at your feet, <span class="keyhint">F9</span> selects the next prop, arrows move, <span class="keyhint">PgUp</span>/<span class="keyhint">PgDn</span> height, <span class="keyhint">Z</span>/<span class="keyhint">X</span> rotate, <span class="keyhint">-</span>/<span class="keyhint">+</span> scale, <span class="keyhint">Enter</span> saves it to the registry, <span class="keyhint">Backspace</span> deletes it.</li>
          </ul>
          <h3 style="margin-top:12px">Flag</h3>
          <p class="muted">Use <span class="mono">--dev</span> at your own risk: dev content is local and not verified by servers. Server authority stays with the server; a dedicated server needs the same <span class="mono">--dev</span> flag and <span class="mono">dev_registry.json</span> beside it to accept dev weapons.</p>
        </div>
      </div>
    </section>
  </div>
</main>
<footer>
  <span id="footdot" class="dot"></span><span class="grow" id="foottext">Connecting&hellip;</span><span class="mono" id="footright"></span>
</footer>
<div id="fsmodal" style="display:none;position:fixed;inset:0;background:#000a;z-index:50;align-items:center;justify-content:center">
  <div class="card" style="width:620px;max-width:92vw">
    <div class="row between"><h3 style="margin:0">Pick a folder or file</h3><button class="small" onclick="closePick()">Close</button></div>
    <div class="row" style="margin:8px 0"><input id="fspath" type="text" class="grow mono"><button class="small" onclick="browseFs(document.getElementById('fspath').value)">Go</button></div>
    <div class="fsbox" id="fslist"></div>
    <div class="row" style="margin-top:8px"><span class="muted" id="fsinfo"></span><span class="grow"></span><button class="small primary" onclick="chooseThis()">Use this folder</button></div>
  </div>
</div>
<script>
const $ = id => document.getElementById(id);
let ST = {status:null, rows:[], selected:new Set(), kind:'all', templates:null, registry:null, regSection:'assets', regSel:-1, job:null, jobTimer:null, impTab:'weapon', pick:{target:'datadir', file:false}};
const esc = s => String(s??'').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path, body){
  const opt = body===undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)};
  const r = await fetch(path, opt); const t = await r.text();
  try { return JSON.parse(t); } catch(e){ return {error:t.slice(0,300)}; }
}
function go(v){
  document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('sel', a.dataset.v===v));
  document.querySelectorAll('.view').forEach(s=>s.classList.toggle('sel', s.id==='v-'+v));
  if(v==='registry') loadRegistry();
  if(v==='props') renderProps();
  if(v==='jobs') loadJobs();
}
function foot(txt, ok){ $('foottext').textContent = txt; $('footdot').className = 'dot'+(ok?' on':''); $('datadot').className='dot'+(ok?' on':''); }
async function refreshStatus(){
  const s = await api('/api/status');
  if(s.error){ foot(s.error,false); return; }
  ST.status = s;
  $('ver').textContent = ' v'+s.console;
  if(document.activeElement !== $('datadir')) $('datadir').value = s.data_dir;
  if(document.activeElement !== $('outdir') && !$('outdir').value) $('outdir').value = s.out_dir;
  $('layerdir').textContent = s.layer_dir; $('regpath').textContent = s.registry_path; $('regfile').textContent = s.registry_path;
  if($('inboxdir')) $('inboxdir').textContent = s.inbox_dir || '';
  foot(s.data_ok ? `Data: ${s.data_dir_resolved}  (${s.entries} archive entries)` : `No data folder open: ${s.data_dir}`, s.data_ok);
  $('footright').textContent = s.layer_archives.length ? ('dev layer: '+s.layer_archives.join(', ')) : 'dev layer empty';
}
async function applyDataDir(){
  const r = await api('/api/config', {data_dir:$('datadir').value, out_dir:$('outdir').value});
  ST.registry=null; await refreshStatus(); await loadBrowse(); await loadTemplates();
  if(!ST.status.data_ok) foot('Could not open that data folder (needs area/ and lobby/).', false);
}
async function reloadAll(){ ST.selected.clear(); await refreshStatus(); await loadBrowse(); await loadTemplates(); if($('v-registry').classList.contains('sel')) loadRegistry(); if($('v-props').classList.contains('sel')) renderProps(); }

const KINDS = [['all','All'],['weapon_model','Weapon models'],['soldier_model','Soldier models'],['animation','Animations'],['texture','Textures'],['sound','Sounds'],['map','Maps']];
function renderKindTabs(){
  $('kindtabs').innerHTML = KINDS.map(([k,l])=>`<button class="${ST.kind===k?'sel':''}" onclick="setKind('${k}')">${l}${ST.counts&&ST.counts[k]?` <span class="muted">${ST.counts[k]}</span>`:''}</button>`).join('');
  if(ST.kind==='all' && ST.counts){ /* total */ }
}
function setKind(k){ ST.kind=k; renderKindTabs(); loadBrowse(); loadBrowse$(); }
function loadBrowse$(){}
async function loadBrowse(){
  const q = encodeURIComponent($('q').value||'');
  const r = await api(`/api/browse?kind=${ST.kind}&q=${q}`);
  if(r.error){ $('browsetbody').innerHTML = `<tr><td colspan="6" class="muted" style="padding:16px">${esc(r.error)}</td></tr>`; $('entrycount').textContent='0 files'; return; }
  ST.rows = r.rows; ST.counts = r.counts;
  $('entrycount').textContent = `${r.total} files` + (r.total>r.rows.length?` (showing ${r.rows.length})`:'');
  renderKindTabs();
  $('browsetbody').innerHTML = r.rows.map((x,i)=>`<tr class="${ST.selected.has(x.key)?'pick':''}" onclick="toggleRow('${esc(x.key)}')"><td><input type="checkbox" ${ST.selected.has(x.key)?'checked':''} onclick="event.stopPropagation();toggleRow('${esc(x.key)}')"></td><td><span class="kind ${esc(x.kind)}">${esc(x.kind.replace('_',' '))}</span></td><td class="mono" title="${esc(x.key)}">${esc(x.archive?'':x.name)}${esc(x.key)}</td><td>${esc(x.pack)}</td><td class="mono">${x.size.toLocaleString()}</td><td class="mono muted">${esc(x.archive)}</td></tr>`).join('') || '<tr><td colspan="6" class="muted" style="padding:16px">Nothing matches.</td></tr>';
  updateSel();
}
function toggleRow(k){ if(ST.selected.has(k)) ST.selected.delete(k); else ST.selected.add(k); loadBrowse(); }
function toggleAll(on){ if(on){ ST.rows.forEach(x=>ST.selected.add(x.key)); } else { ST.rows.forEach(x=>ST.selected.delete(x.key)); } loadBrowse(); }
function updateSel(){ $('selinfo').textContent = `${ST.selected.size} selected`; }

async function startExport(){
  const keys = [...ST.selected];
  if(!keys.length){ alert('Select at least one asset.'); return; }
  const body = {keys, out:$('outdir').value, gltf:$('exgltf').checked};
  if($('exscale').value) body.scale = parseFloat($('exscale').value);
  const r = await api('/api/export', body);
  if(r.error){ alert(r.error); return; }
  watchJob(r.job, 'export');
}
function watchJob(id, which){
  if(ST.jobTimer) clearInterval(ST.jobTimer);
  ST.job = id;
  const tick = async ()=>{
    const j = await api('/api/job?id='+id);
    if(!j || j.error) return;
    const pct = j.total ? Math.round(100*j.done/j.total) : 0;
    const prog = which==='export' ? $('exportprog') : $('impprog');
    const txt = which==='export' ? $('exportprogtext') : $('impprogtext');
    prog.style.width = pct+'%';
    txt.textContent = `${j.kind}: ${j.done}/${j.total} — ${j.current||''}` + (j.state!=='running' ? `  [${j.state}: ${j.ok} ok, ${j.failed} failed]` : '');
    if(j.state!=='running'){
      clearInterval(ST.jobTimer); ST.jobTimer=null;
      if(which==='import'){
        $('impprog').style.width = j.state==='done'?'100%':'100%';
        const res = j.results[0];
        $('impresult').innerHTML = (j.state==='done' ? `<span class="okc">&#10003; ${esc(j.summary||'Imported')}</span>` : `<span class="err">&#10007; import failed</span>`) +
          (j.errors.length ? '<br><span class="err">'+j.errors.map(e=>esc(e.item+': '+e.error)).join('<br>')+'</span>' : '');
        refreshStatus();
      } else {
        foot(j.summary || `Export ${j.state}`, j.state==='done');
        $('exportprogcount').textContent = `${j.ok} ok / ${j.failed} failed`;
      }
      if(j.errors.length) loadJobs();
    }
  };
  tick(); ST.jobTimer = setInterval(tick, 400);
}

// Import tabs
function impTab(k){
  ST.impTab = k;
  document.querySelectorAll('#imptabs button').forEach(b=>b.classList.toggle('sel', b.dataset.k===k));
  document.querySelectorAll('.impform').forEach(f=>f.style.display = f.id==='imp-'+k ? '' : 'none');
}
async function loadTemplates(){
  const r = await api('/api/templates');
  if(r.error) return;
  ST.templates = r;
  $('w_template').innerHTML = r.weapons.map(w=>`<option value="${esc(w.id)}">${esc(w.id)} — ${esc(w.folder)}${w.has_config?'':' (no sfc)'}</option>`).join('') || '<option value="">(no weapons found)</option>';
  $('c_template').innerHTML = r.characters.map(c=>`<option value="${esc(c.id)}">${esc(c.id)} — ${esc(c.folder)}</option>`).join('') || '<option value="">(no characters found)</option>';
  fillPieces();
  $('templates').innerHTML = `<b>Weapons:</b> ${r.weapons.map(w=>esc(w.id)).join(', ')||'none'}<br><b>Characters:</b> ${r.characters.map(c=>esc(c.id)).join(', ')||'none'}`;
}
function fillPieces(){
  const t = ST.templates && (ST.templates.characters||[]).find(c=>c.id===$('c_template').value);
  $('c_piece').innerHTML = (t? t.pieces : []).map(p=>`<option value="${esc(p)}">${esc(p)}</option>`).join('') || '<option value="">(none)</option>';
}
async function doImport(kind){
  let body = {kind};
  if(kind==='weapon'){
    const stats = {};
    const num = (id,key)=>{ if($(id).value!=='') stats[key]=parseFloat($(id).value); };
    num('w_damage','damage'); num('w_rpm','rpm'); num('w_range','range'); num('w_spread','spread_stand'); num('w_mag','magazine'); num('w_reload','reload_time'); num('w_melee','melee_range');
    stats.slot = $('w_slot').value;
    Object.assign(body, {name:$('w_name').value.trim(), display:$('w_display').value.trim(), template:$('w_template').value, replace:$('w_replace').value.trim(), mesh:$('w_mesh').value.trim(), textures:splitList($('w_tex').value), stats, sounds: $('w_sounds').value.trim()?{fire:$('w_sounds').value.trim()}:{}});
  } else if(kind==='character'){
    Object.assign(body, {name:$('c_name').value.trim(), display:$('c_display').value.trim(), template:$('c_template').value, piece:$('c_piece').value, mesh:$('c_mesh').value.trim(), textures:splitList($('c_tex').value)});
  } else if(kind==='prop'){
    Object.assign(body, {name:$('p_name').value.trim(), label:$('p_label').value.trim(), mesh:$('p_mesh').value.trim(), textures:splitList($('p_tex').value), map:$('p_map').value.trim(), behaviour:$('p_behaviour').value, weapon:$('p_weapon').value.trim(), x:$('p_x').value, y:$('p_y').value, z:$('p_z').value, yaw:$('p_yaw').value, scale:$('p_scale').value});
  } else if(kind==='texture'){
    Object.assign(body, {name:$('t_name').value.trim(), file:$('t_file').value.trim(), pack:$('t_pack').value, folder:$('t_folder').value.trim()});
  } else if(kind==='sound'){
    Object.assign(body, {name:$('s_name').value.trim(), file:$('s_file').value.trim(), display:$('s_display').value.trim(), slot: $('s_slot').value.trim()?{usedBy:$('s_slot').value.trim()}:{}});
  } else if(kind==='item'){
    Object.assign(body, {name:$('i_name').value.trim(), display:$('i_display').value.trim(), slot:{map:$('i_map').value.trim(), note:$('i_note').value.trim()}});
  }
  $('impresult').innerHTML = '<span class="muted">Working…</span>';
  const r = await api('/api/import', body);
  if(r.error){ $('impresult').innerHTML = `<span class="err">${esc(r.error)}</span>`; return; }
  watchJob(r.job, 'import');
}
function splitList(v){ return (v||'').split(/[;\n]+/).map(s=>s.trim()).filter(Boolean); }

// Registry
const REG_COLS = {
  assets:['name','type','slot','stats','sounds','imported_at'],
  weapons:['name','display','code','replace','template','model','damage','rpm','magazine','reload_time'],
  characters:['name','display','code','force','template','piece','model'],
  props:['id','label','map','behaviour','weapon','x','y','z','yaw','scale'],
  items:['name','display','type','slot'],
  textures:['name','file','pack'],
  sounds:['name','display','file']
};
async function loadRegistry(){
  const r = await api('/api/registry');
  if(r.error){ alert(r.error); return; }
  ST.registry = r.registry; $('regfile').textContent = r.path;
  renderRegistry();
}
function regTab(s){ ST.regSection = s; ST.regSel = -1; document.querySelectorAll('#regtabs button').forEach(b=>b.classList.toggle('sel', b.dataset.s===s)); renderRegistry(); }
function fmtCell(v){
  if(v===undefined || v===null) return '';
  if(typeof v === 'object') return JSON.stringify(v);
  return String(v);
}
function regMatch(row, q){
  if(!q) return true;
  return JSON.stringify(row).toLowerCase().includes(q);
}
function renderRegistry(){
  const reg = ST.registry; if(!reg) return;
  const counts = Object.keys(REG_COLS).map(k=>`${k}: ${(reg[k]||[]).length}`).join(' · ');
  $('regcounts').textContent = counts;
  const cols = REG_COLS[ST.regSection];
  $('reghead').innerHTML = '<tr>'+cols.map(c=>`<th>${esc(c)}</th>`).join('')+'</tr>';
  const all = reg[ST.regSection]||[];
  const q = ($('regsearch') ? $('regsearch').value : '').trim().toLowerCase();
  const rows = all.map((row,i)=>({row,i})).filter(x=>regMatch(x.row,q));
  if($('regfound')) $('regfound').textContent = q ? `${rows.length} of ${all.length} match` : `${all.length} entries`;
  $('regbody').innerHTML = rows.map(({row,i})=>`<tr class="${ST.regSel===i?'pick':''}" onclick="pickReg(${i})">`+cols.map(c=>`<td class="mono" title="${esc(fmtCell(row[c]))}">${esc(fmtCell(row[c]))}</td>`).join('')+'</tr>').join('') || `<tr><td colspan="${cols.length}" class="muted" style="padding:14px">${q ? 'No entry matches the search.' : 'Empty. Import something or save a prop from the game.'}</td></tr>`;
  fillRegFields();
}
function fillRegFields(){
  const reg = ST.registry; if(!reg) return;
  const rows = reg[ST.regSection]||[];
  const row = ST.regSel>=0 ? rows[ST.regSel] : null;
  $('regedit').value = row ? JSON.stringify(row, null, 1) : '';
  $('reg_label').value = row ? (row.label ?? row.display ?? row.name ?? '') : '';
  $('reg_slot').value = row ? (typeof row.slot === 'string' ? row.slot : (row.slot && row.slot.slot) || '') : '';
  $('reg_klass').value = row ? (row.klass || '') : '';
  $('reg_behaviour').value = row ? (row.behaviour || '') : '';
  $('reg_stats').value = row && row.stats ? JSON.stringify(row.stats) : '';
  $('reg_sounds').value = row && row.sounds ? JSON.stringify(row.sounds) : '';
  $('regeditinfo').textContent = ST.regSel>=0 ? `Editing ${ST.regSection}[${ST.regSel}]` : 'Click a row to edit it here.';
}
function pickReg(i){ ST.regSel = i; renderRegistry(); }
function applyQuickFields(){
  const reg = ST.registry; if(!reg || ST.regSel<0) return;
  const rows = reg[ST.regSection]||[]; const row = rows[ST.regSel]; if(!row) return;
  const label = $('reg_label').value;
  if(label !== ''){ if('label' in row || ST.regSection==='props') row.label = label; else if('display' in row || ST.regSection==='weapons' || ST.regSection==='characters' || ST.regSection==='items' || ST.regSection==='sounds') row.display = label; else row.name = label; }
  const slot = $('reg_slot').value.trim();
  if(slot){ if(row.slot && typeof row.slot === 'object') row.slot.slot = slot; else row.slot = slot; }
  const klass = $('reg_klass').value.trim(); if(klass) row.klass = klass;
  const beh = $('reg_behaviour').value.trim(); if(beh && ST.regSection==='props') row.behaviour = beh;
  const st = $('reg_stats').value.trim();
  if(st){ try { row.stats = JSON.parse(st); } catch(e){} }
  const so = $('reg_sounds').value.trim();
  if(so){ try { row.sounds = JSON.parse(so); } catch(e){} }
  $('regedit').value = JSON.stringify(row, null, 1);
}
function applyRegEditJson(){
  // The whole-entry JSON box edits the selected row live; Apply writes it into the registry.
  $('regeditinfo').textContent = 'JSON edited (press Apply to registry)';
}
function applyRegEdit(){
  try {
    const val = JSON.parse($('regedit').value);
    if(ST.regSel<0 || !ST.registry[ST.regSection]) return;
    ST.registry[ST.regSection][ST.regSel] = val;
    renderRegistry(); $('regeditinfo').textContent = 'Applied (press Save registry to write it to disk)';
  } catch(e){ $('regeditinfo').innerHTML = `<span class="err">JSON: ${esc(e.message)}</span>`; }
}
async function saveRegistry(){
  if(!ST.registry){ await loadRegistry(); }
  const r = await api('/api/registry', ST.registry);
  if(r.error){ alert(r.error); return; }
  $('regeditinfo').textContent = 'Saved ' + (ST.status? ST.status.registry_path : '');
  refreshStatus();
}

// Props
function renderProps(){
  const reg = ST.registry;
  if(!reg){ loadRegistry().then(renderProps); return; }
  const rows = reg.props||[];
  $('propsbody').innerHTML = rows.map((p,i)=>`<tr onclick='fillProp(${JSON.stringify(JSON.stringify(p))})'><td class="mono">${esc(p.id)}</td><td>${esc(p.label||p.name||'')}</td><td>${esc(p.map||'')}</td><td><span class="pill p">${esc(p.behaviour||'static')}</span></td><td class="mono">${p.x??0}</td><td class="mono">${p.y??0}</td><td class="mono">${p.z??0}</td><td class="mono">${p.yaw??0}</td><td class="mono">${p.scale??1}</td><td><button class="small danger" onclick="event.stopPropagation();delProp('${esc(p.id)}')">x</button></td></tr>`).join('') || '<tr><td colspan="10" class="muted" style="padding:14px">No props yet. Import one, or press F8 in a map with --dev and F10 to spawn one.</td></tr>';
}
function fillProp(json){ const p = JSON.parse(json); for(const k of ['id','model','label','map','behaviour','weapon','x','y','z','yaw','scale']){ const el=$('pe_'+k); if(el) el.value = p[k]!==undefined&&p[k]!==null ? p[k] : (['x','y','z','yaw'].includes(k)?0:(k==='scale'?1:'')); } }
async function saveProp(){
  const body = {action:'upsert', id:$('pe_id').value.trim(), model:$('pe_model').value.trim(), label:$('pe_label').value.trim(), map:$('pe_map').value.trim(), behaviour:$('pe_behaviour').value, weapon:$('pe_weapon').value.trim(), x:$('pe_x').value, y:$('pe_y').value, z:$('pe_z').value, yaw:$('pe_yaw').value, scale:$('pe_scale').value};
  if(!body.id) body.name = body.label || 'prop';
  const r = await api('/api/prop', body);
  if(r.error){ $('propmsg').innerHTML = `<span class="err">${esc(r.error)}</span>`; return; }
  ST.registry.props = r.props; $('propmsg').textContent = 'Saved.'; renderProps(); refreshStatus();
}
async function delProp(id){
  if(!confirm('Delete '+id+'?')) return;
  const r = await api('/api/prop', {action:'delete', id});
  ST.registry.props = r.props; renderProps(); refreshStatus();
}
function deleteProp(){ if($('pe_id').value.trim()) delProp($('pe_id').value.trim()); }

// Jobs
async function loadJobs(){
  const r = await api('/api/jobs');
  if(r.error) return;
  $('jobslist').innerHTML = r.jobs.map(j=>{
    const pct = j.total?Math.round(100*j.done/j.total):0;
    return `<div class="card" style="margin-bottom:10px"><div class="row between"><b>${esc(j.kind)}</b><span class="pill">${esc(j.state)}</span></div>
      <div class="row" style="margin:6px 0"><span class="mono">${j.done}/${j.total}</span><div class="progress grow"><i style="width:${pct}%"></i></div><span class="mono ${j.failed?'err':'okc'}">${j.ok} ok · ${j.failed} failed</span></div>
      <div class="mono muted">${esc(j.summary||'')}</div>
      ${j.errors.length? '<div class="log" style="height:auto;margin-top:6px">'+j.errors.map(e=>`<span class="e">✗ ${esc(e.item)}: ${esc(e.error)}</span>`).join('\n')+'</div>':''}
    </div>`;
  }).join('') || '<div class="muted">No jobs yet.</div>';
}

// Folder / file picker
function pickFolder(target){ ST.pick = {target, file:false}; openPick(target==='outdir' ? $('outdir').value : $('datadir').value); }
function pickFile(target){ ST.pick = {target, file:true}; openPick($(target).value ? $(target).value.replace(/[\\/][^\\/]*$/,'') : ''); }
async function openPick(path){ $('fsmodal').style.display='flex'; $('fspath').value = path||''; await browseFs(path||''); }
function closePick(){ $('fsmodal').style.display='none'; }
async function browseFs(path){
  const r = await api('/api/fs?path='+encodeURIComponent(path||''));
  $('fspath').value = r.path||path||'';
  $('fsinfo').textContent = r.is_data ? 'Soldier Front data folder detected' : '';
  const rows = [];
  if(r.parent && r.parent!==r.path) rows.push(`<div class="d" onclick="browseFs(${JSON.stringify(r.parent)})">.. (up)</div>`);
  (r.dirs||[]).forEach(d=>rows.push(`<div class="d" onclick="browseFs(${JSON.stringify((r.path+'\\'+d).replace(/\\\\/g,'\\'))})">[DIR] ${esc(d)}</div>`));
  if(ST.pick.file) (r.files||[]).forEach(f=>rows.push(`<div onclick="pickThisFile(${JSON.stringify((r.path+'\\'+f).replace(/\\\\/g,'\\'))})">${esc(f)}</div>`));
  $('fslist').innerHTML = rows.join('') || '<div class="muted">Empty folder</div>';
}
function pickThisFile(path){ $(ST.pick.target).value = path; closePick(); }
function chooseThis(){ $(ST.pick.target).value = $('fspath').value; closePick(); }

// Drag-and-drop folder / zip import
function readEntry(entry, path, out){
  return new Promise(resolve=>{
    if(!entry) return resolve();
    if(entry.isFile){
      entry.file(f=>{ out.push({name:(path?path+'/':'')+f.name, file:f}); resolve(); }, ()=>resolve());
    } else if(entry.isDirectory){
      const reader = entry.createReader();
      const all = [];
      const next = ()=>reader.readEntries(async batch=>{
        if(!batch.length){ for(const e of all) await readEntry(e, (path?path+'/':'')+entry.name, out); resolve(); }
        else { all.push(...batch); next(); }
      }, ()=>resolve());
      next();
    } else resolve();
  });
}
async function onDropFiles(ev){
  ev.preventDefault(); ev.currentTarget.style.borderColor='';
  const items = [...(ev.dataTransfer.items||[])];
  const files = [];
  const entries = items.map(it=>it.webkitGetAsEntry && it.webkitGetAsEntry()).filter(Boolean);
  if(entries.length){ for(const e of entries) await readEntry(e, '', files); }
  else { [...(ev.dataTransfer.files||[])].forEach(f=>files.push({name:f.name, file:f})); }
  if(!files.length){
    const direct = [...(ev.dataTransfer.files||[])]; direct.forEach(f=>files.push({name:f.name, file:f}));
  }
  await uploadFiles(files.map(x=>({name:x.name, file:x.file || x})));
}
async function onPickFolder(fileList){
  const arr = [...fileList].map(f=>({name:f.webkitRelativePath || f.name, file:f}));
  await uploadFiles(arr);
}
async function uploadFiles(items){
  if(!items.length) return;
  $('dropinfo').textContent = `Uploading ${items.length} file(s)...`;
  let last = null;
  for(const it of items){
    try{
      const r = await fetch('/api/upload?name='+encodeURIComponent(it.name), {method:'PUT', headers:{'Content-Type':'application/octet-stream'}, body:it.file});
      last = await r.json();
      if(last.error){ $('dropinfo').innerHTML = `<span class="err">${esc(last.error)}</span>`; return; }
    }catch(e){ $('dropinfo').innerHTML = `<span class="err">${esc(String(e))}</span>`; return; }
  }
  if(!last) return;
  const m = last.meshes||[], t = last.textures||[];
  $('dropinfo').textContent = `${last.saved} file(s) -> ${last.dir}`;
  $('b_dir').value = last.dir;
  $('batchinfo').textContent = `${m.length} mesh(es), ${t.length} texture(s) found: ` + m.slice(0,6).join(', ') + (m.length>6?' ...':'');
  if(m.length){
    const base = m[0].split('/').pop().replace(/\.(obj|gltf|glb)$/i,'');
    const tex = t.find(x=>x.toLowerCase().includes(base.toLowerCase())) || t[0];
    const stem = base.toLowerCase().replace(/[^a-z0-9_-]/g,'_');
    if($('w_name') && !$('w_name').value) $('w_name').value = stem;
    if($('w_mesh') && !$('w_mesh').value) $('w_mesh').value = last.dir.replace(/\\$/,'') + (last.dir.includes('\\')?'\\':'/') + m[0].replace(/\//g, last.dir.includes('\\')?'\\':'/');
    if($('w_tex') && !$('w_tex').value && tex) $('w_tex').value = last.dir + (last.dir.includes('\\')?'\\':'/') + tex.replace(/\//g,'\\');
    if($('p_mesh') && !$('p_mesh').value) $('p_mesh').value = $('w_mesh').value;
    if($('p_tex') && !$('p_tex').value && tex) $('p_tex').value = $('w_tex').value;
  }
  impTab('weapon');
}
async function doBatchImport(){
  const body = {kind:$('b_kind').value, dir:$('b_dir').value.trim(), template:$('b_template').value.trim(), piece:$('b_piece').value.trim(), prefix:$('b_prefix').value.trim(), replace:$('b_replace').value.trim()};
  if(!body.dir){ alert('Drop a folder or zip first, or pick a folder.'); return; }
  if((body.kind==='weapon' || body.kind==='character') && !body.template){ alert('Batch import needs a template (e.g. ak74 or delta).'); return; }
  $('impresult').innerHTML = '<span class="muted">Working...</span>';
  const r = await api('/api/import_batch', body);
  if(r.error){ $('impresult').innerHTML = `<span class="err">${esc(r.error)}</span>`; return; }
  watchJob(r.job, 'import');
}

// Keyboard shortcuts: Ctrl+E export, Ctrl+F filter, Ctrl+S save registry, Ctrl+J jobs, ? help
window.addEventListener('keydown', ev=>{
  const c = ev.ctrlKey || ev.metaKey;
  if(c && ev.key.toLowerCase()==='e'){ ev.preventDefault(); if($('v-export').classList.contains('sel')) startExport(); else go('export'); }
  else if(c && ev.key.toLowerCase()==='f'){ ev.preventDefault(); go('export'); const q=$('q'); if(q){ q.focus(); q.select(); } }
  else if(c && ev.key.toLowerCase()==='s'){ ev.preventDefault(); if(ST.registry) saveRegistry(); else if($('v-export').classList.contains('sel')) startExport(); }
  else if(c && ev.key.toLowerCase()==='j'){ ev.preventDefault(); go('jobs'); }
  else if(ev.key==='?' && document.activeElement && !['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName)){ go('help'); }
});

// Boot
(async function(){
  await refreshStatus(); renderKindTabs(); await loadBrowse(); await loadTemplates();
  setInterval(()=>{ if(!ST.jobTimer) refreshStatus(); }, 8000);
})();
</script>
</body>
</html>
"""
