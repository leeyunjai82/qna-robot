"""
서초유스센터 안내 로봇 파이보 - 통합 대시보드 서버
- /        : 안내(키오스크) 화면  -> 질문 선택 시 로봇이 답변 음성 재생
- /admin   : 관리 화면           -> Q/A 편집·저장, MP3 일괄 생성
- 데이터   : qa.json 한 곳에서 관리
- 음성     : 답변(A) 텍스트로 mp3/answer_{i}.mp3 생성, 오프라인 시 재생용

실행: python3 dashboard.py   (http://<robot-ip>:10001)
"""
import os
import json
import base64
import random
import hashlib
import threading

from fastapi import FastAPI, Response
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from pydantic import BaseModel

# ----------------------------------------------------------------------------
# 하드웨어(로봇)
# ----------------------------------------------------------------------------
from openpibo.device import Device
from openpibo.motion import Motion
from openpibo.audio import Audio
from openpibo.speech import Speech

device, motion, audio, speech = Device(), Motion(), Audio(), Speech()

# ----------------------------------------------------------------------------
# 경로 / 상태
# ----------------------------------------------------------------------------
BASE = os.path.dirname(os.path.abspath(__file__))
QA_FILE = os.path.join(BASE, "qa.json")
MP3_DIR = os.path.join(BASE, "mp3")
MANIFEST = os.path.join(MP3_DIR, "manifest.json")
os.makedirs(MP3_DIR, exist_ok=True)

# UI 폰트: 로봇에 기본 포함된 KDL.ttf(KoPub Dotum Light) 사용 → 추가 파일 불필요, 오프라인 OK
try:
    import openpibo_models
    FONT_PATH = openpibo_models.filepath("KDL.ttf")
except Exception as e:  # noqa: BLE001
    print("[warn] KDL.ttf 경로 확인 실패(폰트는 시스템 글꼴로 폴백):", e)
    FONT_PATH = None

VOLUME = 100
ACTIONS = ["clapping1", "clapping2", "speak_r1", "speak_r2",
           "speak_l1", "speak_l2", "hand1", "hand2", "hand3", "hand4"]
DEFAULT_QA = {"topic": "안내", "theme": "default", "items": []}

# 현재 발화 상태 (말하는 중 표시용)
STATE = {"speaking": False, "index": -1}
_lock = threading.Lock()

# 헤더/파비콘용 로고 (서초유스센터, base64 임베드)
LOGO_B64 = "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"
LOGO_BYTES = base64.b64decode(LOGO_B64)


# ----------------------------------------------------------------------------
# 데이터 입출력
# ----------------------------------------------------------------------------
def load_qa():
    try:
        with open(QA_FILE, encoding="utf-8") as f:
            d = json.load(f)
        d.setdefault("topic", "안내")
        d.setdefault("theme", "default")
        d.setdefault("items", [])
        return d
    except FileNotFoundError:
        return dict(DEFAULT_QA)


