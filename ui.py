# -*- coding: utf-8 -*-
"""مظهر التطبيق: شاشة الدخول المتحركة + ثيم عام بألوان شركة إجادة (تيل غامق + ذهبي)."""
import base64
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def logo_b64():
    try:
        with open(os.path.join(HERE, "logo.png"), "rb") as fh:
            return base64.b64encode(fh.read()).decode("ascii")
    except OSError:
        return ""


STAR = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>"
        "<g fill='none' stroke='%23d4af37' stroke-width='.8'><rect x='20' y='20' width='60' height='60'/>"
        "<rect x='20' y='20' width='60' height='60' transform='rotate(45 50 50)'/>"
        "<circle cx='50' cy='50' r='34'/><circle cx='50' cy='50' r='22'/>"
        "<circle cx='50' cy='50' r='9'/></g></svg>")

# ----------------------------------------------------------------- الثيمات (10 + الأصلي)
def _rgb(h):
    h = h.lstrip("#")
    return "%d,%d,%d" % (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _dark(label, emoji, a, b, c1, c2, txt, mut, on):
    ar = _rgb(a)
    v = {
        "a": a, "b": b,
        "bg0": "radial-gradient(circle at 12%% 100%%,rgba(%s,.22),transparent 50%%),radial-gradient(circle at 85%% 0,%s,%s 62%%)" % (ar, c2, c1),
        "bgA": "rgba(%s,.16)" % ar, "txt": txt, "mut": mut, "card": "rgba(255,255,255,.05)",
        "line": "rgba(255,255,255,.07)", "line2": "rgba(%s,.28)" % ar,
        "pn": "linear-gradient(160deg,rgba(255,255,255,.07),rgba(0,0,0,.45))", "pn2": "linear-gradient(160deg,var(--bgA),rgba(0,0,0,.4))",
        "sub": "rgba(255,255,255,.05)", "inp": "rgba(0,0,0,.45)", "thbg": c1, "topbg": "rgba(%s,.6)" % _rgb(c1),
        "pgbg": "rgba(0,0,0,.3)", "on": on, "kct": "#fff"}
    return {"label": label, "emoji": emoji, "light": False, "v": v, "base": c1, "s1": c1, "s2": c2, "sa": a, "sb": b}


def _light(label, emoji, a, b, bg1, bg2, txt, mut, on):
    ar = _rgb(a)
    v = {
        "a": a, "b": b, "bg0": "linear-gradient(135deg,%s 0%%,%s 100%%)" % (bg1, bg2),
        "bgA": "rgba(%s,.12)" % ar, "txt": txt, "mut": mut, "card": "rgba(%s,.08)" % ar,
        "line": "rgba(0,0,0,.08)", "line2": "rgba(0,0,0,.14)",
        "pn": "linear-gradient(160deg,#fff,%s)" % bg1, "pn2": "linear-gradient(160deg,var(--bgA),rgba(255,255,255,.85))",
        "sub": "rgba(%s,.07)" % ar, "inp": "#fff", "thbg": bg2, "topbg": "rgba(255,255,255,.8)",
        "pgbg": "rgba(255,255,255,.55)", "on": on, "kct": "#fff"}
    return {"label": label, "emoji": emoji, "light": True, "v": v, "base": bg1, "s1": "#0b1220", "s2": "#1e293b", "sa": a, "sb": b}


THEMES = {
    "default": {"label": "الأصلي (إجادة)", "emoji": "🏛️", "light": False, "v": None, "base": "#060608",
                "s1": "#03141a", "s2": "#0e6e6e", "sa": "#d4af37", "sb": "#2dd4bf"},
    "gold": _dark("ذهبي ملكي", "👑", "#d4af37", "#f5e08a", "#0d0b05", "#2a2108", "#f3ecd4", "#a39a7c", "#1a1405"),
    "emerald": _dark("زمردي", "🌿", "#10b981", "#6ee7b7", "#03140f", "#064e3b", "#e6f7f1", "#8fb5a8", "#03211a"),
    "ocean": _dark("محيط", "🌊", "#38bdf8", "#7dd3fc", "#04111f", "#0c4a6e", "#e6f3fb", "#8fb0c7", "#04202d"),
    "sunset": _dark("غروب", "🌅", "#fb923c", "#fcd34d", "#180806", "#7c2d12", "#fdf0e6", "#c4a08a", "#2a1203"),
    "purple": _dark("بنفسجي ملكي", "🔮", "#a78bfa", "#f0abfc", "#0a0618", "#3b1f8f", "#efeaff", "#a79fc9", "#150a3a"),
    "ruby": _dark("ياقوتي", "💎", "#f43f5e", "#fda4af", "#12040a", "#7f1d3a", "#fdeaee", "#c79aa4", "#2a0610"),
    "graphite": _dark("جرافيت", "🌑", "#94a3b8", "#e2e8f0", "#0b0d12", "#252b38", "#e8ecf2", "#94a0b2", "#0b0d12"),
    "clean": _light("نهاري نقي", "☀️", "#2563eb", "#1d4ed8", "#ffffff", "#dbeafe", "#0f172a", "#64748b", "#ffffff"),
    "mint": _light("نعناع فاتح", "🍃", "#059669", "#047857", "#ffffff", "#d1fae5", "#0b3b2e", "#5b7f73", "#ffffff"),
    "sand": _light("رمال دافئة", "🏜️", "#b45309", "#92400e", "#fffbeb", "#fde68a", "#3b2a0a", "#8a7344", "#ffffff"),
}


def theme_ok(name):
    return isinstance(name, str) and name in THEMES


def dash_theme_css(name):
    """CSS بيتحقن جوه اللوحة لتغيير ألوان كل صفحاتها (الأصلي = من غير تغيير)."""
    t = THEMES.get(name)
    if not t or not t["v"]:
        return ""
    v = t["v"]
    vars_ = ";".join("--%s:%s" % (k, val) for k, val in v.items())
    sel_all = "html[data-theme] #app.screen.on,html[data-theme] #an,html[data-theme] #banks,html[data-theme] #anpick"
    return ("html[data-theme]{%s}%s{%s}"
            "html[data-theme] #an,html[data-theme] #banks,html[data-theme] #anpick{background:%s;color:%s}"
            "html[data-theme] #app.screen.on{color:%s}html[data-theme] body{background:%s}"
            % (vars_, sel_all, vars_, v["bg0"], v["txt"], v["txt"], t["base"]))


def themes_payload():
    return [{"k": k, "label": t["label"], "emoji": t["emoji"], "light": t["light"],
             "a": (t["v"] or {}).get("a", t["sa"]), "b": (t["v"] or {}).get("b", t["sb"]),
             "bg": t["base"] if not t["light"] else t["v"]["bg0"]} for k, t in THEMES.items()]


_GLOBAL_TPL = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;800;900&display=swap');
:root { --s-a: __A__; --s-b: __B__; --s-ar: __AR__; --s-br: __BR__; }
html, body, [class*="css"], .stApp, button, input, textarea { font-family: 'Cairo','Tahoma',sans-serif !important; }
#MainMenu, footer { visibility: hidden; }
.stApp {
  background:
    radial-gradient(1100px 650px at 88% -8%, rgba(__AR__,.20), transparent 60%),
    radial-gradient(900px 600px at -8% 108%, rgba(__BR__,.13), transparent 60%),
    linear-gradient(160deg, __S1__ 0%, __S2__ 70%, __S1__ 100%);
}
.block-container { position: relative; z-index: 2; }
header[data-testid="stHeader"] { background: transparent; }
@keyframes sbPulse { 0%,100% { box-shadow: 0 0 0 0 rgba(__AR__,.45); } 50% { box-shadow: 0 0 0 9px rgba(__AR__,0); } }
@keyframes sbRing { to { transform: rotate(360deg); } }
@keyframes sbFlow { to { background-position: 250% 0; } }
@keyframes sbIn { from { opacity: 0; transform: translateX(-14px); } to { opacity: 1; transform: none; } }
@keyframes sbDot { 0%,100% { opacity: .45; transform: scale(.8); } 50% { opacity: 1; transform: scale(1.15); } }

/* ---- زر "الإعدادات" (بيحل محل سهم فتح القايمة) ---- */
[data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] { position: fixed; top: 10px; left: 14px; z-index: 1000; }
[data-testid="stSidebarCollapsedControl"] button, [data-testid="collapsedControl"] button {
  width: auto !important; height: auto !important; padding: 8px 20px !important; border-radius: 30px !important; font-size: 0 !important;
  border: 1px solid rgba(__AR__,.65) !important; background: linear-gradient(135deg, rgba(__AR__,.30), rgba(__BR__,.12)) !important;
  box-shadow: 0 8px 24px rgba(0,0,0,.35); animation: sbPulse 3s ease-in-out infinite; transition: transform .2s;
}
[data-testid="stSidebarCollapsedControl"] button:hover, [data-testid="collapsedControl"] button:hover { transform: translateY(-2px) scale(1.03); }
[data-testid="stSidebarCollapsedControl"] button svg, [data-testid="collapsedControl"] button svg,
[data-testid="stSidebarCollapsedControl"] button span, [data-testid="collapsedControl"] button span { display: none !important; }
[data-testid="stSidebarCollapsedControl"] button::after, [data-testid="collapsedControl"] button::after {
  content: "⚙️ الإعدادات"; font-size: 15px; font-weight: 800; color: #fff; letter-spacing: .3px; direction: rtl;
}

/* ---- القايمة الجانبية ---- */
[data-testid="stSidebar"] { background: linear-gradient(180deg, rgba(__AR__,.10), rgba(0,0,0,0) 30%), linear-gradient(180deg, __S2__, __S1__); border-left: 1px solid rgba(__AR__,.28); }
[data-testid="stSidebar"] *, .stMarkdown, .stAlert, label, .stCaption, h1, h2, h3 { direction: rtl; text-align: right; }
.sbx { animation: sbIn .6s ease both; }
.sbx-top { position: relative; display: flex; align-items: center; gap: 12px; padding: 14px; border-radius: 18px; overflow: hidden;
  background: linear-gradient(135deg, rgba(__AR__,.20), rgba(255,255,255,.04)); border: 1px solid rgba(__AR__,.40); }
.sbx-top::after { content: ""; position: absolute; inset: 0; background: linear-gradient(115deg, transparent 40%, rgba(255,255,255,.16) 50%, transparent 60%); background-size: 250% 100%; animation: sbFlow 6s linear infinite; pointer-events: none; }
.sbx-logo { position: relative; width: 54px; height: 54px; flex: none; }
.sbx-logo .rg { position: absolute; inset: -5px; border-radius: 50%; background: conic-gradient(var(--s-a), transparent 35%, var(--s-b), transparent 70%, var(--s-a));
  -webkit-mask: radial-gradient(circle, transparent 62%, #000 64%); mask: radial-gradient(circle, transparent 62%, #000 64%); animation: sbRing 6s linear infinite; }
.sbx-logo .fc { position: absolute; inset: 0; border-radius: 50%; background: #fff; display: grid; place-items: center; overflow: hidden; }
.sbx-logo img { width: 90%; height: 90%; object-fit: contain; }
.sbx-t { font-weight: 900; font-size: 25px; line-height: 1.1; background: linear-gradient(90deg, #fff, var(--s-b), var(--s-a), #fff); background-size: 250% 100%;
  -webkit-background-clip: text; background-clip: text; color: transparent; animation: sbFlow 7s linear infinite; }
.sbx-s { font-size: 11px; color: #cfe4e0; letter-spacing: .6px; opacity: .85; }
.sbx-user { display: flex; align-items: center; gap: 10px; margin-top: 12px; padding: 10px 12px; border-radius: 14px; background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.09); }
.sbx-user .av { width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center; font-weight: 900; font-size: 18px; color: #06121a;
  background: linear-gradient(135deg, var(--s-b), var(--s-a)); flex: none; }
.sbx-user b { display: block; font-size: 15px; color: #fff; }
.sbx-user .role { font-size: 11px; padding: 2px 10px; border-radius: 20px; background: rgba(__AR__,.22); color: #fff; border: 1px solid rgba(__AR__,.5); }
.sbx-user .live { margin-inline-start: auto; font-size: 11px; color: #86efac; display: flex; align-items: center; gap: 5px; }
.sbx-user .live i { width: 8px; height: 8px; border-radius: 50%; background: #22c55e; animation: sbDot 1.8s ease-in-out infinite; }
.sbx-chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 2px; }
.sbx-chips span { font-size: 12px; padding: 3px 11px; border-radius: 20px; background: rgba(__BR__,.12); border: 1px solid rgba(__BR__,.4); color: #e8f3f1; }
.sbx-h { margin: 16px 0 6px; font-size: 12px; letter-spacing: .6px; color: var(--s-b); font-weight: 800; opacity: .9; }
.sbx-sw { height: 10px; border-radius: 10px; margin: 6px 0 10px; background: linear-gradient(90deg, var(--s-a), var(--s-b), __S2__); background-size: 200% 100%; animation: sbFlow 5s linear infinite; }
[data-testid="stSidebar"] [role="radiogroup"] { gap: 7px; }
[data-testid="stSidebar"] [role="radiogroup"] label { padding: 10px 14px; border-radius: 13px; border: 1px solid rgba(255,255,255,.09); background: rgba(255,255,255,.04); transition: all .25s; cursor: pointer; width: 100%; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { transform: translateX(-5px); border-color: rgba(__AR__,.65); background: rgba(__AR__,.10); }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background: linear-gradient(90deg, rgba(__AR__,.34), rgba(__BR__,.10)); border-color: var(--s-a); box-shadow: 0 6px 18px rgba(__AR__,.22); }
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child { display: none; }
[data-testid="stSidebar"] [data-testid="stExpander"] { border: 1px solid rgba(__AR__,.30); border-radius: 14px; background: rgba(255,255,255,.03); }
.stButton > button, [data-testid="stFormSubmitButton"] button {
  border-radius: 12px; border: 1px solid rgba(__AR__,.5); background: rgba(__AR__,.12); color: #fff; transition: all .25s;
}
.stButton > button:hover { background: rgba(__AR__,.26); transform: translateY(-1px); box-shadow: 0 6px 20px rgba(__AR__,.22); }
</style>
"""


def global_css(theme="default"):
    t = THEMES.get(theme) or THEMES["default"]
    return (_GLOBAL_TPL.replace("__AR__", _rgb(t["sa"])).replace("__BR__", _rgb(t["sb"]))
            .replace("__A__", t["sa"]).replace("__B__", t["sb"]).replace("__S1__", t["s1"]).replace("__S2__", t["s2"]))


GLOBAL_CSS = global_css("default")

LOGIN_CSS = """
<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] { display: none !important; }
.block-container { padding-top: 1.2rem !important; max-width: 1280px; }
header[data-testid="stHeader"] { background: transparent; }

/* ---- خلفية متحركة: نجوم هندسية + كرات ضوء ---- */
.fx { position: fixed; inset: 0; z-index: 0; pointer-events: none; overflow: hidden; }
.fx .star { position: absolute; width: 760px; height: 760px; background: url("__STAR__") center/contain no-repeat; opacity: .10; animation: spin 90s linear infinite; }
.fx .s1 { top: -280px; right: -260px; }
.fx .s2 { bottom: -330px; left: -280px; width: 900px; height: 900px; animation-direction: reverse; animation-duration: 140s; opacity: .08; }
.fx .orb { position: absolute; border-radius: 50%; filter: blur(60px); opacity: .5; animation: drift 16s ease-in-out infinite; }
.fx .o1 { width: 340px; height: 340px; background: #0f766e; top: 12%; left: 6%; }
.fx .o2 { width: 300px; height: 300px; background: #b8902a; bottom: 8%; right: 30%; animation-delay: -6s; opacity: .28; }
.fx .o3 { width: 260px; height: 260px; background: #1d4ed8; top: 55%; left: 38%; animation-delay: -11s; opacity: .18; }
.fx i { position: absolute; width: 5px; height: 5px; border-radius: 50%; background: #d4af37; opacity: .0; animation: rise 9s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes drift { 0%,100% { transform: translate(0,0) scale(1); } 50% { transform: translate(60px,-40px) scale(1.15); } }
@keyframes rise { 0% { transform: translateY(0); opacity: 0; } 15% { opacity: .85; } 100% { transform: translateY(-110vh); opacity: 0; } }

/* ---- بطاقة تسجيل الدخول ---- */
@property --a { syntax: '<angle>'; initial-value: 0deg; inherits: false; }
@keyframes ang { to { --a: 360deg; } }
@keyframes floaty { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-8px); } }
@keyframes glow { 0%,100% { box-shadow: 0 30px 80px rgba(0,0,0,.5), 0 0 0 rgba(45,212,191,0); } 50% { box-shadow: 0 30px 80px rgba(0,0,0,.5), 0 0 55px rgba(45,212,191,.22); } }
@keyframes shimmer { 0% { transform: translateX(-130%) skewX(-20deg); } 60%,100% { transform: translateX(260%) skewX(-20deg); } }
@keyframes fadeUp { from { opacity: 0; transform: translateY(18px); } to { opacity: 1; transform: none; } }

[data-testid="stForm"] {
  position: relative; border: none !important; border-radius: 28px; padding: 34px 30px 26px !important;
  background: linear-gradient(160deg, rgba(255,255,255,.10), rgba(255,255,255,.035));
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
  animation: floaty 7s ease-in-out infinite, glow 5s ease-in-out infinite, fadeUp .9s ease both;
}
[data-testid="stForm"]::before {
  content: ""; position: absolute; inset: 0; border-radius: 28px; padding: 2px; pointer-events: none;
  background: conic-gradient(from var(--a), rgba(212,175,55,.15) 0 55%, #d4af37 75%, #2dd4bf 90%, rgba(212,175,55,.15));
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0); -webkit-mask-composite: xor;
  mask: linear-gradient(#000 0 0) content-box exclude, linear-gradient(#000 0 0); animation: ang 6s linear infinite;
}
.fh { text-align: center; margin: 0 0 6px; animation: fadeUp .8s .15s ease both; }
.fh .lock { width: 62px; height: 62px; margin: 0 auto 10px; border-radius: 50%; display: grid; place-items: center; font-size: 28px;
  background: radial-gradient(circle at 30% 30%, rgba(45,212,191,.35), rgba(212,175,55,.12)); border: 1px solid rgba(212,175,55,.45); animation: floaty 4s ease-in-out infinite; }
.fh h3 { margin: 0; color: #f6e7a8; font-weight: 800; font-size: 24px; text-align: center !important; }
.fh p { margin: 4px 0 0; color: #9cc9c4; font-size: 13.5px; text-align: center !important; }
[data-testid="stTextInput"] label p, [data-testid="stTextInput"] label { color: #cfe9e6 !important; font-weight: 600; font-size: 14px; }
[data-testid="stTextInput"] input {
  background: rgba(2,14,18,.55) !important; color: #fff !important; border: 1px solid rgba(156,201,196,.28) !important;
  border-radius: 14px !important; padding: 13px 14px !important; transition: all .25s;
}
[data-testid="stTextInput"] input:focus { border-color: #2dd4bf !important; box-shadow: 0 0 0 3px rgba(45,212,191,.22), 0 0 24px rgba(45,212,191,.25) !important; transform: translateY(-1px); }
[data-testid="stTextInput"] > div > div { background: transparent !important; border: none !important; }
[data-testid="stFormSubmitButton"] button {
  position: relative; overflow: hidden; width: 100%; padding: 12px 0; font-weight: 800; font-size: 17px; color: #052024 !important;
  background: linear-gradient(90deg, #f6e7a8, #d4af37 55%, #b8902a) !important; border: none !important; border-radius: 14px !important;
  box-shadow: 0 10px 28px rgba(212,175,55,.30); transition: transform .2s, box-shadow .2s;
}
[data-testid="stFormSubmitButton"] button::after { content: ""; position: absolute; top: 0; left: 0; width: 40%; height: 100%; background: linear-gradient(90deg, transparent, rgba(255,255,255,.6), transparent); animation: shimmer 3.2s ease-in-out infinite; }
[data-testid="stFormSubmitButton"] button:hover { transform: translateY(-2px); box-shadow: 0 16px 36px rgba(212,175,55,.42); }
.ff { text-align: center; color: #7fb3ad; font-size: 12px; margin-top: 14px; animation: fadeUp .8s .5s ease both; }
.vspace { height: 70px; }
@media (max-width: 800px) { .vspace { height: 0; } }
/* البراند على اليمين في الشاشات الكبيرة */
@media (min-width: 801px) { [data-testid="stHorizontalBlock"] { flex-direction: row-reverse; } }
</style>
""".replace("__STAR__", STAR)

FX_HTML = ('<div class="fx"><div class="star s1"></div><div class="star s2"></div>'
           '<div class="orb o1"></div><div class="orb o2"></div><div class="orb o3"></div>'
           + "".join('<i style="left:%d%%;animation-delay:-%ds;animation-duration:%ds"></i>' % (7 + k * 8, k * 2 % 9, 8 + k % 5) for k in range(12))
           + "</div>")

FORM_HEAD = ('<div class="vspace"></div><div class="fh"><div class="lock">🔐</div>'
             '<h3>تسجيل الدخول</h3><p>أدخل بياناتك للوصول إلى لوحة التحصيل</p></div>')
FORM_FOOT = '<div class="ff">🔒 اتصال مشفّر · الدخول مسجّل ومراقَب · جميع الحقوق محفوظة لشركة إجادة</div>'


def sidebar_header(logo, name, is_admin, banks, bank_names):
    """كارت الإعدادات: اللوجو + المستخدم + البنوك المسموحة (بأنيميشن)."""
    img = '<img src="data:image/png;base64,%s" alt="إجادة">' % logo if logo else "🏛️"
    chips = "".join("<span>%s</span>" % bank_names.get(b, b) for b in banks)
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")      # noqa: E731
    return ('<div class="sbx"><div class="sbx-top"><div class="sbx-logo"><div class="rg"></div><div class="fc">%s</div></div>'
            '<div><div class="sbx-t">إجادة</div><div class="sbx-s">EJADA · لتحصيل الديون</div></div></div>'
            '<div class="sbx-user"><div class="av">%s</div><div><b>%s</b><span class="role">%s</span></div>'
            '<span class="live"><i></i>متصل</span></div><div class="sbx-chips">%s</div></div>'
            % (img, esc((name or "?")[:1].upper()), esc(name), "مدير النظام" if is_admin else "مشرف", chips))


def sidebar_brand(logo):
    return sidebar_header(logo, "", False, [], {})


BRAND_PANEL = r"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;800;900&display=swap" rel="stylesheet">
<style>
:root{--gold:#d4af37;--mint:#2dd4bf;--ink:#e8f3f1}
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:transparent;color:var(--ink);font-family:'Cairo','Tahoma',sans-serif;overflow:hidden}
body{position:relative;height:100vh;min-height:640px}
#net{position:absolute;inset:0;width:100%;height:100%;opacity:.9}
.wrap{position:relative;z-index:2;padding:10px 6px 0;display:flex;flex-direction:column;gap:20px}
.brand{display:flex;align-items:center;gap:16px;animation:in .9s ease both}
.badge{position:relative;width:96px;height:96px;flex:none}
.badge .ring{position:absolute;inset:-9px;border-radius:50%;background:conic-gradient(var(--gold),transparent 30%,var(--mint),transparent 66%,var(--gold));
  -webkit-mask:radial-gradient(circle,transparent 62%,#000 64%);mask:radial-gradient(circle,transparent 62%,#000 64%);animation:spin 6s linear infinite}
.badge .halo{position:absolute;inset:-18px;border-radius:50%;border:1px dashed rgba(212,175,55,.45);animation:spin 22s linear infinite reverse}
.badge .face{position:absolute;inset:0;border-radius:50%;background:#fff;display:grid;place-items:center;overflow:hidden;box-shadow:0 0 34px rgba(45,212,191,.5);animation:pulse 4s ease-in-out infinite}
.badge img{width:90%;height:90%;object-fit:contain}
.word{position:relative;flex:1;height:140px;min-width:190px;max-width:440px}
.word canvas{width:100%;height:100%;display:block}
.sr{position:absolute;opacity:0;pointer-events:none}
.tag{margin-top:-6px;font-size:13px;letter-spacing:.5px;color:#9cc9c4}
.gate{display:flex;align-items:center;gap:14px;animation:in .9s .25s ease both}
.shield{width:50px;height:58px;flex:none;filter:drop-shadow(0 0 10px rgba(45,212,191,.55))}
.shield .ring{transform-origin:24px 28px;animation:ping 2.6s ease-out infinite}
.shield .ring.r2{animation-delay:1.3s}
.shield .body{stroke-dasharray:170;stroke-dashoffset:170;animation:draw 5s ease-in-out infinite}
.shield .chk{stroke-dasharray:40;stroke-dashoffset:40;animation:chk 5s ease-in-out infinite}
.shield .shine{animation:shine 5s ease-in-out infinite}
.gate p{font-weight:800;font-size:clamp(15px,2.1vw,20px);line-height:1.6;color:#e9f6f3}
.gate p b{color:var(--gold)}
.hello{margin-top:6px;animation:in 1s .45s ease both}
.hi{display:inline-block;font-weight:800;font-size:15px;color:#062a2c;background:linear-gradient(90deg,#f6e7a8,var(--gold));padding:4px 16px;border-radius:30px;box-shadow:0 6px 18px rgba(212,175,55,.3)}
.big{margin-top:12px;font-weight:900;font-size:clamp(30px,5vw,50px);line-height:1.35}
.big span{display:inline-block;opacity:0;filter:blur(10px);transform:translateY(16px);animation:word .9s ease forwards}
.big span:nth-child(1){animation-delay:.7s}.big span:nth-child(2){animation-delay:.95s}.big span:nth-child(3){animation-delay:1.2s}.big span:nth-child(4){animation-delay:1.5s}
.big .g{background:linear-gradient(90deg,#f6e7a8,var(--gold),var(--mint),#f6e7a8);background-size:250% 100%;-webkit-background-clip:text;background-clip:text;color:transparent;animation:word .9s 1.5s ease forwards,flow 5s linear 2.4s infinite}
.sub{margin-top:12px;max-width:520px;color:#b9dad6;font-size:clamp(14px,1.7vw,16.5px);line-height:1.95;animation:in 1s 1.7s ease both}
.row{display:flex;align-items:flex-end;gap:18px;margin-top:6px;animation:in 1s 1.9s ease both}
.viz{width:230px;height:120px;flex:none}
.viz .bar{transform-box:fill-box;transform-origin:bottom;animation:grow 4.6s ease-in-out infinite}
.viz .ln{stroke-dasharray:300;stroke-dashoffset:300;animation:draw2 4.6s ease-in-out infinite}
.viz .dot{animation:blink 2.3s ease-in-out infinite}
.chips{display:flex;flex-direction:column;gap:9px}
.chip{display:flex;align-items:center;gap:8px;padding:7px 14px;border-radius:30px;font-size:13px;font-weight:600;color:#dff3f0;background:rgba(255,255,255,.07);border:1px solid rgba(156,201,196,.25);backdrop-filter:blur(6px);animation:float 5s ease-in-out infinite}
.chip:nth-child(2){animation-delay:-1.6s}.chip:nth-child(3){animation-delay:-3.2s}
.chip i{font-style:normal;font-size:16px}
.star{position:absolute;left:-60px;bottom:-60px;width:230px;height:230px;opacity:.16;animation:spin 60s linear infinite;z-index:1;
 background:url("__STAR__") center/contain no-repeat}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes in{from{opacity:0;transform:translateY(20px)}to{opacity:1;transform:none}}
@keyframes word{to{opacity:1;filter:blur(0);transform:none}}
@keyframes flow{to{background-position:250% 0}}
@keyframes pulse{0%,100%{box-shadow:0 0 28px rgba(45,212,191,.45)}50%{box-shadow:0 0 50px rgba(212,175,55,.55)}}
@keyframes ping{0%{transform:scale(.7);opacity:.7}100%{transform:scale(1.7);opacity:0}}
@keyframes draw{0%{stroke-dashoffset:170}30%,85%{stroke-dashoffset:0}100%{stroke-dashoffset:170}}
@keyframes chk{0%,28%{stroke-dashoffset:40}45%,85%{stroke-dashoffset:0}100%{stroke-dashoffset:40}}
@keyframes shine{0%,40%{transform:translateX(-30px)}70%,100%{transform:translateX(60px)}}
@keyframes grow{0%{transform:scaleY(.15)}35%,80%{transform:scaleY(1)}100%{transform:scaleY(.15)}}
@keyframes draw2{0%{stroke-dashoffset:300}40%,80%{stroke-dashoffset:0}100%{stroke-dashoffset:300}}
@keyframes blink{0%,100%{opacity:.35}50%{opacity:1}}
@keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}
@media (max-width:560px){.row{flex-direction:column;align-items:flex-start}.badge{width:78px;height:78px}.word{height:110px}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}.big span{opacity:1;filter:none;transform:none}}
</style></head><body>
<canvas id="net"></canvas><div class="star"></div>
<div class="wrap">
  <div class="brand">
    <div class="badge"><div class="ring"></div><div class="halo"></div><div class="face">__IMG__</div></div>
    <div><div class="word"><canvas id="word"></canvas><h1 class="sr">إجادة</h1></div><div class="tag">إجادة · لتحصيل الديون</div></div>
  </div>
  <div class="gate">
    <svg class="shield" viewBox="0 0 48 58" aria-hidden="true">
      <defs><linearGradient id="sg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2dd4bf" stop-opacity=".55"/><stop offset="1" stop-color="#0b3a3a" stop-opacity=".75"/></linearGradient>
      <clipPath id="sc"><path d="M24 3 L43 10 V27 C43 40 34 49 24 54 C14 49 5 40 5 27 V10 Z"/></clipPath></defs>
      <circle class="ring" cx="24" cy="28" r="22" fill="none" stroke="#2dd4bf" stroke-width="1.2"/>
      <circle class="ring r2" cx="24" cy="28" r="22" fill="none" stroke="#d4af37" stroke-width="1"/>
      <path d="M24 3 L43 10 V27 C43 40 34 49 24 54 C14 49 5 40 5 27 V10 Z" fill="url(#sg)"/>
      <g clip-path="url(#sc)"><rect class="shine" x="-20" y="0" width="14" height="60" fill="#fff" opacity=".28" transform="skewX(-20)"/></g>
      <path class="body" d="M24 3 L43 10 V27 C43 40 34 49 24 54 C14 49 5 40 5 27 V10 Z" fill="none" stroke="#d4af37" stroke-width="2.2" stroke-linejoin="round"/>
      <path class="chk" d="M15 28 L22 35 L34 20" fill="none" stroke="#f6e7a8" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>
    <p>بوابة <b>النفاذ الآمن</b> للإدارة التنفيذية والمحللين الماليين</p>
  </div>
  <div class="hello">
    <span class="hi">مرحباً بعودتك</span>
    <h2 class="big"><span>دعنا</span> <span>نصنع</span> <span>معاً</span> <span class="g">النجاح</span></h2>
    <p class="sub">حين يجتمع التعاون بالالتزام، تتحوّل الأرقام إلى قرارات، وتصبح القرارات نجاحاً مستداماً نفخر به جميعاً.</p>
  </div>
  <div class="row">
    <svg class="viz" viewBox="0 0 230 120" aria-hidden="true">
      <g stroke="rgba(156,201,196,.18)" stroke-width="1"><line x1="0" y1="105" x2="230" y2="105"/><line x1="0" y1="70" x2="230" y2="70"/><line x1="0" y1="35" x2="230" y2="35"/></g>
      <g fill="url(#bg1)">
        <defs><linearGradient id="bg1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2dd4bf"/><stop offset="1" stop-color="#0f766e" stop-opacity=".4"/></linearGradient></defs>
        <rect class="bar" x="14" y="62" width="22" height="43" rx="4" style="animation-delay:0s"/>
        <rect class="bar" x="48" y="48" width="22" height="57" rx="4" style="animation-delay:.15s"/>
        <rect class="bar" x="82" y="56" width="22" height="49" rx="4" style="animation-delay:.3s"/>
        <rect class="bar" x="116" y="34" width="22" height="71" rx="4" style="animation-delay:.45s"/>
        <rect class="bar" x="150" y="24" width="22" height="81" rx="4" style="animation-delay:.6s"/>
        <rect class="bar" x="184" y="12" width="22" height="93" rx="4" style="animation-delay:.75s"/>
      </g>
      <polyline class="ln" points="25,58 59,44 93,52 127,30 161,20 195,8" fill="none" stroke="#d4af37" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
      <g fill="#f6e7a8"><circle class="dot" cx="25" cy="58" r="3.4"/><circle class="dot" cx="127" cy="30" r="3.4" style="animation-delay:.6s"/><circle class="dot" cx="195" cy="8" r="3.8" style="animation-delay:1.2s"/></g>
    </svg>
    <div class="chips"><div class="chip"><i>📈</i>تحليلات لحظية</div><div class="chip"><i>🤝</i>تعاون وشفافية</div><div class="chip"><i>🛡️</i>حماية متعددة الطبقات</div></div>
  </div>
</div>
<script>
(function(){
var reduce=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;
var dpr=Math.min(window.devicePixelRatio||1,2);
/* ---- شبكة نقاط متحركة في الخلفية ---- */
var net=document.getElementById('net'),nx=net.getContext('2d'),NW=0,NH=0,nodes=[];
function sizeNet(){NW=net.clientWidth;NH=net.clientHeight;net.width=NW*dpr;net.height=NH*dpr;nx.setTransform(dpr,0,0,dpr,0,0);
  var n=Math.round(Math.min(48,NW*NH/13000));nodes=[];for(var i=0;i<n;i++)nodes.push({x:Math.random()*NW,y:Math.random()*NH,vx:(Math.random()-.5)*.35,vy:(Math.random()-.5)*.35,g:Math.random()<.18});}
function drawNet(){nx.clearRect(0,0,NW,NH);var i,j,a,b,d;
  for(i=0;i<nodes.length;i++){a=nodes[i];a.x+=a.vx;a.y+=a.vy;if(a.x<0||a.x>NW)a.vx*=-1;if(a.y<0||a.y>NH)a.vy*=-1;}
  for(i=0;i<nodes.length;i++){a=nodes[i];
    for(j=i+1;j<nodes.length;j++){b=nodes[j];d=Math.hypot(a.x-b.x,a.y-b.y);
      if(d<130){nx.strokeStyle='rgba(45,212,191,'+(0.17*(1-d/130))+')';nx.lineWidth=1;nx.beginPath();nx.moveTo(a.x,a.y);nx.lineTo(b.x,b.y);nx.stroke();}}
    nx.fillStyle=a.g?'rgba(212,175,55,.85)':'rgba(45,212,191,.6)';nx.beginPath();nx.arc(a.x,a.y,a.g?2.2:1.6,0,6.2832);nx.fill();}}
/* ---- كلمة إجادة: تتفتت وتتجمع + نيازك بتلف حواليها ---- */
var wc=document.getElementById('word'),wx=wc.getContext('2d'),WW=0,WH=0,P=[],cx=0,cy=0,rx=0,ry=0,TXT='\u0625\u062c\u0627\u062f\u0629';
var COM=[{a:0,sp:.9,col:'255,236,170',tilt:-.25,r:1,h:[]},{a:2.1,sp:-.7,col:'45,212,191',tilt:.3,r:1.1,h:[]},{a:4.2,sp:1.25,col:'255,255,255',tilt:.05,r:.93,h:[]}];
function mix(k){var r=Math.round(246+(45-246)*k*.9),g=Math.round(231+(212-231)*k*.9),b=Math.round(168+(191-168)*k*.9);return 'rgb('+r+','+g+','+b+')';}
function buildWord(){
  WW=wc.clientWidth;WH=wc.clientHeight;if(!WW||!WH)return;wc.width=WW*dpr;wc.height=WH*dpr;
  var off=document.createElement('canvas');off.width=WW;off.height=WH;var o=off.getContext('2d');
  var fs=WH*0.8;o.font='900 '+fs+'px Cairo,Tahoma,Arial';o.direction='rtl';
  while(o.measureText(TXT).width>WW*0.76&&fs>20){fs-=4;o.font='900 '+fs+'px Cairo,Tahoma,Arial';}
  var tw=o.measureText(TXT).width;o.textAlign='center';o.textBaseline='middle';o.fillStyle='#fff';o.fillText(TXT,WW/2,WH/2+fs*0.04);
  var d=o.getImageData(0,0,WW,WH).data,step=Math.max(2,Math.round(fs/34)),x,y;P=[];
  for(y=0;y<WH;y+=step)for(x=0;x<WW;x+=step){if(d[(y*WW+x)*4+3]>140)P.push({hx:x,hy:y,x:Math.random()*WW,y:Math.random()*WH,vx:0,vy:0,s:1.4+Math.random()*1.3,c:mix(x/WW)});}
  cx=WW/2;cy=WH/2;rx=tw/2+24;ry=WH*0.45;
  if(reduce){wx.setTransform(dpr,0,0,dpr,0,0);wx.clearRect(0,0,WW,WH);for(var i=0;i<P.length;i++){wx.fillStyle=P[i].c;wx.fillRect(P[i].hx,P[i].hy,P[i].s,P[i].s);}}
}
var TG=2600,TH=2900,TS=1500,t0=performance.now(),phase=-1,last=t0;
function drawWord(now){
  if(!P.length)return;var m=(now-t0)%(TG+TH+TS),ph=m<TG?0:(m<TG+TH?1:2),dt=Math.min(40,now-last),i,p,c;last=now;
  if(ph!==phase){phase=ph;if(ph===2){for(i=0;i<P.length;i++){p=P[i];var a=Math.atan2(p.y-cy,p.x-cx)+(Math.random()-.5)*1.3,sp=2+Math.random()*7;p.vx=Math.cos(a)*sp;p.vy=Math.sin(a)*sp;}}}
  wx.setTransform(dpr,0,0,dpr,0,0);wx.clearRect(0,0,WW,WH);wx.globalCompositeOperation='lighter';
  for(i=0;i<P.length;i++){p=P[i];
    if(ph===2){p.x+=p.vx;p.y+=p.vy;p.vx*=.965;p.vy*=.965;}
    else{var k=ph===0?.075:.2;p.x+=(p.hx-p.x)*k;p.y+=(p.hy-p.y)*k;if(ph===1)p.x+=Math.sin(now/320+p.hy)*.12;}
    wx.fillStyle=p.c;wx.fillRect(p.x,p.y,p.s,p.s);}
  for(i=0;i<COM.length;i++){c=COM[i];c.a+=c.sp*dt*.0021;
    var ca=Math.cos(c.a),sa=Math.sin(c.a),ct=Math.cos(c.tilt),st=Math.sin(c.tilt),R1=rx*c.r,R2=ry*c.r;
    var hx=cx+ca*R1*ct-sa*R2*st,hy=cy+sa*R2*ct+ca*R1*st;c.h.push([hx,hy]);if(c.h.length>36)c.h.shift();
    for(var j=0;j<c.h.length;j++){var f=j/c.h.length;wx.fillStyle='rgba('+c.col+','+(f*.75)+')';wx.beginPath();wx.arc(c.h[j][0],c.h[j][1],.4+f*2.4,0,6.2832);wx.fill();}
    var g=wx.createRadialGradient(hx,hy,0,hx,hy,13);g.addColorStop(0,'rgba('+c.col+',.95)');g.addColorStop(1,'rgba('+c.col+',0)');wx.fillStyle=g;wx.beginPath();wx.arc(hx,hy,13,0,6.2832);wx.fill();}
  wx.globalCompositeOperation='source-over';
}
function loop(now){if(!document.hidden){drawNet();if(!reduce)drawWord(now);}requestAnimationFrame(loop);}
function init(){sizeNet();buildWord();}
var rt;window.addEventListener('resize',function(){clearTimeout(rt);rt=setTimeout(init,150);});
var started=false;function start(){if(started)return;started=true;init();requestAnimationFrame(loop);}
try{Promise.race([document.fonts.load('900 80px Cairo'),new Promise(function(r){setTimeout(r,1800)})]).then(start,start);}catch(e){start();}
})();
</script></body></html>
"""


def brand_panel(logo):
    img = '<img src="data:image/png;base64,%s" alt="إجادة">' % logo if logo else '<span style="font-size:40px">🏛️</span>'
    return BRAND_PANEL.replace("__IMG__", img).replace("__STAR__", STAR)
