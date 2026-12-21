// RWC2027 出場国の選手が所属するクラブを3D地球儀に描くクライアントコード。
// データは globe.astro が <script id="globe-data"> に埋め込む。
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { feature } from "topojson-client";
// @ts-ignore 型定義なし
import worldData from "world-atlas/countries-110m.json";

type Player = [string, string, string, number | null]; // [clubId, name, position, caps]
interface NationData {
  slug: string; name: string; lat: number; lng: number;
  total: number; mapped: number; other: number;
  byLeague: Record<string, number>; players: Player[];
}
interface ClubData { id: string; name: string; league: string; lat: number; lng: number }
interface GlobeData {
  nations: NationData[]; clubs: ClubData[];
  leagues: Record<string, { label: string; color: string }>;
}

const data: GlobeData = JSON.parse(document.getElementById("globe-data")!.textContent!);
const root = document.getElementById("globe-root") as HTMLElement;
const stage = document.getElementById("globe-stage") as HTMLElement;
const tip = document.getElementById("globe-tip") as HTMLElement;
const nationBox = document.getElementById("globe-nations") as HTMLElement;
const infoBox = document.getElementById("globe-info") as HTMLElement;
const esc = (s: string) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));

// ---- 集計 ----
const clubIndex = new Map(data.clubs.map((c, i) => [c.id, i]));
const counts: number[][] = data.nations.map((n) => {
  const row = new Array(data.clubs.length).fill(0);
  for (const p of n.players) { const ci = clubIndex.get(p[0]); if (ci !== undefined) row[ci]++; }
  return row;
});
const totalByClub = data.clubs.map((_, ci) => counts.reduce((s, r) => s + r[ci], 0));

// ---- 座標 ----
const R = 1;
function ll(lat: number, lng: number, r = R): THREE.Vector3 {
  const phi = ((90 - lat) * Math.PI) / 180, theta = ((lng + 180) * Math.PI) / 180;
  return new THREE.Vector3(-r * Math.sin(phi) * Math.cos(theta), r * Math.cos(phi), r * Math.sin(phi) * Math.sin(theta));
}

// ---- シーン ----
let renderer: THREE.WebGLRenderer;
try {
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
} catch {
  stage.innerHTML = '<p style="color:#cbd5e1;padding:2rem;text-align:center">この端末では3D表示を開始できませんでした。下の表で分布を確認できます。</p>';
  throw new Error("webgl unavailable");
}
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
stage.appendChild(renderer.domElement);
renderer.domElement.style.touchAction = "none";
renderer.domElement.style.display = "block";

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 50);
camera.position.copy(ll(25, 135, 3.4)); // 初期は日本が正面
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true; controls.dampingFactor = 0.08;
controls.enablePan = false; controls.minDistance = 1.35; controls.maxDistance = 5;
controls.rotateSpeed = 0.55; controls.zoomSpeed = 0.7;
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
controls.autoRotate = !reduceMotion; controls.autoRotateSpeed = 0.5;

const globe = new THREE.Group(); scene.add(globe);
globe.add(new THREE.Mesh(new THREE.SphereGeometry(R * 0.998, 64, 48), new THREE.MeshBasicMaterial({ color: 0x0a1324 })));
// 大気のにじみ
globe.add(new THREE.Mesh(
  new THREE.SphereGeometry(R * 1.14, 64, 48),
  new THREE.ShaderMaterial({
    side: THREE.BackSide, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    vertexShader: "varying vec3 vN; void main(){ vN = normalize(normalMatrix*normal); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: "varying vec3 vN; void main(){ float i = pow(0.62 - dot(vN, vec3(0.0,0.0,1.0)), 3.0); gl_FragColor = vec4(0.28,0.5,0.95,1.0) * i * 0.9; }",
  }),
));

