# -*- coding: utf-8 -*-
"""
منطق التطبيق الأساسي (بدون أي استيراد من Streamlit عشان نقدر نختبره لوحده).

- المستخدمين وكلمات المرور (PBKDF2) والصلاحيات
- مواعيد التحديث اليومي
- السحب من Odoo عبر XML-RPC (قراءة فقط) مع إعادة محاولة وفحص سلامة البيانات
- Hub: يشغّل السحب في الخلفية ويحتفظ بالبيانات والـ audit log
"""
import base64
import datetime as dt
import gzip
import hashlib
import hmac
import http.client
import io
import json
import re
import secrets as _secrets
import socket
import threading
import time
import traceback
import xmlrpc.client
from collections import deque

APP_VERSION = 11   # بيزيد مع كل تحديث؛ app.py بيتأكد إن core.py من نفس الإصدار
MODEL = "crm.lead"                 # المطالبات / المحفظة
TYPE_MODEL = "res.lead.type"       # Portfolio Type
TYPE_FIELD = "lead_type_id"
KINDS = {   # نوع البيانات -> موديل Odoo وحقل التاريخ المستخدم في فلتر الفترة
    "pf":  {"model": MODEL, "date_field": None, "ar": "المحفظة"},
    "pay": {"model": "request.collection", "date_field": "receipt_date", "ar": "السدادات"},
    "act": {"model": "debtor.followup", "date_field": "create_date", "ar": "النشاط"},
}
DEFAULT_DAYS = {"pf": 0, "pay": 100, "act": 31}   # آخر كام يوم يتسحب (0 = الكل)
DEFAULT_TZ = "Asia/Riyadh"
CHUNK = 1000                       # عدد السجلات في كل طلب export
RETRIES = 3
RETRY_DELAY = 3.0                  # ثواني (بتتضاعف). الاختبارات بتخليها 0
MAX_JOB_SECONDS = 3600             # أي سحب أطول من كده يتعتبر معلّق
PBKDF2_ITERS = 200_000
MIN_PW_LEN = 10

# ---------------------------------------------------------------- أعمدة اللوحة
# نفس منطق pfCols في dashboard.html (اسم مطابق أولاً ثم regex)
_PF = {
    "deb":   (["Debitor", "Debtor"], None),
    "net":   (["Net Amount"], None),
    "amt":   (["Amount"], None),
    "asg":   (["Assign Date"], r"assign.?date|تاريخ.?الاسناد|تاريخ.?الإسناد"),
    "phone": (["Debitor Phone"], r"phone|mobile|جوال"),
    "state": (["Main State"], None),
    "prod":  (["Product -التمويل", "Claim/التمويل-Product", "التمويل-Product"], r"product"),
    "age":   ([], r"عمر.*الدين|debt.?age|aging"),
    "legal": ([], r"القانونية|legal"),
    "emp":   ([], r"employer|جهة.?العمل"),
}
_PF_REQUIRED = ("deb", "net")                 # من غيرهم الأرقام تبقى غلط -> نوقف السحب
_PF_EXPECTED = ("state", "amt", "asg", "phone", "prod", "age", "legal", "emp")
# أنماط احتياطية قديمة (تتجمّع مع الأعمدة المكتشفة، عشان التقليل ما يشيلش حاجة بالغلط)
_KEEP = [r"debit|debtor", r"^net amount$", r"^amount$", r"assign date", r"debitor phone", r"main state",
         r"product", r"عمر.*الدين", r"القانونية", r"employer|جهة.?العمل", r"phone|mobile|جوال",
         r"تاريخ.?ال[اإ]سناد", r"debt.?age|aging", r"legal",
         r"follow\W*up.*(due|last)|(due|last).*follow\W*up", r"sales\W*team", r"sales\W*person", r"^team$", r"collected", r"^payment$", r"date of receipt"]


class OdooError(Exception):
    """خطأ مفهوم للمستخدم (رسالته آمنة للعرض، مفيهاش مفاتيح)."""


# ---------------------------------------------------------------- الوقت
def get_tz(hours=3):
    return dt.timezone(dt.timedelta(hours=float(hours)))


