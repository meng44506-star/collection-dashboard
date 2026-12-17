# -*- coding: utf-8 -*-
"""طبقة HTTP صغيرة (بدون مكتبات خارجية) مع إخفاء المفاتيح من رسائل الخطأ."""
import json
import urllib.error
import urllib.parse
import urllib.request


class HttpError(Exception):
    def __init__(self, msg, status=0):
        super().__init__(msg)
        self.status = status


def _scrub(text, secrets):
    t = str(text)
    for s in secrets or ():
        if s and len(str(s)) > 3:
            t = t.replace(str(s), "***")
    return t


def call(method, url, headers=None, json_body=None, form=None, params=None, timeout=30, scrub=()):
    """بيرجّع (status, json|text|None). أي خطأ بيتحوّل لـ HttpError برسالة آمنة."""
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data, hdr = None, dict(headers or {})
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        hdr.setdefault("Content-Type", "application/json")
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        hdr.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=data, headers=hdr, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, status = r.read(), r.status
    except urllib.error.HTTPError as e:
        body = e.read()[:400].decode("utf-8", "replace")
        raise HttpError(_scrub("HTTP %d: %s" % (e.code, body), scrub), e.code)
    except (urllib.error.URLError, OSError) as e:
        raise HttpError(_scrub("تعذّر الاتصال: %s" % e, scrub), 0)
    if not raw:
        return status, None
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw.decode("utf-8", "replace")