// ---- 陸地のドット ----
const PARTICIPANTS = new Set([
  "Argentina", "Australia", "Canada", "Chile", "United Kingdom", "Fiji", "France", "Georgia", "Ireland", "Italy", "Japan",
  "New Zealand", "Portugal", "Romania", "South Africa", "Spain", "Uruguay", "United States of America", "Zimbabwe",
  "Samoa", "Tonga",
]);
function raster(features: any[], W: number, H: number): Uint8ClampedArray {
  const c = document.createElement("canvas"); c.width = W; c.height = H;
  const g = c.getContext("2d", { willReadFrequently: true })!;
  g.fillStyle = "#fff";
  for (const f of features) {
    const geom = f.geometry; if (!geom) continue;
    const polys = geom.type === "Polygon" ? [geom.coordinates] : geom.type === "MultiPolygon" ? geom.coordinates : [];
    g.beginPath();
    for (const poly of polys) for (const ring of poly) {
      ring.forEach(([lon, lat]: number[], i: number) => {
        const x = ((lon + 180) / 360) * W, y = ((90 - lat) / 180) * H;
        if (i) g.lineTo(x, y); else g.moveTo(x, y);
      });
      g.closePath();
    }
    g.fill("evenodd");
  }
  return g.getImageData(0, 0, W, H).data;
}
{
  const fc: any = feature(worldData as any, (worldData as any).objects.countries);
  const W = 1440, H = 720;
  const all = raster(fc.features, W, H);
  const part = raster(fc.features.filter((f: any) => PARTICIPANTS.has(f.properties?.name)), W, H);
  const S = 1.25, pts: { p: THREE.Vector3; hot: boolean }[] = [];
  for (let lat = -78; lat <= 84; lat += S) {
    const n = Math.max(1, Math.round((360 * Math.cos((lat * Math.PI) / 180)) / S));
    for (let j = 0; j < n; j++) {
      const lng = -180 + (360 * (j + 0.5)) / n;
      const x = Math.min(W - 1, Math.floor(((lng + 180) / 360) * W)), y = Math.min(H - 1, Math.floor(((90 - lat) / 180) * H));
      const k = (y * W + x) * 4 + 3;
      if (all[k] > 127) pts.push({ p: ll(lat, lng, R * 1.001), hot: part[k] > 127 });
    }
  }
  const geo = new THREE.CircleGeometry(S * 0.0087 * 0.5 * 1.7, 6);
  const mat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide });
  const dots = new THREE.InstancedMesh(geo, mat, pts.length);
  const dummy = new THREE.Object3D(), col = new THREE.Color();
  pts.forEach((o, i) => {
    dummy.position.copy(o.p); dummy.lookAt(o.p.clone().multiplyScalar(2)); dummy.updateMatrix();
    dots.setMatrixAt(i, dummy.matrix);
    dots.setColorAt(i, col.set(o.hot ? "#e0a93a" : "#31456e"));
  });
  globe.add(dots);
}

// ---- クラブの柱 ----
interface Col { mesh: THREE.Mesh; idx: number; target: number; cur: number; top: THREE.Object3D }
const cols: Col[] = [];
const colGeo = new THREE.CylinderGeometry(0.0125, 0.0125, 1, 8); colGeo.translate(0, 0.5, 0);
const hitGeo = new THREE.SphereGeometry(0.04, 8, 6);
const UP = new THREE.Vector3(0, 1, 0);
data.clubs.forEach((c, i) => {
  const color = new THREE.Color(data.leagues[c.league]?.color ?? "#ffffff");
  const mesh = new THREE.Mesh(colGeo, new THREE.MeshBasicMaterial({ color }));
  const base = ll(c.lat, c.lng, R * 1.002);
  mesh.position.copy(base);
  mesh.quaternion.setFromUnitVectors(UP, base.clone().normalize());
  mesh.scale.set(1, 0.0001, 1); mesh.visible = false;
  const hit = new THREE.Mesh(hitGeo, new THREE.MeshBasicMaterial({ visible: false }));
  hit.userData = { kind: "club", idx: i }; mesh.add(hit);
  const top = new THREE.Object3D(); mesh.add(top); // 柱の先端（ラベル位置）。scale.yで伸びるので y=1
  top.position.set(0, 1, 0);
  globe.add(mesh);
  cols.push({ mesh, idx: i, target: 0, cur: 0, top });
});
const heightOf = (n: number) => (n <= 0 ? 0 : 0.03 + 0.045 * Math.sqrt(n));

// ---- 国マーカー ----
const markers: THREE.Mesh[] = [];
data.nations.forEach((n, i) => {
  const m = new THREE.Mesh(new THREE.SphereGeometry(0.014, 12, 8), new THREE.MeshBasicMaterial({ color: 0xfff3c4 }));
  m.position.copy(ll(n.lat, n.lng, R * 1.006));
  const hit = new THREE.Mesh(hitGeo, new THREE.MeshBasicMaterial({ visible: false }));
  hit.userData = { kind: "nation", idx: i }; m.add(hit);
  globe.add(m); markers.push(m);
});

