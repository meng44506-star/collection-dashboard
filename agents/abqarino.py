# -*- coding: utf-8 -*-
"""عبقرينو — مهندس الأتمتة: بيحوّل وصفك لخطة أتمتة + ملف GitHub Actions + سكربت جاهز للتعديل."""
import re

SYSTEM = ("أنت «عبقرينو»، مهندس أتمتة في بنك دولي. تحوّل طلب المستخدم لخطة أتمتة عملية قابلة للتنفيذ على GitHub Actions/Python. "
          "كن محدداً وواقعياً، ولا تفترض صلاحيات غير مذكورة. أجب بـ JSON بالمفاتيح: "
          "title (عنوان قصير), summary (ملخص), trigger {type: schedule|manual|webhook|event, detail, cron (5 حقول UTC أو فاضي)}, "
          "steps [{n, action, system, details}], required_access [قائمة صلاحيات/مفاتيح مطلوبة], risks [مخاطر وملاحظات], effort (سهل|متوسط|صعب).")


def _slug(t):
    s = re.sub(r"[^a-z0-9]+", "_", (t or "").lower()).strip("_")
    return s[:40] or "automation"


def valid_cron(c):
    return bool(re.fullmatch(r"\s*(\S+\s+){4}\S+\s*", c or ""))


def plan_automation(llm, request):
    request = (request or "").strip()
    if not request:
        raise ValueError("اكتب الأتمتة اللي عايزها.")
    if llm is None:
        return {"title": request[:60], "summary": request, "source": "template",
                "trigger": {"type": "manual", "detail": "تشغيل يدوي", "cron": ""},
                "steps": [{"n": 1, "action": request, "system": "—", "details": "فعّل مفتاح Claude في Secrets لتحصل على خطة تفصيلية."}],
                "required_access": [], "risks": ["الخطة مبدئية لأن مفتاح Claude غير مفعّل."], "effort": "غير محدد"}
    p = llm.ask_json(SYSTEM, "طلب الأتمتة:\n" + request, max_tokens=2200)
    p.setdefault("steps", [])
    p.setdefault("required_access", [])
    p.setdefault("risks", [])
    t = p.setdefault("trigger", {})
    t.setdefault("type", "manual")
    p["source"] = "claude"
    return p


def workflow_yaml(plan):
    slug = _slug(plan.get("title"))
    cron = ((plan.get("trigger") or {}).get("cron") or "").strip()
    on = ["  workflow_dispatch:"]
    if valid_cron(cron):
        on.insert(0, "  schedule:\n    - cron: '%s'" % cron.replace("'", ""))
    envs = "\n".join("          # %s" % a for a in (plan.get("required_access") or [])[:8]) or "          # أضف مفاتيحك هنا من GitHub Secrets"
    return ("name: %s\non:\n%s\njobs:\n  run:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - uses: actions/checkout@v4\n      - uses: actions/setup-python@v5\n        with:\n          python-version: '3.11'\n"
            "      - name: تشغيل الأتمتة\n        run: python automations/%s.py\n        env:\n%s\n"
            % ((plan.get("title") or slug).replace("\n", " "), "\n".join(on), slug, envs))


def script_stub(plan):
    lines = ['# -*- coding: utf-8 -*-', '"""%s\n%s"""' % (plan.get("title", ""), plan.get("summary", "")), "import os", "", ""]
    names = []
    for s in plan.get("steps", []):
        fn = "step_%s" % s.get("n", len(names) + 1)
        names.append(fn)
        lines += ["def %s():" % fn, '    """%s — %s"""' % (s.get("action", ""), s.get("system", "")),
                  "    # %s" % str(s.get("details", "")).replace("\n", " "), "    raise NotImplementedError('اكتب تنفيذ الخطوة دي')", "", ""]
    lines += ["def main():"] + ["    %s()" % n for n in names] + ["    pass", "", "", "if __name__ == '__main__':", "    main()", ""]
    return "\n".join(lines)
