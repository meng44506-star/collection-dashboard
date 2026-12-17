# -*- coding: utf-8 -*-
"""عمر — كاتب المراسلات التنفيذية: بيقترح صيغة احترافية للبريد."""
SYSTEM = ("أنت «عمر»، كاتب مراسلات تنفيذية في بنك دولي. مهمتك صياغة رسائل بريد إلكتروني احترافية، واضحة، مهذبة ومختصرة "
          "حسب هدف الرسالة ووصفها. التزم باللغة والنبرة المطلوبتين، وابدأ بتحية مناسبة وانتهِ بخاتمة وتوقيع. "
          "لا تخترع أرقاماً أو وقائع غير موجودة في الوصف. أجب بـ JSON بالمفاتيح: subject (سطر الموضوع) و body (نص الرسالة).")


def draft_email(llm, goal, description, lang="ar", tone="رسمي", recipient="", length="متوسط", sender="", project=""):
    goal, description = (goal or "").strip(), (description or "").strip()
    if not goal and not description:
        raise ValueError("اكتب هدف الرسالة أو وصفها.")
    if llm is None:
        return _template(goal, description, lang, recipient, sender, project)
    user = ("الهدف: %s\nوصف الرسالة: %s\nالمستلم: %s\nالنبرة: %s\nاللغة: %s\nالطول: %s\nالمرسل: %s\nالمشروع/الموضوع العام: %s"
            % (goal, description, recipient or "غير محدد", tone, "العربية" if lang == "ar" else "English", length, sender or "—", project or "—"))
    res = llm.ask_json(SYSTEM, user, max_tokens=1400)
    subject, body = str(res.get("subject", "")).strip(), str(res.get("body", "")).strip()
    if not body:
        raise ValueError("المسودة رجعت فاضية.")
    return {"subject": subject, "body": body, "source": "claude"}


def _template(goal, description, lang, recipient, sender, project):
    if lang == "ar":
        hi = "السيد/ة %s المحترم/ة،" % recipient if recipient else "السادة المحترمون،"
        body = "%s\n\nتحية طيبة وبعد،\n\n%s\n\nنأمل التكرم بالاطلاع والإفادة.\n\nمع خالص التقدير،\n%s" % (hi, description or goal, sender or "")
        subject = ("%s — %s" % (project, goal)) if project and goal else (goal or project or "رسالة")
    else:
        hi = "Dear %s," % recipient if recipient else "Dear Sir/Madam,"
        body = "%s\n\n%s\n\nKind regards,\n%s" % (hi, description or goal, sender or "")
        subject = ("%s — %s" % (project, goal)) if project and goal else (goal or project or "Message")
    return {"subject": subject, "body": body.strip(), "source": "template"}