// ---- 弧 ----
interface Pulse { curve: THREE.QuadraticBezierCurve3; mesh: THREE.Mesh; t: number; v: number }
let arcGroup = new THREE.Group(); globe.add(arcGroup);
let pulses: Pulse[] = [];
function clearArcs() {
  arcGroup.traverse((o: any) => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); });
  globe.remove(arcGroup); arcGroup = new THREE.Group(); globe.add(arcGroup); pulses = [];
}
function buildArcs(ni: number) {
  clearArcs();
  const n = data.nations[ni];
  const a = ll(n.lat, n.lng, R * 1.006);
  counts[ni].forEach((cnt, ci) => {
    if (!cnt) return;
    const c = data.clubs[ci];
    const b = ll(c.lat, c.lng, R * 1.004);
    const ang = a.angleTo(b);
    const mid = a.clone().add(b).multiplyScalar(0.5);
    if (mid.lengthSq() < 1e-6) mid.copy(a);
    mid.normalize().multiplyScalar(R * (1.04 + 0.42 * (ang / Math.PI) + (ang < 0.02 ? 0.12 : 0)));
    const curve = new THREE.QuadraticBezierCurve3(a, mid, b);
    const w = 0.0016 + 0.0009 * Math.min(cnt, 6);
    arcGroup.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 56, w, 4, false), new THREE.MeshBasicMaterial({ color: 0xfbbf24, transparent: true, opacity: 0.5 })));
    const pm = new THREE.Mesh(new THREE.SphereGeometry(0.011, 8, 6), new THREE.MeshBasicMaterial({ color: 0xffffff }));
    arcGroup.add(pm);
    pulses.push({ curve, mesh: pm, t: Math.random(), v: 0.18 + 0.12 / (0.4 + ang) * 0.3 });
  });
}

// ---- 状態とUI ----
let selNation = -1, selClub = -1, hoverClub = -1, hoverNation = -1;
let flyTo: THREE.Vector3 | null = null;
let flyDist = 2.6;

