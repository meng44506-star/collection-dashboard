# -*- coding: utf-8 -*-
"""شغّله على جهازك:  python make_user.py
بيطبع بلوك تلزقه في Streamlit Secrets (كلمة المرور نفسها مش بتتخزن)."""
import getpass

import core

name = input("اسم المستخدم (إنجليزي صغير): ").strip()
pw = getpass.getpass("كلمة المرور (%d حروف على الأقل): " % core.MIN_PW_LEN)
admin = input("مدير؟ (كل البنوك + إدارة) [y/N]: ").strip().lower() == "y"
banks = ["*"] if admin else [b.strip() for b in input("البنوك المسموحة (مثال RIB,SAB): ").split(",") if b.strip()]
can = True if admin else input("يسمح بالتحديث اليدوي؟ [Y/n]: ").strip().lower() != "n"
print("\n# ---- الصق ده في Streamlit Secrets ----")
print(core.build_user_block(name, pw, banks, admin=admin, can_refresh=can))
