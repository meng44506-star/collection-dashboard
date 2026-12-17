# -*- coding: utf-8 -*-
"""اتصال بـ Claude عبر Anthropic Messages API (HTTP مباشر)."""
import json
import re

from .http import call, HttpError

DEFAULT_MODEL = "claude-sonnet-5-5"


class LLMError(Exception):
    pass


class LLM:
    def __init__(self, api_key, model=DEFAULT_MODEL, base_url="https://api.anthropic.com", timeout=90):
        if not str(api_key or "").strip():
            raise LLMError("مفتاح Claude (anthropic.api_key) غير موجود في Secrets.")
        self.key, self.model, self.base, self.timeout = str(api_key).strip(), model or DEFAULT_MODEL, base_url.rstrip("/"), timeout

    def ask(self, system, user, max_tokens=1500):
        try:
            _, res = call("POST", self.base + "/v1/messages",
                          headers={"x-api-key": self.key, "anthropic-version": "2023-06-01"},
                          json_body={"model": self.model, "max_tokens": max_tokens, "system": system,
                                     "messages": [{"role": "user", "content": user}]},
                          timeout=self.timeout, scrub=(self.key,))
        except HttpError as e:
            raise LLMError("تعذّر الاتصال بـ Claude: %s" % e)
        if not isinstance(res, dict) or not res.get("content"):
            raise LLMError("رد غير متوقع من Claude.")
        return "".join(b.get("text", "") for b in res["content"] if isinstance(b, dict) and b.get("type") == "text").strip()

    def ask_json(self, system, user, max_tokens=2000):
        txt = self.ask(system + "\nأجب بـ JSON صالح فقط، من غير أي شرح أو علامات ```.", user, max_tokens)
        txt = re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.M).strip()
        try:
            return json.loads(txt)
        except ValueError:
            m = re.search(r"\{.*\}", txt, re.S)
            if m:
                try:
                    return json.loads(m.group(0))
                except ValueError:
                    pass
        raise LLMError("Claude رجّع رد مش بصيغة JSON.")
