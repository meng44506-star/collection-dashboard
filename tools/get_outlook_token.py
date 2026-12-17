# -*- coding: utf-8 -*-
"""يجيب refresh token لحساب Outlook (مرة واحدة) عبر Device Code Flow.
التشغيل:  python tools/get_outlook_token.py <CLIENT_ID> [TENANT]
بعدها افتح الرابط واكتب الكود، وسجّل بحسابك. الناتج بتحطه في Secrets تحت [outlook] refresh_token."""
import sys
import time
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agents.http import call, HttpError  # noqa: E402
from agents.maryam import SCOPES  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    cid, tenant = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "common")
    base = "https://login.microsoftonline.com/%s/oauth2/v2.0" % tenant
    _, dc = call("POST", base + "/devicecode", form={"client_id": cid, "scope": SCOPES})
    print("\n%s\n" % dc["message"])
    end = time.time() + int(dc.get("expires_in", 900))
    while time.time() < end:
        time.sleep(int(dc.get("interval", 5)))
        try:
            _, tok = call("POST", base + "/token", form={"client_id": cid, "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                                                         "device_code": dc["device_code"]})
        except HttpError as e:
            if "authorization_pending" in str(e):
                continue
            print("فشل:", e)
            return 1
        print("\n✅ refresh_token (الصقه في Secrets تحت [outlook] ولا تشاركه مع حد):\n\n%s\n" % tok["refresh_token"])
        return 0
    print("انتهت المهلة.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