TZ = get_tz(3)   # توقيت الرياض (UTC+3 بدون توقيت صيفي)


def valid_hhmm(s):
    return bool(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(s or "").strip()))


def refresh_slot(now, hhmm="06:00", tz=TZ):
    """قيمة ثابتة من الساعة hhmm النهاردة لحد hhmm بكرة -> تحديث تلقائي واحد في اليوم."""
    if not valid_hhmm(hhmm):
        hhmm = "06:00"
    h, m = [int(x) for x in str(hhmm).strip().split(":")]
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    n = now.astimezone(tz)
    b = n.replace(hour=h, minute=m, second=0, microsecond=0)
    if n < b:
        b -= dt.timedelta(days=1)
    return b.strftime("%Y-%m-%d %H:%M")


def interval_slot(now, minutes, tz=TZ):
    """قيمة بتتغير كل `minutes` دقيقة (مثلاً 15 -> 12:00, 12:15, 12:30...)."""
    minutes = max(1, int(minutes))
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    n = now.astimezone(tz)
    total = n.hour * 60 + n.minute
    b = n.replace(hour=(total // minutes * minutes) // 60 % 24, minute=(total // minutes * minutes) % 60,
                  second=0, microsecond=0)
    return b.strftime("%Y-%m-%d %H:%M")


# ---------------------------------------------------------------- المستخدمين
def hash_pw(pw, salt=None, iters=PBKDF2_ITERS):
    salt = salt or _secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), int(iters)).hex()
    return {"salt": salt, "hash": h, "iter": int(iters)}


def norm_user(name):
    return str(name or "").strip().lower()


def valid_username(name):
    return bool(re.fullmatch(r"[a-z0-9_-]{2,32}", str(name or "")))


def verify_user(users, name, pw):
    """True لو الاسم موجود وغير معطّل وكلمة المرور صح. وقت التنفيذ متقارب في كل الحالات."""
    rec = users.get(norm_user(name))
    pw = str(pw or "")
    if not rec or not rec.get("salt") or not rec.get("hash"):
        hashlib.pbkdf2_hmac("sha256", b"x", b"\x00" * 16, PBKDF2_ITERS)
        return False
    try:
        h = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(rec["salt"]),
                                int(rec.get("iter", PBKDF2_ITERS))).hex()
    except (ValueError, TypeError):
        return False
    ok = hmac.compare_digest(h, str(rec["hash"]))
    return bool(ok and not rec.get("disabled"))


def user_banks(rec, all_banks):
    allowed = [str(b) for b in (rec.get("banks") or [])]
    if rec.get("admin") or "*" in allowed:
        return list(all_banks)
    return [b for b in all_banks if b in allowed]


def build_user_block(name, pw, banks, admin=False, can_refresh=True, disabled=False):
    """يرجّع نص TOML يتلزق في Streamlit Secrets (كلمة المرور نفسها مش بتتخزن)."""
    name = norm_user(name)
    if not valid_username(name):
        raise ValueError("اسم المستخدم: حروف إنجليزي صغيرة وأرقام و _ و - فقط (2 إلى 32).")
    if len(pw or "") < MIN_PW_LEN:
        raise ValueError("كلمة المرور لازم تكون %d حروف على الأقل." % MIN_PW_LEN)
    r = hash_pw(pw)
    bl = ["*"] if (admin or "*" in banks) else [str(b).strip() for b in banks if str(b).strip()]
    q = lambda s: '"%s"' % str(s).replace("\\", "\\\\").replace('"', '\\"')
    return "\n".join([
        "[users.%s]" % name,
        'salt = "%s"' % r["salt"],
        'hash = "%s"' % r["hash"],
        "iter = %d" % r["iter"],
        "banks = [%s]" % ", ".join(q(b) for b in bl),
        "admin = %s" % str(bool(admin)).lower(),
        "can_refresh = %s" % str(bool(can_refresh)).lower(),
        "disabled = %s" % str(bool(disabled)).lower(),
    ])


