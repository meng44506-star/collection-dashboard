# -*- coding: utf-8 -*-
"""تخزين ملفات JSON صغيرة (جدولة/حالة) جوه ريبو GitHub عبر Contents API."""
import base64
import json

from .http import call, HttpError


class StoreError(Exception):
    pass


class GitHubStore:
    def __init__(self, token, repo, branch="master", api="https://api.github.com", timeout=20):
        if not (token and repo):
            raise StoreError("إعدادات github_store ناقصة (token / repo).")
        self.t, self.repo, self.branch, self.api, self.timeout = token, repo, branch, api.rstrip("/"), timeout

    def _h(self):
        return {"Authorization": "Bearer " + self.t, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}

    def get(self, path):
        try:
            _, r = call("GET", "%s/repos/%s/contents/%s" % (self.api, self.repo, path), headers=self._h(),
                        params={"ref": self.branch}, timeout=self.timeout, scrub=(self.t,))
        except HttpError as e:
            if e.status == 404:
                return None, None
            raise StoreError("تعذّر قراءة %s: %s" % (path, e))
        data = json.loads(base64.b64decode(r["content"]).decode("utf-8") or "null")
        return data, r["sha"]

    def put(self, path, data, sha, message):
        body = {"message": message, "branch": self.branch,
                "content": base64.b64encode(json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")).decode()}
        if sha:
            body["sha"] = sha
        try:
            call("PUT", "%s/repos/%s/contents/%s" % (self.api, self.repo, path), headers=self._h(), json_body=body,
                 timeout=self.timeout, scrub=(self.t,))
        except HttpError as e:
            raise StoreError("تعذّر حفظ %s: %s" % (path, e))

    def update(self, path, fn, default, message="update", retries=3):
        """قراءة ← تعديل ← كتابة، مع إعادة المحاولة لو حصل تعارض."""
        last = None
        for _ in range(retries):
            data, sha = self.get(path)
            new = fn(data if data is not None else default)
            try:
                self.put(path, new, sha, message)
                return new
            except StoreError as e:
                last = e
                if "409" not in str(e) and "422" not in str(e):
                    raise
        raise last