def save_qa(d):
    with open(QA_FILE, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def load_manifest():
    try:
        with open(MANIFEST, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {}


def save_manifest(m):
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)


def _hash(s):
    return hashlib.md5(s.encode("utf-8")).hexdigest()


def _mp3(i):
    return os.path.join(MP3_DIR, f"answer_{i}.mp3")


# ----------------------------------------------------------------------------
# MP3 일괄 생성 (변경된 답변만 / 오프라인 대비)
# ----------------------------------------------------------------------------
def generate_all():
    data = load_qa()
    items = data["items"]
    manifest = load_manifest()
    new_manifest = {}
    results = []

    for i, it in enumerate(items):
        a = (it.get("a") or "").strip()
        h = _hash(a)
        path = _mp3(i)
        new_manifest[str(i)] = h

        if not a:
            results.append({"index": i, "status": "empty"})
            new_manifest[str(i)] = None
            continue
        if os.path.exists(path) and manifest.get(str(i)) == h:
            results.append({"index": i, "status": "skip"})  # 변경 없음
            continue
        try:
            speech.tts(string=a, filename=path, voice="gtts", lang="ko")
            results.append({"index": i, "status": "ok"})
        except Exception as e:  # noqa: BLE001 (보통 인터넷 끊김)
            results.append({"index": i, "status": f"error: {e}"})
            new_manifest[str(i)] = None

    # 항목 수보다 큰 인덱스의 mp3 정리
    for fn in os.listdir(MP3_DIR):
        if fn.startswith("answer_") and fn.endswith(".mp3"):
            try:
                idx = int(fn[len("answer_"):-4])
            except ValueError:
                continue
            if idx >= len(items):
                try:
                    os.remove(os.path.join(MP3_DIR, fn))
                except OSError:
                    pass

    save_manifest(new_manifest)
    ok = sum(1 for r in results if r["status"] == "ok")
    skip = sum(1 for r in results if r["status"] == "skip")
    fail = sum(1 for r in results if r["status"] not in ("ok", "skip"))
    return {"total": len(items), "ok": ok, "skip": skip, "fail": fail,
            "results": results}


# ----------------------------------------------------------------------------
# 발화 (눈 + 모션 2개 + 음성) — 블로킹이므로 별도 스레드에서 실행
# ----------------------------------------------------------------------------
def _speak_blocking(index, filepath, text):
    try:
        if not os.path.exists(filepath) and text.strip():
            try:
                speech.tts(string=text, filename=filepath, voice="gtts", lang="ko")
            except Exception as e:  # noqa: BLE001
                print("[warn] live tts:", e)
        try:
            device.eye_on(random.randint(100, 255),
                          random.randint(100, 255),
                          random.randint(100, 255))
        except Exception as e:  # noqa: BLE001
            print("[warn] eye:", e)

        # 말하든 안 하든, 모션 2개가 끝나면 같은 스레드에서 바로 원래 자세(stop)로
        acts = random.sample(ACTIONS, 2)

        def run_motions():
            for a in acts:
                try:
                    motion.set_motion(a)
                except Exception as e:  # noqa: BLE001
                    print("[warn] motion:", e)
            try:
                motion.set_motion("stop")
            except Exception as e:  # noqa: BLE001
                print("[warn] stop:", e)

        mt = threading.Thread(target=run_motions, daemon=True)
        mt.start()

        if os.path.exists(filepath):
            try:
                audio.play(filepath, VOLUME, background=False)
            except Exception as e:  # noqa: BLE001
                print("[warn] play:", e)

        # 모션(+stop)까지 끝난 뒤 마무리 (끝나기 전 새 질문이 끼어들어 모션이 겹치는 것 방지)
        mt.join(timeout=20)
        try:
            device.eye_off()
        except Exception as e:  # noqa: BLE001
            print("[warn] eye_off:", e)
    finally:
        with _lock:
            STATE["speaking"] = False
            STATE["index"] = -1


# ----------------------------------------------------------------------------
# FastAPI
# ----------------------------------------------------------------------------
app = FastAPI()


class QAData(BaseModel):
    topic: str = "안내"
    theme: str = "default"
    items: list = []


class Vol(BaseModel):
    volume: int


class Idx(BaseModel):
    index: int


@app.get("/logo.png")
def logo():
    return Response(content=LOGO_BYTES, media_type="image/png")


@app.get("/fonts/ui")
def font():
    if FONT_PATH and os.path.exists(FONT_PATH):
        return FileResponse(FONT_PATH, media_type="font/ttf")
    return Response(status_code=404)


@app.get("/", response_class=HTMLResponse)
async def kiosk():
    return KIOSK_HTML


@app.get("/admin", response_class=HTMLResponse)
async def admin():
    return ADMIN_HTML


@app.get("/api/qa")
async def api_qa_get():
    d = load_qa()
    d["volume"] = VOLUME
    return d


@app.post("/api/qa")
async def api_qa_post(data: QAData):
    save_qa({"topic": data.topic, "theme": data.theme, "items": data.items})
    return {"ok": True}


@app.post("/api/volume")
async def api_volume(v: Vol):
    global VOLUME
    VOLUME = max(0, min(100, v.volume))
    return {"volume": VOLUME}


@app.get("/api/status")
async def api_status():
    with _lock:
        return dict(STATE)


@app.post("/api/answer")
async def api_answer(x: Idx):
    d = load_qa()
    items = d["items"]
    if x.index < 0 or x.index >= len(items):
        return JSONResponse({"error": "잘못된 인덱스"}, status_code=400)
    a = items[x.index].get("a", "")
    # 이미 말하는 중이면 무시 (중복 실행 방지)
    with _lock:
        if STATE["speaking"]:
            return {"answer": a, "busy": True}
        STATE["speaking"] = True
        STATE["index"] = x.index
    threading.Thread(target=_speak_blocking,
                     args=(x.index, _mp3(x.index), a), daemon=True).start()
    return {"answer": a, "busy": False}


# def(비동기X) → FastAPI가 워커 스레드에서 실행 → 생성 중 서버 안 멈춤
@app.post("/api/generate-mp3")
def api_generate():
    return generate_all()


# ----------------------------------------------------------------------------
# 안내(키오스크) 화면 — 서초유스센터 홈페이지 컨셉
# ----------------------------------------------------------------------------
KIOSK_HTML = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>서초유스센터 안내</title>
<link rel="icon" href="/logo.png" type="image/png">
<style>
@font-face{font-family:'PiboKR';src:url('/fonts/ui') format('truetype');font-weight:100 900;font-style:normal;font-display:swap;}
:root{
  --bg:#ffffff; --panel:#f5f6f9; --text:#20253a; --muted:#8a92a6;
  --border:#e7e9f1; --navy:#222a63; --blue:#2f7fd1; --pink:#e5408b;
  --grad:linear-gradient(90deg,#e5408b 0%,#7b59c4 50%,#2f7fd1 100%);
}
*{box-sizing:border-box;}
html,body{height:100%;}
body{margin:0;font-family:'PiboKR','Pretendard','Noto Sans CJK KR','Noto Sans KR','NanumGothic','Nanum Gothic','Malgun Gothic',sans-serif;background:var(--bg);color:var(--text);
  display:flex;flex-direction:column;line-height:1.6;-webkit-font-smoothing:antialiased;}

/* 헤더 */
.header{display:flex;align-items:center;gap:16px;padding:14px 26px;background:#fff;
  border-bottom:1px solid var(--border);box-shadow:0 2px 10px rgba(20,30,70,.04);
  flex-wrap:wrap;}
.header .logo{height:38px;width:auto;display:block;}
.header .sep{width:1px;height:26px;background:var(--border);}
.header .page-title{font-size:1.05rem;font-weight:700;color:var(--navy);}
.header .page-title small{color:var(--muted);font-weight:600;margin-left:4px;}
.header .controls{margin-left:auto;display:flex;align-items:center;gap:14px;}
.header .vol{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:.9rem;font-weight:600;}
.header .vol input[type=range]{width:120px;accent-color:var(--blue);}
.btn-fs{border:1px solid var(--border);background:#fff;color:var(--navy);
  padding:8px 11px;border-radius:10px;cursor:pointer;transition:.2s;
  display:inline-flex;align-items:center;justify-content:center;}
.btn-fs:hover{background:var(--panel);}
.btn-fs svg{display:block;}
.grad-line{height:3px;background:var(--grad);}

/* 본문 4:6 */
.container{flex:1;display:flex;min-height:0;}
.question-list{flex:0 0 30%;max-width:30%;background:var(--panel);
  border-right:1px solid var(--border);padding:26px 22px;overflow-y:auto;}
.content{flex:0 0 70%;max-width:70%;padding:34px 38px;overflow-y:auto;
  display:flex;flex-direction:column;}

.list-title{font-size:1.5rem;font-weight:800;color:var(--navy);margin:0 0 4px;}
.list-title .u{display:inline-block;height:4px;width:54px;background:var(--grad);
  border-radius:3px;margin-top:8px;}
.list-sub{color:var(--muted);font-size:.95rem;margin:6px 0 20px;}

.q-btn{display:flex;align-items:center;gap:14px;width:100%;text-align:left;
  padding:16px 18px;margin-bottom:12px;background:#fff;color:var(--text);
  border:1px solid var(--border);border-radius:16px;font-size:1.05rem;font-weight:600;
  cursor:pointer;transition:transform .18s,box-shadow .18s,border-color .18s;line-height:1.45;}
.q-btn:hover{transform:translateY(-2px);box-shadow:0 8px 20px rgba(20,30,70,.10);
  border-color:#cfd6ea;}
.q-btn .num{flex:0 0 34px;height:34px;border-radius:50%;display:flex;align-items:center;
  justify-content:center;color:#fff;font-weight:800;font-size:.85rem;}
.q-btn .num.c0{background:var(--navy);} .q-btn .num.c1{background:var(--blue);}
.q-btn .num.c2{background:var(--pink);}
.q-btn.selected{border-color:transparent;
  background:linear-gradient(#fff,#fff) padding-box,var(--grad) border-box;
  border:2px solid transparent;box-shadow:0 10px 24px rgba(47,127,209,.16);}
.q-btn:disabled{opacity:.45;cursor:not-allowed;transform:none;box-shadow:none;}

/* 답변 카드 */
.answer-card{position:relative;background:#fff;border:1px solid var(--border);
  border-radius:20px;padding:0;overflow:hidden;box-shadow:0 10px 30px rgba(20,30,70,.06);
  display:flex;flex-direction:column;flex:1;min-height:320px;}
.answer-card .top-bar{height:6px;background:var(--grad);}
.answer-card .body{padding:30px 34px;display:flex;flex-direction:column;gap:18px;flex:1;}
.q-label{display:inline-flex;align-items:center;gap:8px;align-self:flex-start;
  background:var(--panel);color:var(--navy);font-weight:700;font-size:1.05rem;
  padding:10px 16px;border-radius:12px;}
.q-label b{color:var(--pink);}
.a-text{font-size:1.5rem;font-weight:600;line-height:1.75;color:var(--text);}
.placeholder{margin:auto;text-align:center;color:var(--muted);}
.placeholder .big{font-size:1.4rem;font-weight:700;color:var(--navy);margin-bottom:8px;}

/* 말하는 중 표시 */
.speaking{display:none;align-items:center;gap:10px;align-self:flex-start;
  background:var(--grad);color:#fff;font-weight:800;font-size:1rem;
  padding:9px 18px;border-radius:999px;box-shadow:0 6px 16px rgba(229,64,139,.30);}
.speaking.on{display:inline-flex;}
.speaking .bars{display:inline-flex;gap:3px;align-items:flex-end;height:16px;}
.speaking .bars i{width:3px;background:#fff;border-radius:2px;animation:eq .9s infinite ease-in-out;}
.speaking .bars i:nth-child(1){animation-delay:0s;}
.speaking .bars i:nth-child(2){animation-delay:.15s;}
.speaking .bars i:nth-child(3){animation-delay:.3s;}
.speaking .bars i:nth-child(4){animation-delay:.45s;}
@keyframes eq{0%,100%{height:5px;}50%{height:16px;}}

/* 반응형 */
@media (max-width: 860px){
  .container{flex-direction:column;}
  .question-list{flex:none;max-width:100%;width:100%;max-height:42vh;
    border-right:none;border-bottom:1px solid var(--border);padding:18px 16px;}
  .content{flex:none;max-width:100%;width:100%;padding:18px 16px;}
  .header{padding:10px 16px;gap:10px;}
  .header .page-title{font-size:.95rem;}
  .header .vol input[type=range]{width:84px;}
  .a-text{font-size:1.25rem;}
  .answer-card{min-height:200px;}
}
</style>
</head>
<body>
<div class="header">
  <img class="logo" src="/logo.png" alt="서초유스센터" onerror="this.style.display='none'">
  <div class="sep"></div>
  <div class="page-title" id="topic">안내 <small>도우미</small></div>
  <div class="controls">
    <div class="vol">🔊 <span id="volume-label">100</span>
      <input type="range" id="volume-slider" min="0" max="100" value="100" oninput="updateVolume(this.value)">
    </div>
    <a class="btn-fs" href="/admin" title="관리" aria-label="관리" style="color:var(--navy);text-decoration:none"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/></svg></a>
    <button class="btn-fs" id="fullscreen_bt" title="전체화면" aria-label="전체화면"><span id="fullscreen_txt"></span></button>
  </div>
</div>
<div class="grad-line"></div>

<div class="container">
  <aside class="question-list">
    <h2 class="list-title">무엇이 궁금한가요?<br><span class="u"></span></h2>
    <div class="list-sub">궁금한 질문을 눌러보세요. 로봇이 답해드려요.</div>
    <div id="q-buttons"></div>
  </aside>

  <section class="content">
    <div class="answer-card">
      <div class="top-bar"></div>
      <div class="body" id="card-body">
        <div class="placeholder">
          <div class="big">👋 안녕하세요!</div>
          <div>왼쪽에서 궁금한 점을 선택하면<br>로봇이 음성으로 안내해 드려요.</div>
        </div>
      </div>
    </div>
  </section>
</div>

<script>
let ITEMS = [];
let speaking = false;
let pollTimer = null, failsafe = null;

async function load(){
  const d = await (await fetch("/api/qa")).json();
  const topic = d.topic || "안내";
  document.getElementById("topic").innerHTML = topic + ' <small>안내 도우미</small>';
  document.title = topic + " 안내";
  document.getElementById("volume-slider").value = d.volume ?? 100;
  document.getElementById("volume-label").textContent = d.volume ?? 100;
  ITEMS = d.items || [];
  const box = document.getElementById("q-buttons");
  box.innerHTML = "";
  ITEMS.forEach((it, i) => {
    const b = document.createElement("button");
    b.className = "q-btn";
    const num = document.createElement("span");
    num.className = "num c"+(i%3); num.textContent = (i+1);
    const txt = document.createElement("span"); txt.textContent = it.q;
    b.appendChild(num); b.appendChild(txt);
    b.onclick = () => sendQuestion(i, b);
    box.appendChild(b);
  });
}

// ── 전체화면 ──────────────────────────────────────────
let fullscreen = false;
const fullscreenBt  = document.getElementById('fullscreen_bt');
const fullscreenTxt = document.getElementById('fullscreen_txt');
const ICON_MAX = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3H5a2 2 0 0 0-2 2v3"/><path d="M21 8V5a2 2 0 0 0-2-2h-3"/><path d="M3 16v3a2 2 0 0 0 2 2h3"/><path d="M16 21h3a2 2 0 0 0 2-2v-3"/></svg>';
const ICON_MIN = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3v3a2 2 0 0 1-2 2H3"/><path d="M21 8h-3a2 2 0 0 1-2-2V3"/><path d="M3 16h3a2 2 0 0 1 2 2v3"/><path d="M16 21v-3a2 2 0 0 1 2-2h3"/></svg>';
const updateFullscreenIcon = () => {
  fullscreenTxt.innerHTML = fullscreen ? ICON_MIN : ICON_MAX;
  fullscreenBt.title = fullscreen ? '전체화면 종료' : '전체화면';
};
updateFullscreenIcon();
fullscreenBt.addEventListener('click', (e) => {
  e.preventDefault();
  const el = document.documentElement;
  if(!fullscreen){
    (el.requestFullscreen||el.webkitRequestFullscreen||el.msRequestFullscreen||function(){}).call(el);
  }else{
    (document.exitFullscreen||document.webkitExitFullscreen||document.msExitFullscreen||function(){}).call(document);
  }
});
const onFsChange = () => {
  fullscreen = !!(document.fullscreenElement || document.webkitFullscreenElement);
  updateFullscreenIcon();
};
document.addEventListener('fullscreenchange', onFsChange);
document.addEventListener('webkitfullscreenchange', onFsChange);

async function updateVolume(v){
  document.getElementById("volume-label").textContent = v;
  await fetch("/api/volume",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({volume:parseInt(v)})});
}

function setSpeaking(on){
  speaking = on;
  document.querySelectorAll(".q-btn").forEach(b => b.disabled = on);
  const badge = document.getElementById("speaking-badge");
  if(badge) badge.classList.toggle("on", on);
  if(!on) stopPolling();
}

function startPolling(){
  stopPolling();
  failsafe = setTimeout(() => setSpeaking(false), 120000); // 실패 대비 강제 해제
  const tick = async () => {
    try{
      const s = await (await fetch("/api/status")).json();
      if(!s.speaking){ setSpeaking(false); return; }
    }catch(e){}
    pollTimer = setTimeout(tick, 600);
  };
  pollTimer = setTimeout(tick, 800); // 백엔드가 상태 set 할 시간
}
function stopPolling(){
  if(pollTimer) clearTimeout(pollTimer);
  if(failsafe) clearTimeout(failsafe);
  pollTimer = failsafe = null;
}

async function sendQuestion(index, btn){
  if(speaking) return;
  document.querySelectorAll(".q-btn").forEach(el => el.classList.remove("selected"));
  btn.classList.add("selected");

  // 답변 카드 즉시 표시 + 말하는 중 배지
  const q = ITEMS[index].q, a = ITEMS[index].a;
  document.getElementById("card-body").innerHTML =
    '<div class="speaking on" id="speaking-badge">'+
      '<span class="bars"><i></i><i></i><i></i><i></i></span> 말하는 중...'+
    '</div>'+
    '<div class="q-label">Q. <span class="qt"></span></div>'+
    '<div class="a-text"></div>';
  document.querySelector(".q-label .qt").textContent = q;
  document.querySelector(".a-text").textContent = a;

  setSpeaking(true);
  startPolling();

  try{
    await fetch("/api/answer",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({index})});
  }catch(e){ setSpeaking(false); }
}

load();
</script>
</body>
</html>"""


# ----------------------------------------------------------------------------
# 관리 화면 — 동일 브랜드 톤
# ----------------------------------------------------------------------------
ADMIN_HTML = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Q/A 관리 · 서초유스센터</title>
<link rel="icon" href="/logo.png" type="image/png">
<style>
@font-face{font-family:'PiboKR';src:url('/fonts/ui') format('truetype');font-weight:100 900;font-style:normal;font-display:swap;}
:root{--text:#20253a;--muted:#8a92a6;--border:#e7e9f1;--navy:#222a63;--blue:#2f7fd1;
  --pink:#e5408b;--panel:#f5f6f9;--grad:linear-gradient(90deg,#e5408b,#7b59c4,#2f7fd1);}
*{box-sizing:border-box;}
body{font-family:'PiboKR','Pretendard','Noto Sans CJK KR','Noto Sans KR','NanumGothic','Nanum Gothic','Malgun Gothic',sans-serif;
  background:var(--panel);color:var(--text);margin:0;padding:0 0 80px;}
.header{position:sticky;top:0;z-index:10;background:#fff;border-bottom:1px solid var(--border);
  padding:12px 22px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;
  box-shadow:0 2px 8px rgba(20,30,70,.05);}
.header .logo{height:34px;}
.header .sep{width:1px;height:24px;background:var(--border);}
.header h1{font-size:1.05rem;margin:0;color:var(--navy);font-weight:800;}
.header input[type=text]{padding:9px 12px;border:1px solid var(--border);border-radius:10px;
  font-size:1rem;min-width:200px;}
.header .group{display:flex;align-items:center;gap:6px;color:var(--muted);font-weight:600;font-size:.9rem;}
.btn{border:none;border-radius:10px;padding:10px 15px;font-size:.92rem;font-weight:800;
  cursor:pointer;color:#fff;transition:.2s;}
.btn:hover{opacity:.92;}
.btn.save{background:var(--blue);} .btn.mp3{background:var(--pink);}
.btn.view{background:var(--navy);} .btn.add{background:var(--navy);}
.btn.small{padding:7px 10px;font-size:.82rem;background:#9aa2b5;}
.btn.del{background:#e0584f;}
.status{font-size:.9rem;color:var(--muted);margin-left:auto;font-weight:600;}
.grad-line{height:3px;background:var(--grad);}
.wrap{max-width:920px;margin:20px auto;padding:0 16px;}
.note{background:#fff;border:1px solid var(--border);border-left:4px solid var(--pink);
  color:#5b6275;border-radius:10px;padding:12px 14px;font-size:.9rem;margin-bottom:16px;line-height:1.6;}
.card{background:#fff;border:1px solid var(--border);border-radius:14px;padding:16px;
  margin-bottom:12px;box-shadow:0 1px 4px rgba(20,30,70,.04);}
.card .head{display:flex;align-items:center;gap:8px;margin-bottom:8px;}
.card .idx{font-weight:800;color:#fff;background:var(--navy);border-radius:50%;
  width:30px;height:30px;display:flex;align-items:center;justify-content:center;font-size:.85rem;}
.card label{display:block;font-size:.78rem;color:var(--muted);margin:8px 0 3px;font-weight:700;}
.card textarea{width:100%;border:1px solid var(--border);border-radius:10px;padding:10px;
  font-size:.98rem;font-family:inherit;resize:vertical;}
.card textarea.q{min-height:42px;} .card textarea.a{min-height:84px;}
.spacer{flex:1;}
.result{margin-top:10px;font-size:.9rem;}
.result .fail{color:#e0584f;font-weight:600;}
</style>
</head>
<body>
<div class="header">
  <img class="logo" src="/logo.png" alt="서초유스센터" onerror="this.style.display='none'">
  <div class="sep"></div>
  <h1>Q/A 관리</h1>
  <div class="group">주제 <input type="text" id="topic" placeholder="예: 서초유스센터"></div>
  <button class="btn save" onclick="save()">💾 저장</button>
  <button class="btn mp3" onclick="genMp3()">🎵 MP3 생성</button>
  <button class="btn view" onclick="location.href='/'">🖥️ 안내화면</button>
  <span class="status" id="status"></span>
</div>
<div class="grad-line"></div>

<div class="wrap">
  <div class="note">
    💡 답변(A)을 바꿨거나 항목을 추가·순서변경한 뒤에는 <b>저장 → MP3 생성</b> 순서로 눌러주세요.
    변경된 항목만 다시 만들어, 인터넷이 끊겨도 기존 음성은 그대로 유지됩니다.
  </div>
  <div id="list"></div>
  <button class="btn add" onclick="addItem()">＋ 항목 추가</button>
  <div class="result" id="result"></div>
</div>

<script>
let DATA = {topic:"안내", theme:"default", items:[]};
function setStatus(t){ document.getElementById("status").textContent = t; }

async function load(){
  const d = await (await fetch("/api/qa")).json();
  DATA = {topic:d.topic||"안내", theme:d.theme||"default", items:d.items||[]};
  document.getElementById("topic").value = DATA.topic;
  render();
}
function render(){
  const list = document.getElementById("list");
  list.innerHTML = "";
  DATA.items.forEach((it, i) => {
    const c = document.createElement("div");
    c.className = "card";
    c.innerHTML =
      '<div class="head"><span class="idx">'+(i+1)+'</span><div class="spacer"></div>'+
        '<button class="btn small" onclick="move('+i+',-1)">▲</button>'+
        '<button class="btn small" onclick="move('+i+',1)">▼</button>'+
        '<button class="btn small del" onclick="del('+i+')">삭제</button></div>'+
      '<label>질문 (Q)</label><textarea class="q" data-i="'+i+'" data-k="q"></textarea>'+
      '<label>답변 (A) — 이 텍스트로 음성이 만들어집니다</label>'+
      '<textarea class="a" data-i="'+i+'" data-k="a"></textarea>';
    list.appendChild(c);
    c.querySelector('textarea.q').value = it.q || "";
    c.querySelector('textarea.a').value = it.a || "";
  });
  list.querySelectorAll("textarea").forEach(t => {
    t.addEventListener("input", e => {
      DATA.items[+e.target.dataset.i][e.target.dataset.k] = e.target.value;
    });
  });
}
function addItem(){ DATA.items.push({q:"",a:""}); render(); window.scrollTo(0,document.body.scrollHeight); }
function del(i){ if(confirm("#"+(i+1)+" 항목을 삭제할까요?")){ DATA.items.splice(i,1); render(); } }
function move(i,dir){ const j=i+dir; if(j<0||j>=DATA.items.length)return;
  [DATA.items[i],DATA.items[j]]=[DATA.items[j],DATA.items[i]]; render(); }

async function save(){
  DATA.topic = document.getElementById("topic").value.trim() || "안내";
  setStatus("저장 중...");
  const r = await fetch("/api/qa",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(DATA)});
  setStatus(r.ok ? "✅ 저장됨 ("+DATA.items.length+"개)" : "❌ 저장 실패");
}
async function genMp3(){
  setStatus("MP3 생성 중... (인터넷 연결 필요, 잠시만요)");
  document.getElementById("result").innerHTML = "";
  try{
    const d = await (await fetch("/api/generate-mp3",{method:"POST"})).json();
    setStatus("🎵 완료: 생성 "+d.ok+" / 건너뜀 "+d.skip+" / 실패 "+d.fail+" (총 "+d.total+")");
    let html = "";
    d.results.filter(x=>x.status!=="ok"&&x.status!=="skip").forEach(x=>{
      html += '<div class="fail">#'+(x.index+1)+' — '+x.status+'</div>'; });
    document.getElementById("result").innerHTML = html;
  }catch(e){ setStatus("❌ MP3 생성 오류: "+e); }
}
load();
</script>
</body>
</html>"""


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=10001, access_log=False)