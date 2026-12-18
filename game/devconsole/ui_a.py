"""First half of the Dev Console page (HTML + CSS). Joined with ui_b.HTML_B by ui.py."""

HTML_A = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Frontborne Dev Console</title>
<style>
:root{--bg:#0d1117;--panel:#151b23;--panel2:#1b232d;--line:#2a3542;--line2:#384656;--txt:#dce3ea;--dim:#8b98a7;--orange:#ff8434;--orange2:#ffa366;--ok:#59d38c;--bad:#ff6161;--warn:#ffd166;--mono:'Cascadia Code','Consolas','Courier New',monospace}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--bg);color:var(--txt);font:13px/1.45 'Segoe UI',system-ui,sans-serif}
body{display:flex;flex-direction:column;overflow:hidden}
header{display:flex;align-items:center;gap:14px;padding:10px 16px;background:linear-gradient(180deg,#1a212b,#12171e);border-bottom:2px solid var(--orange);flex:0 0 auto}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;letter-spacing:.06em;font-size:15px;text-transform:uppercase;white-space:nowrap}
.brand .mark{width:26px;height:26px;background:var(--orange);clip-path:polygon(0 0,100% 0,100% 70%,70% 100%,0 100%);display:grid;place-items:center;color:#12171e;font-weight:900;font-size:14px}
.brand small{color:var(--dim);font-weight:400;letter-spacing:.02em;text-transform:none;font-size:11px;margin-left:4px}
.databar{display:flex;align-items:center;gap:8px;flex:1;min-width:0}
input[type=text],input[type=number],select,textarea{background:#0c1117;border:1px solid var(--line);color:var(--txt);border-radius:4px;padding:6px 8px;font:inherit;outline:none;min-width:0}
input:focus,select:focus,textarea:focus{border-color:var(--orange)}
button{background:var(--panel2);color:var(--txt);border:1px solid var(--line2);border-radius:4px;padding:6px 12px;font:inherit;font-weight:600;cursor:pointer;white-space:nowrap}
button:hover{border-color:var(--orange);color:#fff}
button.primary{background:var(--orange);border-color:var(--orange);color:#12171e}
button.primary:hover{background:var(--orange2)}
button.ghost{background:transparent}
button.small{padding:3px 8px;font-size:11px;font-weight:600}
button.danger{border-color:#5a2b2b;color:#ff9a9a}
button:disabled{opacity:.45;cursor:default}
.dot{width:9px;height:9px;border-radius:50%;background:var(--bad);display:inline-block;flex:0 0 auto}
.dot.on{background:var(--ok);box-shadow:0 0 8px #59d38c88}
main{flex:1;display:flex;min-height:0}
nav{width:176px;flex:0 0 auto;background:var(--panel);border-right:1px solid var(--line);padding:10px 8px;display:flex;flex-direction:column;gap:3px}
nav .sec{font-size:10px;letter-spacing:.14em;color:var(--dim);text-transform:uppercase;margin:10px 8px 4px}
nav a{display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:4px;color:var(--txt);text-decoration:none;cursor:pointer;border-left:3px solid transparent;font-weight:600}
nav a:hover{background:var(--panel2)}
nav a.sel{background:linear-gradient(90deg,#2a1c12,#1a212b);border-left-color:var(--orange);color:#fff}
nav a .ico{width:16px;text-align:center;color:var(--orange);font-weight:700}
nav .foot{margin-top:auto;font-size:11px;color:var(--dim);padding:8px}
#work{flex:1;display:flex;flex-direction:column;min-width:0;min-height:0}
.view{display:none;flex:1;min-height:0;overflow:auto;padding:14px 16px}
.view.sel{display:block}
h2{margin:0 0 4px;font-size:16px;letter-spacing:.03em}
h3{margin:0 0 8px;font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--orange)}
.sub{color:var(--dim);font-size:12px;margin-bottom:10px}
.grid{display:grid;gap:12px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:12px}
.card.tight{padding:10px}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.row.between{justify-content:space-between}
.grow{flex:1;min-width:0}
label.f{display:flex;flex-direction:column;gap:3px;font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.06em}
label.f input,label.f select,label.f textarea{text-transform:none;letter-spacing:0;color:var(--txt);font-size:13px}
.tabs{display:flex;gap:4px;flex-wrap:wrap;margin-bottom:10px}
.tabs button{border-radius:14px;padding:4px 12px;font-size:12px}
.tabs button.sel{background:#2a1c12;border-color:var(--orange);color:var(--orange2)}
.tablewrap{background:var(--panel);border:1px solid var(--line);border-radius:6px;overflow:auto;max-height:46vh}
table{width:100%;border-collapse:collapse;font-size:12px}
th{position:sticky;top:0;background:#1c2530;text-align:left;padding:7px 8px;font-size:10px;letter-spacing:.1em;text-transform:uppercase;color:var(--dim);border-bottom:1px solid var(--line);cursor:pointer;white-space:nowrap}
td{padding:5px 8px;border-bottom:1px solid #1e2732;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:420px}
tr:hover td{background:#19212b}
tr.pick td{background:#241a12}
.kind{display:inline-block;padding:1px 6px;border-radius:3px;font-size:10px;font-weight:700;letter-spacing:.04em;background:#222d3a;color:var(--orange2);text-transform:uppercase}
.kind.weapon_model{background:#3a2413;color:#ffb27d}.kind.soldier_model{background:#1d3326;color:#8be3b0}.kind.texture{background:#1f2c3a;color:#8cc4ff}.kind.sound{background:#32243d;color:#d6a8ff}.kind.map{background:#243432;color:#7fe0d0}.kind.animation{background:#3a2f15;color:#ffe08a}
.mono{font-family:var(--mono);font-size:11.5px}
.muted{color:var(--dim)}
.err{color:var(--bad)}.okc{color:var(--ok)}.warnc{color:var(--warn)}
.progress{height:8px;background:#0c1117;border:1px solid var(--line);border-radius:5px;overflow:hidden}
.progress > i{display:block;height:100%;width:0;background:linear-gradient(90deg,#ff8434,#ffb27d);transition:width .15s}
.log{background:#090d12;border:1px solid var(--line);border-radius:6px;padding:8px 10px;height:150px;overflow:auto;font-family:var(--mono);font-size:11.5px;white-space:pre-wrap}
.log .e{color:var(--bad)}.log .g{color:var(--ok)}.log .d{color:var(--dim)}
.badge{font-family:var(--mono);font-size:11px;background:#0c1117;border:1px solid var(--line);padding:2px 6px;border-radius:3px;color:var(--orange2)}
.split{display:grid;grid-template-columns:1.1fr .9fr;gap:12px}
@media(max-width:1100px){.split{grid-template-columns:1fr}}
.fsbox{background:#0c1117;border:1px solid var(--line);border-radius:6px;padding:8px;max-height:260px;overflow:auto;font-family:var(--mono);font-size:12px}
.fsbox div{padding:2px 4px;border-radius:3px;cursor:pointer}
.fsbox div:hover{background:#1d2732}
.fsbox .d{color:var(--orange2)}
.pill{font-size:10px;padding:1px 6px;border-radius:8px;background:#222d3a;color:var(--dim);text-transform:uppercase;letter-spacing:.05em}
.pill.w{background:#3a2413;color:#ffb27d}.pill.c{background:#1d3326;color:#8be3b0}.pill.p{background:#243432;color:#7fe0d0}.pill.i{background:#32243d;color:#d6a8ff}
.keyhint{display:inline-block;border:1px solid var(--line2);border-bottom-width:2px;border-radius:4px;padding:0 5px;font-family:var(--mono);font-size:11px;color:var(--orange2);background:#0c1117}
footer{flex:0 0 auto;display:flex;align-items:center;gap:12px;padding:6px 14px;background:var(--panel);border-top:1px solid var(--line);font-size:11.5px;color:var(--dim)}
footer .grow{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
</style>
</head>
<body>
<header>
  <div class="brand"><span class="mark">F</span><span>Frontborne Dev Console<small id="ver"></small></span></div>
  <div class="databar">
    <span id="datadot" class="dot"></span>
    <input id="datadir" type="text" class="grow mono" placeholder="data folder (game\\bin\\data or ..\\play-soldier-front\\data)" title="Soldier Front data folder">
    <button class="small" onclick="pickFolder('datadir')">Browse</button>
    <button class="small primary" onclick="applyDataDir()">Open</button>
    <button class="small" onclick="reloadAll()">Refresh</button>
  </div>
</header>
<main>
  <nav>
    <div class="sec">Assets</div>
    <a data-v="export" class="sel" onclick="go('export')"><span class="ico">&#8681;</span>Browse &amp; Export</a>
    <a data-v="import" onclick="go('import')"><span class="ico">&#8679;</span>Import</a>
    <div class="sec">Game</div>
    <a data-v="registry" onclick="go('registry')"><span class="ico">&#9776;</span>Registry &amp; Labels</a>
    <a data-v="props" onclick="go('props')"><span class="ico">&#10022;</span>Props &amp; Placement</a>
    <div class="sec">Tool</div>
    <a data-v="jobs" onclick="go('jobs')"><span class="ico">&#8635;</span>Jobs &amp; Log</a>
    <a data-v="help" onclick="go('help')"><span class="ico">?</span>How it works</a>
    <div class="foot" style="margin-top:6px;padding:4px 8px;line-height:1.7"><span class="keyhint">Ctrl</span>+<span class="keyhint">E</span> export &middot; <span class="keyhint">Ctrl</span>+<span class="keyhint">F</span> filter &middot; <span class="keyhint">Ctrl</span>+<span class="keyhint">S</span> save &middot; <span class="keyhint">Ctrl</span>+<span class="keyhint">J</span> jobs</div>
    <div class="foot">Python 3.12 stdlib<br>local only &middot; 127.0.0.1</div>
  </nav>
  <div id="work">

    <!-- EXPORT -->
    <section id="v-export" class="view sel">
      <div class="row between" style="margin-bottom:8px">
        <div><h2>Browse &amp; Export</h2><div class="sub">Pick many or all. Each model goes out as OBJ + MTL + PNG textures + glTF/GLB + a sidecar JSON (source, scale, bones, textures).</div></div>
        <div class="row"><span class="badge" id="entrycount">0 files</span></div>
      </div>
      <div class="tabs" id="kindtabs"></div>
      <div class="row" style="margin-bottom:8px">
        <input id="q" type="text" placeholder="Filter by name or key (e.g. ak74, sf_c_delta, .lma)" style="width:320px" oninput="loadBrowse()">
        <label class="f" style="flex-direction:row;align-items:center;gap:6px;text-transform:none;letter-spacing:0;font-size:12px"><input type="checkbox" id="allflag" onchange="toggleAll(this.checked)"> Select all shown</label>
        <span class="muted" id="selinfo">0 selected</span>
        <span class="grow"></span>
        <label class="f"><span>Output folder</span><input id="outdir" type="text" class="mono" style="width:300px"></label>
        <button class="small" onclick="pickFolder('outdir')">Browse</button>
      </div>
      <div class="row" style="margin-bottom:10px">
        <label class="f"><span>Scale (blank = metres)</span><input id="exscale" type="number" step="0.0001" placeholder="auto" style="width:120px"></label>
        <label class="f" style="flex-direction:row;align-items:center;gap:6px;margin-top:14px"><input type="checkbox" id="exgltf" checked> glTF + GLB</label>
        <span class="grow"></span>
        <button class="primary" onclick="startExport()">&#8681; Export selected</button>
      </div>
      <div class="tablewrap">
        <table>
          <thead><tr><th style="width:28px"></th><th>Kind</th><th>Key</th><th>Pack</th><th>Size</th><th>Archive</th></tr></thead>
          <tbody id="browsetbody"><tr><td colspan="6" class="muted" style="padding:16px">Open a data folder to list assets.</td></tr></tbody>
        </table>
      </div>
      <div class="card tight" style="margin-top:10px">
        <div class="row between"><span class="mono" id="exportprogtext">No export running.</span><span class="mono" id="exportprogcount"></span></div>
        <div class="progress" style="margin-top:6px"><i id="exportprog"></i></div>
      </div>
    </section>

    <!-- IMPORT -->
    <section id="v-import" class="view">
      <h2>Import</h2>
      <div class="sub">Bring OBJ / glTF (+ PNG textures) back into the game's formats. Everything writes to the dev layer (<span class="mono" id="layerdir"></span>) and the JSON registry (<span class="mono" id="regpath"></span>). Round trip: export the AK-74 (or any gun), edit it, import it with the same template.</div>
      <div id="dropzone" class="card" style="border-style:dashed;text-align:center;margin-bottom:10px;padding:14px" ondragover="event.preventDefault();this.style.borderColor='var(--orange)'" ondragleave="this.style.borderColor=''" ondrop="onDropFiles(event)">
        <b>Drag and drop</b> a folder, a .zip, or some .obj / .gltf / .glb + texture files here. They go into <span class="mono" id="inboxdir"></span>; then use <b>Batch import</b> below or fill a form from the found files.
        <div class="row" style="justify-content:center;margin-top:8px"><input id="folderpick" type="file" webkitdirectory multiple style="display:none" onchange="onPickFolder(this.files)"><button class="small" onclick="document.getElementById('folderpick').click()">Pick a folder...</button><input id="zip_pick" type="file" accept=".zip,.obj,.gltf,.glb,.png,.jpg,.jpeg,.tga,.bmp,.dds" multiple style="display:none" onchange="onPickFolder(this.files)"><button class="small" onclick="document.getElementById('zip_pick').click()">Pick files / zip...</button><span class="mono muted" id="dropinfo"></span></div>
      </div>
      <div class="tabs" id="imptabs">
        <button data-k="weapon" class="sel" onclick="impTab('weapon')">Weapon (LMA)</button>
        <button data-k="character" onclick="impTab('character')">Character (FXA/LMA)</button>
        <button data-k="prop" onclick="impTab('prop')">Prop (map model)</button>
        <button data-k="texture" onclick="impTab('texture')">Texture</button>
        <button data-k="sound" onclick="impTab('sound')">Sound</button>
        <button data-k="item" onclick="impTab('item')">Item / Label only</button>
      </div>
      <div class="split">
        <div class="card">
          <div id="imp-weapon" class="impform">
            <h3>Weapon slot</h3>
            <div class="grid" style="grid-template-columns:1fr 1fr">
              <label class="f"><span>Name (id, lower case)</span><input id="w_name" type="text" placeholder="myak"></label>
              <label class="f"><span>Display name</span><input id="w_display" type="text" placeholder="My AK"></label>
              <label class="f"><span>Template weapon (rig, hands, clips)</span><select id="w_template"></select></label>
              <label class="f"><span>Replace base weapon code (optional)</span><input id="w_replace" type="text" placeholder="A013 = AK-74; blank = new slot"></label>
              <label class="f" style="grid-column:1/-1"><span>Mesh file (.obj, .gltf, .glb)</span><div class="row"><input id="w_mesh" type="text" class="grow mono" placeholder="C:\\...\\sf_a_g_ak74.obj"><button class="small" onclick="pickFile('w_mesh')">Browse</button></div></label>
              <label class="f" style="grid-column:1/-1"><span>Textures (one PNG/JPG path; blank keeps the template's)</span><div class="row"><input id="w_tex" type="text" class="grow mono" placeholder="optional"><button class="small" onclick="pickFile('w_tex')">Browse</button></div></label>
            </div>
            <h3 style="margin-top:12px">Stats &amp; sounds</h3>
            <div class="grid" style="grid-template-columns:repeat(4,1fr)">
              <label class="f"><span>Damage</span><input id="w_damage" type="number" placeholder="36"></label>
              <label class="f"><span>Fire rate (rpm)</span><input id="w_rpm" type="number" placeholder="650"></label>
              <label class="f"><span>Range (cm)</span><input id="w_range" type="number" placeholder="9000"></label>
              <label class="f"><span>Spread (deg)</span><input id="w_spread" type="number" step="0.01" placeholder="0.32"></label>
              <label class="f"><span>Magazine</span><input id="w_mag" type="number" placeholder="30"></label>
              <label class="f"><span>Reload (s)</span><input id="w_reload" type="number" step="0.05" placeholder="2.4"></label>
              <label class="f"><span>Melee range (cm)</span><input id="w_melee" type="number" placeholder="120"></label>
              <label class="f"><span>Slot / class</span><select id="w_slot"><option>Primary</option><option>Secondary</option><option>Melee</option><option>Throw</option></select></div>
              <label class="f" style="grid-column:1/-1"><span>Sound name (weapon sounds map key, e.g. ak)</span><input id="w_sounds" type="text" placeholder="ak"></label>
            </div>
            <div class="row" style="margin-top:12px"><span class="grow"></span><button class="primary" onclick="doImport('weapon')">&#8679; Import weapon</button></div>
          </div>
          <div id="imp-character" class="impform" style="display:none">
            <h3>Soldier skin</h3>
            <div class="grid" style="grid-template-columns:1fr 1fr">
              <label class="f"><span>Name (id, lower case)</span><input id="c_name" type="text" placeholder="ghost"></label>
              <label class="f"><span>Display name</span><input id="c_display" type="text" placeholder="Ghost"></label>
              <label class="f"><span>Template character (rig + other pieces)</span><select id="c_template" onchange="fillPieces()"></select></label>
              <label class="f"><span>Piece to replace</span><select id="c_piece"></select></label>
              <label class="f" style="grid-column:1/-1"><span>Mesh file (.obj, .gltf, .glb)</span><div class="row"><input id="c_mesh" type="text" class="grow mono"><button class="small" onclick="pickFile('c_mesh')">Browse</button></div></label>
              <label class="f" style="grid-column:1/-1"><span>Texture (optional)</span><div class="row"><input id="c_tex" type="text" class="grow mono"><button class="small" onclick="pickFile('c_tex')">Browse</button></div></label>
            </div>
            <div class="row" style="margin-top:12px"><span class="grow"></span><button class="primary" onclick="doImport('character')">&#8679; Import character</button></div>
          </div>
          <div id="imp-prop" class="impform" style="display:none">
            <h3>Map prop</h3>
            <div class="grid" style="grid-template-columns:1fr 1fr">
              <label class="f"><span>Name (id, lower case)</span><input id="p_name" type="text" placeholder="crate"></label>
              <label class="f"><span>Label</span><input id="p_label" type="text" placeholder="Ammo Crate"></label>
              <label class="f"><span>Mesh file (.obj, .gltf, .glb)</span><div class="row"><input id="p_mesh" type="text" class="grow mono"><button class="small" onclick="pickFile('p_mesh')">Browse</button></div></label>
              <label class="f"><span>Texture (optional)</span><div class="row"><input id="p_tex" type="text" class="grow mono"><button class="small" onclick="pickFile('p_tex')">Browse</button></div></label>
              <label class="f"><span>Map (blank = place in game)</span><input id="p_map" type="text" placeholder="crossroad"></label>
              <label class="f"><span>Behaviour</span><select id="p_behaviour"><option>static</option><option>pickup</option><option>weapon_spawn</option><option>loot_spawn</option><option>door</option><option>cover</option></select></label>
              <label class="f"><span>Weapon (weapon_spawn / pickup, e.g. ak74 or x:dev:myak)</span><input id="p_weapon" type="text" placeholder="ak74"></label>
              <label class="f"><span>X</span><input id="p_x" type="number" value="0"></label>
              <label class="f"><span>Y</span><input id="p_y" type="number" value="0"></label>
              <label class="f"><span>Z</span><input id="p_z" type="number" value="0"></label>
              <label class="f"><span>Yaw (deg)</span><input id="p_yaw" type="number" value="0"></label>
              <label class="f"><span>Scale</span><input id="p_scale" type="number" step="0.05" value="1"></label>
            </div>
            <div class="row" style="margin-top:12px"><span class="grow"></span><button class="primary" onclick="doImport('prop')">&#8679; Import prop</button></div>
            <p class="muted" style="font-size:11px;margin:8px 0 0">A <b>weapon_spawn</b> or <b>pickup</b> prop with a weapon code puts that gun on the floor at the prop in a <span class="mono">--dev-console</span> match; walk to it and press the Pick up key to take it.</p>
          </div>
          <div id="imp-texture" class="impform" style="display:none">
            <h3>Texture</h3>
            <div class="grid" style="grid-template-columns:1fr 1fr">
              <label class="f"><span>Name (stem used in LMA materials)</span><input id="t_name" type="text" placeholder="mypattern"></label>
              <label class="f"><span>File (PNG, JPG, TGA, BMP, DDS)</span><div class="row"><input id="t_file" type="text" class="grow mono"><button class="small" onclick="pickFile('t_file')">Browse</button></div></label>
              <label class="f"><span>Pack archive</span><select id="t_pack"><option>weapon</option><option>force</option><option>area</option><option>menu</option><option>lobby</option></select></label>
              <label class="f"><span>Sub-folder key (optional)</span><input id="t_folder" type="text" placeholder="x/dev/bhw/sf_a_texture"></label>
            </div>
            <div class="row" style="margin-top:12px"><span class="grow"></span><button class="primary" onclick="doImport('texture')">&#8679; Import texture</button></div>
          </div>
          <div id="imp-sound" class="impform" style="display:none">
            <h3>Sound</h3>
            <div class="grid" style="grid-template-columns:1fr 1fr">
              <label class="f"><span>Name</span><input id="s_name" type="text" placeholder="beep"></label>
              <label class="f"><span>File (WAV/OGG)</span><div class="row"><input id="s_file" type="text" class="grow mono"><button class="small" onclick="pickFile('s_file')">Browse</button></div></label>
              <label class="f"><span>Display name</span><input id="s_display" type="text"></label>
              <label class="f"><span>Used by (weapon / map / label)</span><input id="s_slot" type="text" placeholder="myak"></label>
            </div>
            <div class="row" style="margin-top:12px"><span class="grow"></span><button class="primary" onclick="doImport('sound')">&#8679; Import sound</button></div>
          </div>
          <div id="imp-item" class="impform" style="display:none">
            <h3>Item (label + registry entry)</h3>
            <div class="grid" style="grid-template-columns:1fr 1fr">
              <label class="f"><span>Name (id)</span><input id="i_name" type="text" placeholder="medkit"></label>
              <label class="f"><span>Display name</span><input id="i_display" type="text"></label>
              <label class="f"><span>Map / slot</span><input id="i_map" type="text" placeholder="crossroad"></label>
              <label class="f"><span>Behaviour / note</span><input id="i_note" type="text" placeholder="pickup"></label>
            </div>
            <div class="row" style="margin-top:12px"><span class="grow"></span><button class="primary" onclick="doImport('item')">&#8679; Register item</button></div>
          </div>
        </div>
        <div class="card">
          <h3>Batch import (folder or zip from above)</h3>
          <div class="grid" style="grid-template-columns:1fr 1fr">
            <label class="f"><span>Kind</span><select id="b_kind"><option>weapon</option><option>character</option><option>prop</option></select></label>
            <label class="f"><span>Source folder (inbox or any folder)</span><div class="row"><input id="b_dir" type="text" class="grow mono" placeholder="folder with .obj/.gltf/.glb files"><button class="small" onclick="pickFolder('b_dir')">Browse</button></div></label>
            <label class="f"><span>Template weapon / character</span><input id="b_template" type="text" placeholder="ak74 / delta"></label>
            <label class="f"><span>Character piece (character only)</span><input id="b_piece" type="text" placeholder="body"></label>
            <label class="f"><span>Name prefix (optional)</span><input id="b_prefix" type="text" placeholder="dev_"></label>
            <label class="f"><span>Replace base weapon code (optional)</span><input id="b_replace" type="text" placeholder="blank = new slots"></label>
          </div>
          <div class="row" style="margin-top:10px"><span class="muted" id="batchinfo"></span><span class="grow"></span><button class="small primary" onclick="doBatchImport()">&#8679; Batch import all meshes</button></div>
          <h3 style="margin-top:14px">Result</h3>
          <div id="impresult" class="mono muted">Nothing imported yet in this session.</div>
          <div style="height:8px"></div>
          <div class="progress"><i id="impprog"></i></div>
          <div class="mono" id="impprogtext" style="margin-top:6px"></div>
          <h3 style="margin-top:14px">Templates found in the data folder</h3>
          <div id="templates" class="mono muted" style="max-height:220px;overflow:auto">Open a data folder to list weapon folders and character folders.</div>
        </div>
      </div>
    </section>

    <!-- REGISTRY -->
    <section id="v-registry" class="view">
      <div class="row between" style="margin-bottom:8px">
        <div><h2>Registry &amp; Labels</h2><div class="sub">One JSON registry the game reads with <span class="mono">--dev</span>. Edit labels, slots, stats and sounds; Save writes the file.</div></div>
        <div class="row"><button class="small" onclick="loadRegistry()">Reload</button><button class="small primary" onclick="saveRegistry()">Save registry</button></div>
      </div>
      <div class="card"><div class="row between"><span class="mono" id="regfile"></span><span class="mono" id="regcounts"></span></div></div>
      <div class="tabs" id="regtabs" style="margin-top:10px">
        <button data-s="assets" class="sel" onclick="regTab('assets')">All assets</button>
        <button data-s="weapons" onclick="regTab('weapons')">Weapons</button>
        <button data-s="characters" onclick="regTab('characters')">Characters</button>
        <button data-s="props" onclick="regTab('props')">Props</button>
        <button data-s="items" onclick="regTab('items')">Items</button>
        <button data-s="textures" onclick="regTab('textures')">Textures</button>
        <button data-s="sounds" onclick="regTab('sounds')">Sounds</button>
      </div>
      <div class="row" style="margin-bottom:8px"><input id="regsearch" type="text" placeholder="Search label, name, slot, stats, sounds..." style="width:360px" oninput="renderRegistry()"><span class="muted" id="regfound"></span></div>
      <div class="tablewrap"><table><thead id="reghead"></thead><tbody id="regbody"></tbody></table></div>
      <div class="card" style="margin-top:10px">
        <h3>Edit entry: label, slot, stats, sounds</h3>
        <div class="grid" style="grid-template-columns:repeat(4,1fr)">
          <label class="f"><span id="reg_label_l">Label / display name</span><input id="reg_label" type="text" oninput="applyQuickFields()"></label>
          <label class="f"><span>Slot</span><input id="reg_slot" type="text" placeholder="Primary / Secondary / Melee" oninput="applyQuickFields()"></label>
          <label class="f"><span>Class</span><input id="reg_klass" type="text" placeholder="Rifle / Smg / Sniper" oninput="applyQuickFields()"></label>
          <label class="f"><span>Behaviour (props)</span><input id="reg_behaviour" type="text" placeholder="static / pickup / weapon_spawn" oninput="applyQuickFields()"></label>
        </div>
        <div class="grid" style="grid-template-columns:1fr 1fr;margin-top:8px">
          <label class="f"><span>Stats (JSON object)</span><textarea id="reg_stats" class="mono" style="height:64px" oninput="applyQuickFields()"></textarea></label>
          <label class="f"><span>Sounds (JSON object)</span><textarea id="reg_sounds" class="mono" style="height:64px" oninput="applyQuickFields()"></textarea></label>
        </div>
        <h3 style="margin-top:10px">Whole entry (JSON)</h3>
        <textarea id="regedit" class="mono" style="width:100%;height:130px" oninput="applyRegEditJson()"></textarea>
        <div class="row" style="margin-top:8px"><span class="muted" id="regeditinfo">Click a row to edit it here.</span><span class="grow"></span><button class="small" onclick="applyRegEdit()">Apply to registry (not saved yet)</button><button class="small primary" onclick="applyRegEdit();saveRegistry()">Apply &amp; save</button></div>
      </div>
    </section>

    <!-- PROPS -->
    <section id="v-props" class="view">
      <h2>Props &amp; Placement</h2>
      <div class="sub">Props placed by the console or saved from the game's placement mode. Each has a map, x/y/z (cm), yaw (deg), scale, label and behaviour.</div>
      <div class="split">
        <div>
          <div class="tablewrap" style="max-height:52vh"><table>
            <thead><tr><th>ID</th><th>Label</th><th>Map</th><th>Behaviour</th><th>X</th><th>Y</th><th>Z</th><th>Yaw</th><th>Scale</th><th></th></tr></thead>
            <tbody id="propsbody"></tbody>
          </table></div>
        </div>
"""