# ---------------------------------------------------------------- اكتشاف الأعمدة
def _cn(s):
    s = str(s if s is not None else "").lower()
    s = re.sub(r"[\s\u200b-\u200f]+", "", s).replace("–", "-").replace("—", "-")
    return re.sub(r"[-_/]", "", s)


def detect_columns(headers):
    """نفس منطق pfCols في اللوحة. بيرجّع {role: index أو None}."""
    out = {}
    for role, (aliases, rx) in _PF.items():
        idx = None
        al = [_cn(a) for a in aliases]
        for i, h in enumerate(headers):
            if _cn(h) in al:
                idx = i
                break
        if idx is None and rx:
            for i, h in enumerate(headers):
                if re.search(rx, str(h), re.I):
                    idx = i
                    break
        out[role] = idx
    return out


_KIND_NEEDS = {
    "pay": ["Payment", "Date of Receipt", "Collected By"],
    "act": ["Created on", "Created by", "Notes"],
}


def check_columns(headers, kind="pf"):
    """يرجّع (warnings, errors) حسب الأعمدة اللي اللوحة محتاجاها."""
    if kind != "pf":
        have = {_cn(h) for h in headers}
        return ["عمود '%s' غير موجود في قالب %s — الصفحات المعتمدة عليه مش هتشتغل" % (n, KINDS[kind]["ar"])
                for n in _KIND_NEEDS.get(kind, []) if _cn(n) not in have], []
    det = detect_columns(headers)
    errors, warns = [], []
    for r in _PF_REQUIRED:
        if det[r] is None:
            errors.append("العمود الأساسي '%s' غير موجود في قالب التصدير" % _PF[r][0][0])
    for r in _PF_EXPECTED:
        if det[r] is None:
            nm = (_PF[r][0] or [r])[0]
            warns.append("عمود '%s' غير موجود في القالب، وفقرات اللوحة المعتمدة عليه هتطلع فاضية" % nm)
    return warns, errors


def pick_columns(headers, prune=True):
    """فهارس الأعمدة اللي هتتبعت للوحة."""
    keep = list(range(len(headers)))
    if prune:
        det = detect_columns(headers)
        s = {i for i in det.values() if i is not None}
        for i, h in enumerate(headers):
            if any(re.search(p, str(h), re.I) for p in _KEEP):
                s.add(i)
        if len(s) >= 3:
            keep = sorted(s)
    return keep


# ---------------------------------------------------------------- Odoo
class _TimeoutMixin:
    _timeout = 300

    def make_connection(self, host):
        conn = super().make_connection(host)
        conn.timeout = self._timeout
        return conn


class _HttpT(_TimeoutMixin, xmlrpc.client.Transport):
    def __init__(self, timeout):
        super().__init__()
        self._timeout = timeout


class _HttpsT(_TimeoutMixin, xmlrpc.client.SafeTransport):
    def __init__(self, timeout):
        super().__init__()
        self._timeout = timeout


_TRANSIENT = (socket.timeout, TimeoutError, ConnectionError, http.client.HTTPException, OSError)