function applyTargets() {
  cols.forEach((c) => {
    const n = selNation < 0 ? totalByClub[c.idx] : counts[selNation][c.idx];
    c.target = heightOf(n);
    if (n > 0) c.mesh.visible = true;
  });
  markers.forEach((m, i) => {
    const on = i === selNation;
    m.scale.setScalar(on ? 1.9 : 1);
    (m.material as THREE.MeshBasicMaterial).color.set(on ? 0xffffff : 0xfff3c4);
    m.visible = selNation < 0 || on;
  });
}
function leagueBar(by: Record<string, number>, total: number) {
  const parts = Object.entries(by).filter(([k, v]) => data.leagues[k] && v > 0).sort((a, b) => b[1] - a[1]);
  if (!parts.length) return "";
  const bar = parts.map(([k, v]) => `<span style="flex:${v};background:${data.leagues[k].color}" title="${esc(data.leagues[k].label)} ${v}人"></span>`).join("");
  const lg = parts.map(([k, v]) => `<li><i style="background:${data.leagues[k].color}"></i>${esc(data.leagues[k].label)} <b>${v}</b></li>`).join("");
  return `<div class="g-bar">${bar}</div><ul class="g-lg">${lg}</ul>`;
}
function renderInfo() {
  const cf = hoverClub >= 0 ? hoverClub : selClub;
  let html = "";
  if (selNation < 0) {
    const mapped = data.nations.reduce((s, n) => s + n.mapped, 0), tot = data.nations.reduce((s, n) => s + n.total, 0);
    const lg: Record<string, number> = {};
    data.nations.forEach((n) => Object.entries(n.byLeague).forEach(([k, v]) => (lg[k] = (lg[k] || 0) + v)));
    html += `<p class="g-lead">24か国の選手データ <b>${tot}</b>人のうち、主要リーグ所属の <b>${mapped}</b>人を地図にしました。柱の高さはそのクラブにいる選手の数です。国名を選ぶと、その国の選手が所属するクラブへ弧が伸びます。</p>${leagueBar(lg, mapped)}`;
    const top = data.clubs.map((c, i) => ({ c, i, n: totalByClub[i] })).filter((x) => x.n > 0).sort((a, b) => b.n - a.n).slice(0, 8);
    html += `<h3>選手が多いクラブ</h3><ol class="g-list">${top.map((x) => `<li><button data-club="${x.i}"><span>${esc(x.c.name)}</span><b>${x.n}</b></button></li>`).join("")}</ol>`;
  } else {
    const n = data.nations[selNation];
    html += `<h3 class="g-h">${esc(n.name)}</h3><p class="g-lead">選手データ <b>${n.total}</b>人／地図に載せた主要リーグ所属 <b>${n.mapped}</b>人／その他（国内リーグ・他リーグなど） <b>${n.other}</b>人</p>${leagueBar(n.byLeague, n.mapped)}`;
    const list = data.clubs.map((c, i) => ({ c, i, n: counts[selNation][i] })).filter((x) => x.n > 0).sort((a, b) => b.n - a.n);
    html += `<h3>所属クラブ（${list.length}）</h3><ol class="g-list">${list.slice(0, 14).map((x) => `<li><button data-club="${x.i}"><span><i style="background:${data.leagues[x.c.league].color}"></i>${esc(x.c.name)}</span><b>${x.n}</b></button></li>`).join("")}</ol>${list.length > 14 ? `<p class="g-note">ほか${list.length - 14}クラブ</p>` : ""}`;
    html += `<p><a class="g-link" href="/national-teams/${n.slug}">${esc(n.name)}のページへ</a></p>`;
  }
  if (cf >= 0) {
    const c = data.clubs[cf];
    let ps: { n: string; pos: string; caps: number | null; nat: string }[] = [];
    data.nations.forEach((n, ni) => {
      if (selNation >= 0 && ni !== selNation) return;
      n.players.forEach((p) => { if (p[0] === c.id) ps.push({ n: p[1], pos: p[2], caps: p[3], nat: n.name.replace(/代表$/, "") }); });
    });
    ps.sort((a, b) => (b.caps ?? 0) - (a.caps ?? 0));
    html = `<div class="g-club"><h3><i style="background:${data.leagues[c.league].color}"></i>${esc(c.name)}<small>${esc(data.leagues[c.league].label)}</small></h3><ul>${ps.map((p) => `<li><span>${esc(p.n)}</span><em>${selNation < 0 ? esc(p.nat) + "・" : ""}${esc(p.pos)}${p.caps != null ? "・" + p.caps + "キャップ" : ""}</em></li>`).join("")}</ul></div>` + html;
  }
  infoBox.innerHTML = html;
}
function renderChips() {
  nationBox.innerHTML =
    `<button data-nation="-1" class="${selNation < 0 ? "on" : ""}">全体</button>` +
    data.nations.map((n, i) => `<button data-nation="${i}" class="${i === selNation ? "on" : ""}">${esc(n.name.replace(/代表$/, ""))}</button>`).join("");
}
function setNation(i: number) {
  selNation = i; selClub = -1; hoverClub = -1;
  if (i >= 0) {
    buildArcs(i);
    const n = data.nations[i];
    // クラブ重心と首都の中間へ視点を寄せる
    const v = ll(n.lat, n.lng).clone();
    let w = 0; const acc = new THREE.Vector3();
    counts[i].forEach((cnt, ci) => { if (cnt) { acc.add(ll(data.clubs[ci].lat, data.clubs[ci].lng).multiplyScalar(cnt)); w += cnt; } });
    if (w) v.add(acc.multiplyScalar(1 / w)).normalize();
    // 所属クラブが近くに固まる国は寄り、世界中に散らばる国は引いて見る
    let spread = 0; counts[i].forEach((cnt, ci) => { if (cnt) spread = Math.max(spread, v.angleTo(ll(data.clubs[ci].lat, data.clubs[ci].lng))); });
    flyDist = Math.min(2.9, Math.max(1.9, 1.7 + spread * 1.3));
    flyTo = v; controls.autoRotate = false;
  } else { clearArcs(); controls.autoRotate = !reduceMotion; flyTo = null; }
  applyTargets(); renderChips(); renderInfo();
}
function setClub(ci: number) {
  selClub = ci; renderInfo();
  if (ci >= 0) { flyTo = ll(data.clubs[ci].lat, data.clubs[ci].lng).normalize(); flyDist = 1.9; controls.autoRotate = false; }
}
nationBox.addEventListener("click", (e) => { const b = (e.target as HTMLElement).closest("button[data-nation]") as HTMLElement | null; if (b) setNation(parseInt(b.dataset.nation!, 10)); });
infoBox.addEventListener("click", (e) => { const b = (e.target as HTMLElement).closest("button[data-club]") as HTMLElement | null; if (b) setClub(parseInt(b.dataset.club!, 10)); });

