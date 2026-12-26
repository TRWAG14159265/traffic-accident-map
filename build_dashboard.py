#!/usr/bin/env python3
"""Build interactive 北北基宜桃 易肇事路口熱點地圖 (A1/A2 dual-layer + heatmap + Top 20).

Reads data/hotspots.json produced by parse_accidents.py.
Outputs data/dashboard.html & docs/index.html.
"""

from __future__ import annotations

import json
from pathlib import Path

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-Hant" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>北北基宜桃 易肇事路口熱點地圖</title>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext y='.9em' font-size='88'%3E%F0%9F%9A%A8%3C/text%3E%3C/svg%3E" />
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script src="https://unpkg.com/leaflet.heat@0.2.0/dist/leaflet-heat.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js"></script>
  <style>
    :root { --bg:#f4f6f9;--surface:#fff;--surface2:#f8fafc;--border:#e5e7eb;--text:#111827;--muted:#6b7280;--accent:#2563eb;--grid:rgba(15,23,42,.08); }
    html[data-theme="dark"] { --bg:#0b1120;--surface:#111827;--surface2:#1e293b;--border:#263348;--text:#f3f4f6;--muted:#9ca3af;--accent:#60a5fa;--grid:rgba(148,163,184,.16); }
    *{box-sizing:border-box}
    body{margin:0;font-family:'Segoe UI','Microsoft JhengHei',system-ui,sans-serif;background:var(--bg);color:var(--text);line-height:1.5}
    .wrap{max-width:1260px;margin:0 auto;padding:18px 16px 40px}
    header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px}
    h1{margin:0;font-size:24px}.sub{font-size:12.5px;color:var(--muted);margin-top:2px}
    .controls{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:12px}
    button,select,label.chk{font:inherit;font-size:13px;padding:6px 12px;border-radius:8px;border:1px solid var(--border);background:var(--surface);color:var(--text);cursor:pointer;display:inline-flex;align-items:center;gap:6px}
    button.active{background:var(--accent);color:#fff;border-color:var(--accent)}
    .card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:14px 16px;margin-bottom:16px}
    .kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:14px}
    .kpi{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:12px 14px}
    .kpi .lbl,.kpi .note{font-size:12px;color:var(--muted)}.kpi .val{font-size:22px;font-weight:700;margin:2px 0}
    .layout{display:grid;grid-template-columns:1.65fr 1fr;gap:16px}
    @media(max-width:960px){.layout{grid-template-columns:1fr}}
    #map{height:520px;border-radius:10px;border:1px solid var(--border)}
    html[data-theme="dark"] .leaflet-tile-pane{filter:invert(100%) hue-rotate(180deg) brightness(92%) contrast(92%)}
    .legend{display:flex;flex-wrap:wrap;gap:12px;font-size:12px;color:var(--muted);margin-top:8px}
    .dot{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:4px;vertical-align:middle}
    .top-list{max-height:520px;overflow:auto;display:flex;flex-direction:column;gap:8px}
    .top-item{border:1px solid var(--border);border-radius:9px;padding:9px 11px;background:var(--surface2);cursor:pointer;transition:border-color .15s}
    .top-item:hover{border-color:var(--accent)}
    .top-item .loc{font-size:13px;font-weight:600;margin-bottom:2px}
    .top-item .meta{font-size:12px;color:var(--muted);display:flex;flex-wrap:wrap;gap:8px}
    .chart-wrap{position:relative;height:280px;width:100%}
    .badge-a1{color:#dc2626;font-weight:700}.badge-a2{color:#2563eb;font-weight:600}
    footer{text-align:center;font-size:12px;color:var(--muted);margin-top:16px}
  </style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>🚨 北北基宜桃 易肇事路口熱點地圖</h1>
      <div class="sub" id="subTitle">內政部警政署 A1（死亡）／ A2（受傷）道路交通事故空間聚合分析</div>
    </div>
    <button id="themeBtn" onclick="toggleTheme()">🌙 深色</button>
  </header>

  <div class="controls">
    <span style="font-size:13px;color:var(--muted);">時間區間：</span>
    <select id="startYm" onchange="renderAll()"></select>
    <span style="font-size:13px;color:var(--muted);">～</span>
    <select id="endYm" onchange="renderAll()"></select>
    <button onclick="setRangePreset(3)">近 3 月</button>
    <button onclick="setRangePreset(12)">近 1 年</button>
    <button onclick="setRangePreset(999)">全部</button>
  </div>

  <div class="controls">
    <button class="city-btn active" data-city="ALL" onclick="setCity('ALL')">全部 5 縣市</button>
    <button class="city-btn" data-city="台北市" onclick="setCity('台北市')">台北市</button>
    <button class="city-btn" data-city="新北市" onclick="setCity('新北市')">新北市</button>
    <button class="city-btn" data-city="基隆市" onclick="setCity('基隆市')">基隆市</button>
    <button class="city-btn" data-city="宜蘭縣" onclick="setCity('宜蘭縣')">宜蘭縣</button>
    <button class="city-btn" data-city="桃園市" onclick="setCity('桃園市')">桃園市</button>
    <span style="flex:1"></span>
    <button id="modeBubble" class="active" onclick="setMode('bubble')">⚪ 聚合圓點</button>
    <button id="modeHeat" onclick="setMode('heat')">🔥 熱力圖</button>
    <label class="chk"><input type="checkbox" id="chkA1" checked onchange="renderMap()" /><span class="dot" style="background:#dc2626"></span>A1 死亡</label>
    <label class="chk"><input type="checkbox" id="chkA2" checked onchange="renderMap()" /><span class="dot" style="background:#2563eb"></span>A2 受傷</label>
  </div>

  <div class="kpi-grid" id="kpiGrid"></div>

  <div class="layout">
    <div class="card">
      <div id="map"></div>
      <div class="legend">
        <span><i class="dot" style="background:#dc2626"></i>A1 死亡事故（深紅）</span>
        <span><i class="dot" style="background:#2563eb"></i>A2 受傷事故聚合（藍色，圓點大小＝事故件數）</span>
        <span id="fallbackNote"></span>
        <span>點擊圓點可查看詳細死傷與 Google Maps 街景連結</span>
      </div>
    </div>
    <div class="card">
      <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px;margin-bottom:8px;">
        <span style="font-weight:600;">📍 Top 20 易肇事路口</span>
        <div style="display:flex;gap:5px;align-items:center;flex-wrap:wrap;">
          <select id="distSel" onchange="onDistrictChange()" style="font-size:12px;padding:4px 8px;">
            <option value="ALL">全部行政區</option>
          </select>
          <button onclick="clearTopPin()" style="font-size:12px;padding:4px 8px;" id="clearPinBtn" title="恢復顯示全部地圖網格">顯示全部</button>
        </div>
      </div>
      <div style="font-size:11.5px;color:var(--muted);margin-bottom:6px;">勾選左側方框可**只在地圖上顯示**特定路口；點擊文字可直接飛到該點。</div>
      <div class="top-list" id="topList"></div>
    </div>
  </div>

  <div class="card">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
      <span style="font-weight:600;">📈 肇事趨勢比較（A1 / A2）</span>
      <div style="display:flex;gap:6px;">
        <button id="trendMonthBtn" class="active" onclick="setTrendMode('monthly')">逐月</button>
        <button id="trendYearBtn" onclick="setTrendMode('yearly')">逐年</button>
      </div>
    </div>
    <div class="chart-wrap"><canvas id="trendChart"></canvas></div>
  </div>

  <div class="card">
    <div style="font-weight:600;margin-bottom:8px;">🕒 24 小時肇事時段分布（A1 / A2）</div>
    <div class="chart-wrap"><canvas id="hourChart"></canvas></div>
  </div>

  <footer>資料來源：內政部警政署 道路交通事故資料（data.gov.tw）｜ 地圖圖資：國土測繪中心 NLSC</footer>
</div>
<script>
const P = __PAYLOAD__;
let curCity = 'ALL', curDist = 'ALL', curMode = 'bubble', curTrend = 'monthly';
let pinnedKeys = new Set();
let map, bubbleLayer, heatLayer, hourChart, trendChart;

function gridKey(g){ return g.city + '|' + g.lat + '|' + g.lon; }
function extractDistrict(loc){
  const s = String(loc || '').replace(/^臺/, '台').replace(/^(台北市|新北市|基隆市|宜蘭縣|桃園市)/, '');
  const m = s.match(/^([^區鎮鄉市]{1,3}[區鎮鄉市])/);
  return m ? m[1] : '';
}

(function(){ const s=localStorage.getItem('acc_theme')||'light'; document.documentElement.setAttribute('data-theme',s); updateBtn(); })();
function toggleTheme(){ const n=document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark'; document.documentElement.setAttribute('data-theme',n); localStorage.setItem('acc_theme',n); updateBtn(); renderTrend(); renderHourly(); }
function updateBtn(){ document.getElementById('themeBtn').textContent=document.documentElement.getAttribute('data-theme')==='dark'?'☀️ 淺色':'🌙 深色'; }
function css(n){ return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
function fmt(n){ return Number(n||0).toLocaleString('en-US'); }

function initMap(){
  map = L.map('map').setView([25.02, 121.50], 11);
  L.tileLayer('https://wmts.nlsc.gov.tw/wmts/EMAP/default/GoogleMapsCompatible/{z}/{y}/{x}',{attribution:'&copy; 國土測繪中心 NLSC',maxZoom:18}).addTo(map);
  bubbleLayer = L.layerGroup().addTo(map);
}
function setCity(c){ curCity=c; curDist='ALL'; pinnedKeys.clear(); document.querySelectorAll('.city-btn').forEach(b=>b.classList.toggle('active',b.dataset.city===c)); populateDistricts(); renderAll(); }
function onDistrictChange(){ curDist = document.getElementById('distSel').value || 'ALL'; pinnedKeys.clear(); renderMap(); renderTop(); }
function togglePin(key, ev){
  ev.stopPropagation();
  if(pinnedKeys.has(key)) pinnedKeys.delete(key); else pinnedKeys.add(key);
  updateClearPinBtn();
  renderMap();
  renderTop();
}
function clearTopPin(){ pinnedKeys.clear(); updateClearPinBtn(); renderMap(); renderTop(); }
function updateClearPinBtn(){
  const btn = document.getElementById('clearPinBtn');
  if(!btn) return;
  btn.textContent = pinnedKeys.size ? `顯示全部 (${pinnedKeys.size})` : '顯示全部';
  btn.classList.toggle('active', pinnedKeys.size > 0);
}
function populateDistricts(){
  const sel = document.getElementById('distSel');
  if(!sel) return;
  const set = new Set();
  for(const g of (P.grids || [])){
    if(curCity !== 'ALL' && g.city !== curCity) continue;
    const d = extractDistrict(g.loc);
    if(d) set.add(d);
  }
  const sorted = Array.from(set).sort((a,b) => a.localeCompare(b, 'zh-Hant'));
  sel.innerHTML = `<option value="ALL">全部行政區 (${sorted.length})</option>` +
    sorted.map(d => `<option value="${d}" ${d===curDist?'selected':''}>${d}</option>`).join('');
}
function setMode(m){
  curMode=m;
  document.getElementById('modeBubble').classList.toggle('active',m==='bubble');
  document.getElementById('modeHeat').classList.toggle('active',m==='heat');
  renderMap();
}
function getRange(){
  const s = document.getElementById('startYm').value || P.date_min;
  const e = document.getElementById('endYm').value || P.date_max;
  return s <= e ? [s, e] : [e, s];
}
function setRangePreset(months){
  const yms = P.yms || [];
  if(!yms.length) return;
  const end = yms[yms.length - 1];
  const start = months >= yms.length ? yms[0] : yms[Math.max(0, yms.length - months)];
  document.getElementById('startYm').value = start;
  document.getElementById('endYm').value = end;
  renderAll();
}
function getFilteredGrids(){
  const [s, e] = getRange();
  const out = [];
  for(const g of (P.grids || [])){
    if(curCity !== 'ALL' && g.city !== curCity) continue;
    const dist = extractDistrict(g.loc);
    if(curDist !== 'ALL' && dist !== curDist) continue;
    let a1=0, a2=0, deaths=0, injuries=0;
    for(const [ym, arr] of Object.entries(g.by_ym || {})){
      if(ym >= s && ym <= e){ a1 += arr[0]; a2 += arr[1]; deaths += arr[2]; injuries += arr[3]; }
    }
    if(a1 > 0 || a2 > 0) out.push({ city:g.city, dist, lat:g.lat, lon:g.lon, loc:g.loc, a1, a2, total:a1+a2, deaths, injuries });
  }
  return out;
}
function getFilteredA1(){
  const [s, e] = getRange();
  return (P.a1_points || []).filter(a => (curCity==='ALL' || a.city===curCity) && (curDist==='ALL' || extractDistrict(a.loc)===curDist) && a.ym >= s && a.ym <= e);
}
function renderKpis(){
  const [s, e] = getRange();
  let a1=0, a2=0, deaths=0, injuries=0;
  const cMap = (P.ym_city_counts || {})[curCity] || {};
  for(const [ym, arr] of Object.entries(cMap)){
    if(ym >= s && ym <= e){ a1 += arr[0]; a2 += arr[1]; deaths += arr[2]; injuries += arr[3]; }
  }
  const grids = getFilteredGrids();
  document.getElementById('kpiGrid').innerHTML = `
    <div class="kpi"><div class="lbl">事故總件數（去重）</div><div class="val">${fmt(a1+a2)}</div><div class="note">${s} ~ ${e}（${curCity==='ALL'?'北北基宜桃':curCity}）</div></div>
    <div class="kpi"><div class="lbl">A1 死亡事故件數</div><div class="val" style="color:#dc2626">${fmt(a1)}</div><div class="note">共 ${fmt(deaths)} 人死亡</div></div>
    <div class="kpi"><div class="lbl">A2 受傷事故件數</div><div class="val" style="color:#2563eb">${fmt(a2)}</div><div class="note">共 ${fmt(injuries)} 人受傷</div></div>
    <div class="kpi"><div class="lbl">地圖顯示聚合網格</div><div class="val">${fmt(grids.length)}</div><div class="note">約 100m 網格（依目前區間過濾）</div></div>`;
}
function svLink(lat, lon){ return `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${lat},${lon}`; }
function renderMap(){
  bubbleLayer.clearLayers();
  if(heatLayer){ map.removeLayer(heatLayer); heatLayer = null; }
  const showA1 = document.getElementById('chkA1').checked;
  const showA2 = document.getElementById('chkA2').checked;
  const gridsAll = getFilteredGrids();
  const grids = pinnedKeys.size ? gridsAll.filter(g => pinnedKeys.has(gridKey(g))) : gridsAll;
  const a1PtsAll = getFilteredA1();
  const a1Pts = pinnedKeys.size ? [] : a1PtsAll;
  const bounds = [];

  if(curMode === 'heat'){
    const hpts = [];
    if(showA2) grids.forEach(g => { if(g.a2>0){ hpts.push([g.lat, g.lon, Math.min(1, g.a2/25)]); bounds.push([g.lat,g.lon]); }});
    if(showA1) a1Pts.forEach(a => { hpts.push([a.lat, a.lon, 1.0]); bounds.push([a.lat,a.lon]); });
    heatLayer = L.heatLayer(hpts, { radius: 22, blur: 18, maxZoom: 15, gradient:{0.3:'#93c5fd',0.6:'#2563eb',1.0:'#dc2626'} }).addTo(map);
  } else {
    if(showA2){
      grids.forEach(g => {
        if(g.a2 <= 0) return;
        const r = Math.max(4, Math.min(22, 3.2 + Math.sqrt(g.a2) * 2.2));
        bounds.push([g.lat, g.lon]);
        L.circleMarker([g.lat, g.lon], { radius:r, color:'#fff', weight:0.8, fillColor:'#2563eb', fillOpacity:0.65 })
          .bindPopup(`<b>${g.loc}</b><br><span class="badge-a2">A2 受傷：${fmt(g.a2)} 件</span>｜<span class="badge-a1">A1 死亡：${fmt(g.a1)} 件</span><br>傷 ${fmt(g.injuries)} 人 / 亡 ${fmt(g.deaths)} 人<br><a href="${svLink(g.lat,g.lon)}" target="_blank" rel="noopener">🔍 開啟 Google Maps 街景</a>`)
          .addTo(bubbleLayer);
      });
    }
    if(showA1){
      a1Pts.forEach(a => {
        bounds.push([a.lat, a.lon]);
        L.circleMarker([a.lat, a.lon], { radius:6.5, color:'#fff', weight:1.5, fillColor:'#dc2626', fillOpacity:0.92 })
          .bindPopup(`<b style="color:#dc2626">【A1 死亡事故】</b><br>${a.loc}<br>日期：${a.date}<br>亡 ${a.deaths} / 傷 ${a.injuries}<br>肇因：${a.cause||'-'}<br><a href="${svLink(a.lat,a.lon)}" target="_blank" rel="noopener">🔍 開啟 Google Maps 街景</a>`)
          .addTo(bubbleLayer);
      });
    }
  }
  if(bounds.length) map.fitBounds(bounds, { padding:[24,24], maxZoom:13 });
}
function renderTop(){
  const list = getFilteredGrids().sort((a,b) => b.total - a.total || b.a1 - a.a1).slice(0, 20);
  document.getElementById('topList').innerHTML = list.map((it, idx) => {
    const k = gridKey(it);
    const chk = pinnedKeys.has(k) ? 'checked' : '';
    return `
    <div class="top-item" style="${chk?'border-color:var(--accent);':''}" onclick="flyTo(${it.lat},${it.lon},'${String(it.loc).replace(/'/g,"")}',${it.a1},${it.a2},${it.deaths},${it.injuries})">
      <div class="loc" style="display:flex;align-items:flex-start;gap:6px;">
        <input type="checkbox" ${chk} onclick="togglePin('${k}', event)" style="margin-top:3px;cursor:pointer;" title="勾選只顯示此路口" />
        <span>#${idx+1}　${it.loc}</span>
      </div>
      <div class="meta" style="padding-left:20px;">
        <span>總計 <b>${it.total}</b> 件</span>
        <span class="badge-a1">A1: ${it.a1}</span>
        <span class="badge-a2">A2: ${it.a2}</span>
        <a href="${svLink(it.lat,it.lon)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">街景 ↗</a>
      </div>
    </div>`;
  }).join('');
}
function flyTo(lat, lon, loc, a1, a2, deaths, injuries){
  map.setView([lat, lon], 16, { animate:true });
  L.popup().setLatLng([lat, lon])
    .setContent(`<b>${loc}</b><br><span class="badge-a1">A1：${a1} 件（亡 ${deaths}）</span>｜<span class="badge-a2">A2：${a2} 件（傷 ${injuries}）</span><br><a href="${svLink(lat,lon)}" target="_blank" rel="noopener">🔍 開啟 Google Maps 街景</a>`)
    .openOn(map);
}
function setTrendMode(m){
  curTrend = m;
  document.getElementById('trendMonthBtn').classList.toggle('active', m==='monthly');
  document.getElementById('trendYearBtn').classList.toggle('active', m==='yearly');
  renderTrend();
}
function renderTrend(){
  if(trendChart) trendChart.destroy();
  const [s, e] = getRange();
  const cMap = (P.ym_city_counts || {})[curCity] || {};
  const isM = curTrend === 'monthly';
  let labels = [], a1 = [], a2 = [];
  if(isM){
    labels = (P.yms || []).filter(ym => ym >= s && ym <= e);
    a1 = labels.map(ym => (cMap[ym]||[0,0])[0]);
    a2 = labels.map(ym => (cMap[ym]||[0,0])[1]);
  } else {
    const yAgg = {};
    for(const [ym, arr] of Object.entries(cMap)){
      if(ym < s || ym > e) continue;
      const yr = ym.slice(0,4);
      if(!yAgg[yr]) yAgg[yr] = [0,0];
      yAgg[yr][0] += arr[0]; yAgg[yr][1] += arr[1];
    }
    labels = Object.keys(yAgg).sort();
    a1 = labels.map(y => yAgg[y][0]);
    a2 = labels.map(y => yAgg[y][1]);
  }
  trendChart = new Chart(document.getElementById('trendChart'), {
    type:'bar',
    data:{ labels, datasets:[
      { label:'A2 受傷事故', yAxisID:'y', data:a2, backgroundColor:'#2563eb99', borderRadius:3 },
      { type:'line', label:'A1 死亡事故', yAxisID:'y1', data:a1, borderColor:'#dc2626', backgroundColor:'#dc2626', tension:0.25 }
    ]},
    options:{ responsive:true, maintainAspectRatio:false, interaction:{mode:'index',intersect:false},
      plugins:{ legend:{ labels:{ color:css('--text') } } },
      scales:{
        x:{ ticks:{ color:css('--muted') }, grid:{ color:css('--grid') } },
        y:{ position:'left', title:{ display:true, text:'A2 件數', color:'#2563eb' }, ticks:{ color:'#2563eb' }, grid:{ color:css('--grid') } },
        y1:{ position:'right', title:{ display:true, text:'A1 件數', color:'#dc2626' }, ticks:{ color:'#dc2626' }, grid:{ drawOnChartArea:false } }
      }
    }
  });
}
function renderHourly(){
  if(hourChart) hourChart.destroy();
  const [s, e] = getRange();
  const hMap = (P.ym_hourly || {})[curCity] || {};
  const a1 = Array(24).fill(0), a2 = Array(24).fill(0);
  for(const [ym, pair] of Object.entries(hMap)){
    if(ym < s || ym > e) continue;
    for(let h=0; h<24; h++){ a1[h] += pair[0][h]; a2[h] += pair[1][h]; }
  }
  const labels = Array.from({length:24},(_,i)=>String(i).padStart(2,'0')+':00');
  hourChart = new Chart(document.getElementById('hourChart'), {
    type:'bar',
    data:{ labels, datasets:[
      { label:'A2 受傷事故', yAxisID:'y', data:a2, backgroundColor:'#2563eb99', borderRadius:3 },
      { type:'line', label:'A1 死亡事故', yAxisID:'y1', data:a1, borderColor:'#dc2626', backgroundColor:'#dc2626', tension:0.25 }
    ]},
    options:{ responsive:true, maintainAspectRatio:false, interaction:{mode:'index',intersect:false},
      plugins:{ legend:{ labels:{ color:css('--text') } } },
      scales:{
        x:{ ticks:{ color:css('--muted') }, grid:{ color:css('--grid') } },
        y:{ position:'left', title:{ display:true, text:'A2 件數', color:'#2563eb' }, ticks:{ color:'#2563eb' }, grid:{ color:css('--grid') } },
        y1:{ position:'right', title:{ display:true, text:'A1 件數', color:'#dc2626' }, ticks:{ color:'#dc2626' }, grid:{ drawOnChartArea:false } }
      }
    }
  });
}
function initDateControls(){
  const yms = P.yms || [];
  const opts = yms.map(ym => `<option value="${ym}">${ym}</option>`).join('');
  document.getElementById('startYm').innerHTML = opts;
  document.getElementById('endYm').innerHTML = opts;
  if(yms.length){
    // Default to latest 3 months if > 12 months, else latest 1 year to keep map clean
    const startIdx = yms.length > 12 ? yms.length - 12 : Math.max(0, yms.length - 3);
    document.getElementById('startYm').value = yms[startIdx];
    document.getElementById('endYm').value = yms[yms.length - 1];
  }
}
function renderAll(){
  const [s, e] = getRange();
  document.getElementById('subTitle').textContent = `顯示區間：${s} ~ ${e}（完整資料：${P.date_min} ~ ${P.date_max}）｜內政部警政署 A1／A2 道路交通事故空間聚合分析`;
  const fb = document.getElementById('fallbackNote');
  if(fb && P.fallback_grids) fb.textContent = `已自動排除 ${P.fallback_grids} 個官方預設座標異常集中網格（地圖/排行不含，總數 KPI 仍保留）｜`;
  renderKpis(); renderMap(); renderTop(); renderTrend(); renderHourly();
}
initMap(); initDateControls(); populateDistricts(); renderAll();
</script>
</body>
</html>
"""


def main() -> int:
    src = Path("data/hotspots.json")
    if not src.exists():
        raise SystemExit("找不到 data/hotspots.json，請先執行 python parse_accidents.py")
    payload = src.read_text(encoding="utf-8")
    html = HTML_TEMPLATE.replace("__PAYLOAD__", payload)
    Path("data").mkdir(exist_ok=True)
    Path("docs").mkdir(exist_ok=True)
    Path("data/dashboard.html").write_text(html, encoding="utf-8")
    Path("docs/index.html").write_text(html, encoding="utf-8")
    print(f"[OK] data/dashboard.html & docs/index.html ({len(html)/1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