class OdooClient:
    """اتصال قراءة فقط بـ Odoo. proxy_factory(path) للاختبارات."""

    def __init__(self, cfg, timeout=300, proxy_factory=None):
        cfg = dict(cfg or {})
        miss = [k for k in ("url", "db", "login", "api_key") if not str(cfg.get(k, "")).strip()]
        if miss:
            raise OdooError("إعدادات Odoo ناقصة في Secrets: %s" % ", ".join(miss))
        self.url = str(cfg["url"]).strip().rstrip("/")
        self.db = str(cfg["db"]).strip()
        self.login = str(cfg["login"]).strip()
        self._key = str(cfg["api_key"]).strip()
        self.timeout = timeout
        self._pf = proxy_factory
        self._common = self._proxy("/xmlrpc/2/common")
        self._object = self._proxy("/xmlrpc/2/object")
        self.uid = None

    def _proxy(self, path):
        if self._pf:
            return self._pf(path)
        full = self.url + path
        tr = (_HttpsT if full.lower().startswith("https") else _HttpT)(self.timeout)
        return xmlrpc.client.ServerProxy(full, transport=tr, allow_none=True)

    def scrub(self, text):
        t = str(text)
        if self._key:
            t = t.replace(self._key, "***")
        return t

    def _retry(self, fn, what):
        last = None
        for attempt in range(1, RETRIES + 1):
            try:
                return fn()
            except xmlrpc.client.Fault as e:       # خطأ منطقي من Odoo: مفيش فايدة من إعادة المحاولة
                raise OdooError(self.scrub("خطأ من Odoo أثناء %s: %s" % (what, str(e.faultString).strip()[-350:])))
            except xmlrpc.client.ProtocolError as e:
                last = "HTTP %s" % e.errcode
                if e.errcode not in (429, 502, 503, 504):
                    raise OdooError("رد غير متوقع من السيرفر أثناء %s (%s)" % (what, last))
            except _TRANSIENT as e:
                last = "%s: %s" % (type(e).__name__, e)
            if attempt < RETRIES:
                time.sleep(RETRY_DELAY * attempt)
        raise OdooError(self.scrub("تعذّر الاتصال بـ Odoo أثناء %s بعد %d محاولات (%s)" % (what, RETRIES, last)))

    def authenticate(self):
        uid = self._retry(lambda: self._common.authenticate(self.db, self.login, self._key, {}), "تسجيل الدخول")
        if not uid:
            raise OdooError("فشل تسجيل الدخول لـ Odoo: راجع اسم قاعدة البيانات واسم المستخدم والـ API key.")
        self.uid = uid
        return uid

    def call(self, model, method, args, kw=None):
        if self.uid is None:
            self.authenticate()
        return self._retry(
            lambda: self._object.execute_kw(self.db, self.uid, self._key, model, method, args, kw or {}),
            "%s.%s" % (model, method))


def _labels(cl, paths, model0=MODEL):
    """نفس عناوين الأعمدة اللي بتظهر في Export اليدوي (بتدعم أي عمق مثل a/b/c)."""
    cache = {}

    def fields_of(model):
        if model not in cache:
            cache[model] = cl.call(model, "fields_get", [], {"attributes": ["string", "relation"]})
        return cache[model]

    out = []
    for p in paths:
        if p == ".id":
            out.append("ID")
            continue
        if p == "id":
            out.append("External ID")
            continue
        model, lab, parts = model0, [], p.split("/")
        for i, part in enumerate(parts):
            f = fields_of(model).get(part) if model else None
            if not f:
                lab.extend(parts[i:])
                break
            lab.append(f["string"])
            model = f.get("relation")
            if i < len(parts) - 1 and not model:
                lab.extend(parts[i + 1:])
                break
        out.append("/".join(lab))
    headers, seen = [], {}
    for h in out:
        seen[h] = seen.get(h, 0) + 1
        headers.append(h if seen[h] == 1 else "%s_%d" % (h, seen[h]))
    return headers