// ---- ピッキング ----
const ray = new THREE.Raycaster(); const ptr = new THREE.Vector2();
function pick(ev: PointerEvent) {
  const r = renderer.domElement.getBoundingClientRect();
  ptr.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ptr, camera);
  const targets: THREE.Object3D[] = [];
  cols.forEach((c) => { if (c.mesh.visible && c.cur > 0.005) targets.push(c.mesh.children[0]); });
  markers.forEach((m) => { if (m.visible) targets.push(m.children[0]); });
  const hits = ray.intersectObjects(targets, false);
  // 地球の裏側は除外
  for (const h of hits) {
    const wp = h.object.getWorldPosition(new THREE.Vector3());
    if (wp.normalize().dot(camera.position.clone().normalize()) > 0.12) return h.object.userData as { kind: string; idx: number };
  }
  return null;
}
let downX = 0, downY = 0, downT = 0;
renderer.domElement.addEventListener("pointerdown", (e) => { downX = e.clientX; downY = e.clientY; downT = performance.now(); flyTo = null; });
renderer.domElement.addEventListener("pointerup", (e) => {
  if (Math.hypot(e.clientX - downX, e.clientY - downY) > 6 || performance.now() - downT > 600) return;
  const h = pick(e);
  if (!h) { if (selClub >= 0) { selClub = -1; renderInfo(); } return; }
  if (h.kind === "club") { selClub = h.idx; renderInfo(); } else setNation(h.idx);
});
renderer.domElement.addEventListener("pointermove", (e) => {
  if (e.pointerType === "touch" || e.buttons) return;
  const h = pick(e);
  const hc = h && h.kind === "club" ? h.idx : -1, hn = h && h.kind === "nation" ? h.idx : -1;
  renderer.domElement.style.cursor = h ? "pointer" : "grab";
  if (hc !== hoverClub || hn !== hoverNation) { hoverClub = hc; hoverNation = hn; renderInfo(); }
});
renderer.domElement.addEventListener("pointerleave", () => { if (hoverClub >= 0 || hoverNation >= 0) { hoverClub = -1; hoverNation = -1; renderInfo(); } });

// ---- ループ ----
function resize() {
  const w = stage.clientWidth, h = stage.clientHeight;
  renderer.setSize(w, h, false); renderer.domElement.style.width = w + "px"; renderer.domElement.style.height = h + "px";
  camera.aspect = w / h;
  // 縦長の画面でも地球が横に切れないよう、横方向の画角を一定に保つ
  camera.fov = w >= h ? 38 : (2 * Math.atan(Math.tan((19 * Math.PI) / 180) / (w / h)) * 180) / Math.PI;
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(stage); resize();

const tmp = new THREE.Vector3();
let visible = true;
new IntersectionObserver((es) => { visible = es[0].isIntersecting; }, { threshold: 0 }).observe(stage);
let last = performance.now();
function frame(now: number) {
  requestAnimationFrame(frame);
  if (!visible || document.hidden) { last = now; return; }
  const dt = Math.min(0.05, (now - last) / 1000); last = now;
  if (flyTo) {
    const d = camera.position.length(), dir = camera.position.clone().normalize();
    dir.lerp(flyTo, 1 - Math.pow(0.0015, dt)).normalize();
    const arrived = dir.dot(flyTo) > 0.9995;
    camera.position.copy(dir.multiplyScalar(d + (flyDist - d) * Math.min(1, dt * 4)));
    if (arrived) flyTo = null;
  }
  controls.update();
  for (const c of cols) {
    c.cur += (c.target - c.cur) * Math.min(1, dt * 7);
    if (c.target === 0 && c.cur < 0.002) { c.mesh.visible = false; c.cur = 0; }
    c.mesh.scale.y = Math.max(0.0001, c.cur);
    const hot = c.idx === (hoverClub >= 0 ? hoverClub : selClub);
    c.mesh.scale.x = c.mesh.scale.z = hot ? 1.7 : 1;
  }
  for (const p of pulses) { p.t = (p.t + dt * p.v) % 1; p.mesh.position.copy(p.curve.getPoint(p.t)); }
  // ラベル
  const fc = hoverClub >= 0 ? hoverClub : selClub;
  if (fc >= 0 && cols[fc].mesh.visible) {
    cols[fc].top.getWorldPosition(tmp);
    const facing = tmp.clone().normalize().dot(camera.position.clone().normalize()) > 0.1;
    tmp.project(camera);
    const x = (tmp.x * 0.5 + 0.5) * stage.clientWidth, y = (-tmp.y * 0.5 + 0.5) * stage.clientHeight;
    const nSel = selNation < 0 ? totalByClub[fc] : counts[selNation][fc];
    tip.textContent = `${data.clubs[fc].name}　${nSel}人`;
    tip.style.transform = `translate(${x}px, ${y}px) translate(-50%, -140%)`;
    tip.style.opacity = facing ? "1" : "0";
  } else tip.style.opacity = "0";
  renderer.render(scene, camera);
}

// 凡例
const lgEl = document.getElementById("globe-legend");
if (lgEl) lgEl.innerHTML = Object.values(data.leagues).map((l) => `<li><i style="background:${l.color}"></i>${esc(l.label)}</li>`).join("");

applyTargets(); renderChips(); renderInfo();
root.dataset.ready = "1";
requestAnimationFrame(frame);