def _find_template(cl, model, tname):
    """بحث بالاسم بالظبط، ولو مفيش نجرّب نفس الاسم من غير حساسية لحالة الحروف (مثلاً payment RiB = Payment RIB)."""
    tname = str(tname).strip()
    for op, val in (("=", tname), ("=ilike", tname.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_"))):
        tm = cl.call("ir.exports", "search_read", [[("resource", "=", model), ("name", op, val)]],
                     {"fields": ["name", "export_fields"], "order": "id", "limit": 5})
        if tm:
            return tm
    return []


def _template_and_type(cl, bank, model=MODEL, type_ids=None, template=None):
    warns = []
    tname = template or bank
    tm = _find_template(cl, model, tname)
    if not tm:
        avail = cl.call("ir.exports", "search_read", [[("resource", "=", model)]], {"fields": ["name"], "order": "id", "limit": 30})
        names = " ، ".join(sorted({a["name"] for a in avail})) or "لا توجد قوالب أصلاً"
        raise OdooError("مفيش قالب تصدير (Export template) اسمه '%s' على %s. القوالب الموجودة على الموديل ده: %s. "
                        "اعمل قالب بالاسم ده في Odoo (Export ← Save template)، أو حدد اسم قالب موجود في Secrets تحت [templates]."
                        % (tname, model, names))
    if len(tm) > 1:
        warns.append("يوجد %d قوالب تصدير بنفس الاسم '%s' — اتستخدم الأقدم (id=%s). الأفضل تحذف المكرر." % (len(tm), tname, tm[0]["id"]))
    lines = cl.call("ir.exports.line", "read", [tm[0]["export_fields"]], {"fields": ["name"]})
    lines.sort(key=lambda l: l["id"])
    paths = [l["name"] for l in lines]
    if not paths:
        raise OdooError("قالب التصدير '%s' فاضي (مفيهوش حقول)." % tname)
    if type_ids:           # تحديد صريح من Secrets: [type_ids] SAB = [5]
        return paths, [int(x) for x in type_ids], warns
    tids = [t[0] for t in cl.call(TYPE_MODEL, "name_search", [bank], {"operator": "=", "limit": 20})]
    if not tids:
        raise OdooError("نوع المحفظة (Portfolio Type) '%s' غير موجود." % bank)
    if len(tids) > 1:
        warns.append("يوجد %d أنواع محفظة باسم '%s' — اتسحبت كلها." % (len(tids), bank))
    return paths, tids, warns


def _range_conds(df, date_from, date_to, tz):
    """شروط الفترة على حقل التاريخ. للحقول datetime بنحوّل حدود اليوم من توقيت الشركة لـ UTC زي ما Odoo بيخزّن."""
    out = []
    if not (date_from or date_to):
        return out
    d1 = dt.date.fromisoformat(date_from) if date_from else None
    d2 = dt.date.fromisoformat(date_to) if date_to else None
    if d1 and d2 and d1 > d2:
        raise OdooError("تاريخ البداية بعد تاريخ النهاية.")
    if df == "create_date":
        try:
            from zoneinfo import ZoneInfo
            z = ZoneInfo(tz or DEFAULT_TZ)
        except Exception:                                  # noqa: BLE001
            z = TZ
        utc = dt.timezone.utc
        if d1:
            out.append((df, ">=", dt.datetime.combine(d1, dt.time(0, 0), z).astimezone(utc).strftime("%Y-%m-%d %H:%M:%S")))
        if d2:
            out.append((df, "<=", dt.datetime.combine(d2, dt.time(23, 59, 59), z).astimezone(utc).strftime("%Y-%m-%d %H:%M:%S")))
    else:
        if d1:
            out.append((df, ">=", d1.isoformat()))
        if d2:
            out.append((df, "<=", d2.isoformat()))
    return out


def pull_bank(odoo, bank, limit=0, prune=True, progress=None, client=None, timeout=300,
              kind="pf", days=0, type_ids=None, tz=DEFAULT_TZ, template=None, date_from=None, date_to=None):
    """نفس خطوات التصدير اليدوي: فلتر Portfolio Type + قالب التصدير المحفوظ + export_data.
    kind: pf = المحفظة، pay = السدادات، act = النشاط. days: آخر كام يوم (للسدادات/النشاط)."""
    if kind not in KINDS:
        raise OdooError("نوع بيانات غير معروف: %s" % kind)
    spec = KINDS[kind]
    model = spec["model"]
    t0 = time.time()
    cl = client or OdooClient(odoo, timeout=timeout)
    cl.authenticate()
    paths, tids, warns = _template_and_type(cl, bank, model, type_ids, template)
    headers = _labels(cl, paths, model)
    w2, errs = check_columns(headers, kind)
    if errs:
        raise OdooError("قالب '%s' (%s) ناقص: %s. الأعمدة الموجودة: %s" % (bank, spec["ar"], " + ".join(errs), " | ".join(headers[:25])))
    warns += w2
    domain = [(TYPE_FIELD, "in", tids)]
    df = spec["date_field"]
    rng = ""
    if df and (date_from or date_to):                      # فترة محددة بتحل محل "آخر N يوم"
        domain += _range_conds(df, date_from, date_to, tz)
        rng = "%s → %s" % (date_from or "…", date_to or "…")
    elif days and df:
        since = (dt.datetime.now(TZ) - dt.timedelta(days=int(days))).strftime("%Y-%m-%d")
        domain.append((df, ">=", since + (" 00:00:00" if df == "create_date" else "")))
    kw = {"order": "id"}
    if limit:
        kw["limit"] = int(limit)
    ids = cl.call(model, "search", [domain], kw)
    total = len(ids)
    if total == 0:
        if kind == "pf":
            raise OdooError("مفيش أي سجلات للبنك '%s' (Portfolio Type) — اتأكد من الفلتر والصلاحيات." % bank)
        warns.append("مفيش %s للبنك %s في الفترة المحددة (%s)" % (spec["ar"], bank, rng or "آخر %s يوم" % (days or "كل")))
    keep = pick_columns(headers, prune and kind == "pf")
    cols = [headers[i] for i in keep]
    buf, n = io.BytesIO(), 0
    ctx = {"context": {"tz": tz}} if tz else {}
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=6) as gz:
        gz.write(('{"columns":' + json.dumps(cols, ensure_ascii=False) + ',"rows":[').encode("utf-8"))
        first = True
        for i in range(0, total, CHUNK):
            res = cl.call(model, "export_data", [ids[i:i + CHUNK], paths], ctx)
            datas = res.get("datas") if isinstance(res, dict) else None
            if datas is None:
                raise OdooError("رد غير متوقع من export_data")
            for row in datas:
                if len(row) != len(headers):
                    raise OdooError("عدد أعمدة الصف (%d) لا يطابق القالب (%d)" % (len(row), len(headers)))
                gz.write((("" if first else ",") + json.dumps([row[j] for j in keep], ensure_ascii=False)).encode("utf-8"))
                first = False
                n += 1
            if progress:
                progress(min(n, total), total)
        gz.write(b"]}")
    if n < total:
        raise OdooError("البيانات ناقصة: اتسحب %d صف من %d سجل. السحب اتلغى عشان ما تظهرش أرقام ناقصة." % (n, total))
    return {"b64": base64.b64encode(buf.getvalue()).decode("ascii"), "rows": n, "records": total,
            "columns": len(cols), "all_columns": len(headers), "kind": kind, "days": int(days or 0), "range": rng,
            "template": template or bank,
            "updated": dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M"),
            "seconds": round(time.time() - t0, 1), "warnings": warns, "limit": int(limit or 0)}


def diagnose(odoo, banks, type_ids_cfg=None, timeout=60, templates_cfg=None):
    """فحص يوضح أي Portfolio Types موجودة وأعدادها، وإزاي كل بنك بيتربط بيها، وقوالب كل نوع بيانات."""
    cl = OdooClient(odoo, timeout=timeout)
    cl.authenticate()
    types = cl.call(TYPE_MODEL, "search_read", [[]], {"fields": ["name"], "order": "id", "limit": 300})
    trows = []
    for t in types:
        cnt = cl.call(MODEL, "search_count", [[(TYPE_FIELD, "=", t["id"])]])
        trows.append({"id": t["id"], "name": t["name"], "records": cnt})
    banks_info, has_field = [], {}
    for b in banks:
        cfg_ids = [int(x) for x in ((type_ids_cfg or {}).get(b) or [])]
        matched = [t["id"] for t in types if t["name"] == b]
        use = cfg_ids or matched
        info = {"bank": b, "source": "Secrets [type_ids]" if cfg_ids else "اسم النوع = اسم البنك", "ids": use,
                "names": [t["name"] for t in types if t["id"] in use],
                "records": cl.call(MODEL, "search_count", [[(TYPE_FIELD, "in", use)]]) if use else 0}
        for k, spec in KINDS.items():
            tn = (templates_cfg or {}).get("%s_%s" % (k, b)) or b
            tm = _find_template(cl, spec["model"], tn)
            if spec["model"] not in has_field:
                try:
                    fg = cl.call(spec["model"], "fields_get", [], {"attributes": ["type"]})
                    has_field[spec["model"]] = TYPE_FIELD in fg
                except OdooError:
                    has_field[spec["model"]] = None
            hf = has_field[spec["model"]]
            info[k] = "%s%s" % ("✅ قالب «%s» بـ %d حقل" % (tn, len(tm[0]["export_fields"])) if tm else "❌ مفيش قالب باسم «%s»" % tn,
                                "" if hf else (" · ⚠️ الموديل مفيهوش حقل %s" % TYPE_FIELD if hf is False else " · ⚠️ تعذّر فحص الحقول"))
            if len(tm) > 1:
                info[k] += " · ⚠️ %d قوالب بنفس الاسم" % len(tm)
        banks_info.append(info)
    tpls = []
    for k, spec in KINDS.items():
        av = cl.call("ir.exports", "search_read", [[("resource", "=", spec["model"])]],
                     {"fields": ["name", "export_fields"], "order": "id", "limit": 60})
        tpls.append({"kind": k, "model": spec["model"], "ar": spec["ar"],
                     "templates": [{"name": a["name"], "fields": len(a["export_fields"])} for a in av]})
    return {"types": trows, "banks": banks_info, "templates": tpls}


def list_templates(odoo, timeout=60):
    """كل قوالب التصدير الموجودة على موديلات المحفظة والسدادات والنشاط (للاختيار من الواجهة)."""
    cl = OdooClient(odoo, timeout=timeout)
    cl.authenticate()
    out = {}
    for k, spec in KINDS.items():
        av = cl.call("ir.exports", "search_read", [[("resource", "=", spec["model"])]],
                     {"fields": ["name", "export_fields"], "order": "name", "limit": 300})
        best = {}
        for a in av:
            n = a["name"]
            best[n] = max(best.get(n, 0), len(a["export_fields"]))
        out[k] = [{"name": n, "fields": f} for n, f in sorted(best.items(), key=lambda x: x[0].lower())]
    return out


def preflight(odoo, banks, timeout=60):
    """فحص سريع بدون سحب بيانات: الاتصال + القوالب + أنواع المحفظة + عدد السجلات."""
    cl = OdooClient(odoo, timeout=timeout)
    uid = cl.authenticate()
    rows = []
    for b in banks:
        r = {"bank": b, "uid": uid, "ok": False, "details": ""}
        try:
            paths, tids, warns = _template_and_type(cl, b)
            headers = _labels(cl, paths)
            w2, errs = check_columns(headers)
            cnt = cl.call(MODEL, "search_count", [[(TYPE_FIELD, "in", tids)]])
            r.update(ok=not errs and cnt > 0, records=cnt, fields=len(headers),
                     details=" ; ".join(errs + warns + w2) or "تمام")
        except OdooError as e:
            r["details"] = str(e)
        rows.append(r)
    return rows


# ---------------------------------------------------------------- Hub (سحب في الخلفية + بيانات + audit)
class Hub:
    def __init__(self, pull_fn=None, backoff_seconds=300, manual_cooldown=60):
        self.lock = threading.RLock()
        self.data = {}      # (bank, limit) -> {"slot":..., "result":...}
        self.jobs = {}      # (bank, limit) -> dict
        self.audit_log = deque(maxlen=1000)
        self.fails = {}
        self._pull = pull_fn or pull_bank
        self._sem = threading.Semaphore(2)     # أقصى سحبين متزامنين على Odoo
        self.backoff_seconds = backoff_seconds
        self.manual_cooldown = manual_cooldown

    # ---- audit
    def audit(self, user, action, detail=""):
        row = (dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"), str(user), str(action), str(detail))
        with self.lock:
            self.audit_log.append(row)
        print("[audit] %s | %s | %s | %s" % row, flush=True)

    # ---- محاولات الدخول
    def locked_for(self, name):
        with self.lock:
            f = self.fails.get(norm_user(name), [0, 0])
            return max(0, int(f[1] - time.time()))

    def login_failed(self, name):
        with self.lock:
            k = norm_user(name)[:64]
            if len(self.fails) > 500:      # حماية الذاكرة من تخمين أسماء كتير
                self.fails.clear()
            f = self.fails.get(k, [0, 0])
            f[0] += 1
            if f[0] >= 5:
                f = [0, time.time() + 300]
            self.fails[k] = f
        self.audit(name or "?", "login_failed")

    def login_ok(self, name):
        with self.lock:
            self.fails.pop(norm_user(name), None)
        self.audit(name, "login")

    # ---- البيانات والمهام
    def entry(self, key):
        with self.lock:
            return self.data.get(key)

    def job(self, key):
        with self.lock:
            j = self.jobs.get(key)
            return dict(j) if j else {}

    def running(self, key):
        j = self.job(key)
        return j.get("state") == "running" and time.time() - j.get("t0", 0) < MAX_JOB_SECONDS

    def cooldown_left(self, key):
        j = self.job(key)
        if j.get("t1") and j.get("kind") != "auto":
            return max(0, int(self.manual_cooldown - (time.time() - j["t1"])))
        return 0

    def should_auto_start(self, key):
        """ما نعيدش المحاولة على Odoo كل ثانية لو السحب فشل قبل شوية."""
        j = self.job(key)
        if j.get("state") == "error" and time.time() - j.get("t1", 0) < self.backoff_seconds:
            return False
        return not self.running(key)

    def start(self, key, odoo, slot, who, prune=True, trigger="auto", days=0, type_ids=None, tz=DEFAULT_TZ, template=None,
              date_from=None, date_to=None):
        bank, limit = key[0], key[1]
        kind = key[2] if len(key) > 2 else "pf"
        with self.lock:
            if self.running(key):
                return False
            j = {"state": "running", "done": 0, "total": 0, "error": "", "by": who, "kind": trigger,
                 "t0": time.time(), "t1": 0}
            self.jobs[key] = j
        self.audit(who, "refresh_start", "%s/%s limit=%s trigger=%s" % (kind, bank, limit, trigger))
        threading.Thread(target=self._run, args=(key, j, odoo, slot, prune, days, type_ids, tz, template, date_from, date_to), daemon=True).start()
        return True

    def _run(self, key, j, odoo, slot, prune, days=0, type_ids=None, tz=DEFAULT_TZ, template=None,
             date_from=None, date_to=None):
        bank, limit = key[0], key[1]
        kind = key[2] if len(key) > 2 else "pf"

        def prog(n, total):
            j["done"], j["total"] = n, total

        try:
            with self._sem:
                res = self._pull(odoo, bank, limit=limit, prune=prune, progress=prog,
                                 kind=kind, days=days, type_ids=type_ids, tz=tz, template=template,
                                 date_from=date_from, date_to=date_to)
            with self.lock:
                self.data[key] = {"slot": slot, "result": res}
                custom = lambda k: bool((len(k) > 3 and k[3]) or (len(k) > 4 and k[4]))
                if custom(key):   # فترة أو قالب مخصص: نحتفظ بآخر اختيار بس لكل بنك/نوع
                    for k in [k for k in self.data if k[:3] == key[:3] and custom(k) and k != key]:
                        self.data.pop(k, None)
                if limit:   # عينة التجربة: نحتفظ بواحدة بس لكل بنك
                    for k in [k for k in self.data if k[0] == bank and k[1] and k != key and k[2:] == key[2:]]:
                        self.data.pop(k, None)
                j.update(state="done", error="", t1=time.time())
            self.audit(j["by"], "refresh_done", "%s/%s rows=%s sec=%s" % (kind, bank, res["rows"], res["seconds"]))
        except Exception as e:                       # noqa: BLE001 - أي خطأ لازم يتسجّل ويظهر
            msg = str(e) if isinstance(e, OdooError) else "خطأ غير متوقع: %s" % type(e).__name__
            if not isinstance(e, OdooError):
                traceback.print_exc()
            j.update(state="error", error=msg[-400:], t1=time.time())
            self.audit(j["by"], "refresh_failed", "%s/%s %s" % (kind, bank, msg[-200:]))

    def drop(self, key):
        with self.lock:
            self.data.pop(key, None)
