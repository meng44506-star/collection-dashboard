# -*- coding: utf-8 -*-
"""المصمم — بيحلل شيت (Excel/CSV) ويطلّع شارتات احترافية: كل معلومة في شارت لوحدها + شرح وملخص، ويصدّرها PDF وExcel."""
import io
import re
import textwrap
import warnings
import datetime as dt

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                    # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages               # noqa: E402

try:                                                               # لتشكيل الحروف العربية في الشارتات
    import arabic_reshaper
    from bidi.algorithm import get_display
except Exception:                                                  # noqa: BLE001
    arabic_reshaper = None

INK, TEAL, GOLD, MUTED, BG = "#0b2a2c", "#0f766e", "#d4af37", "#64748b", "#ffffff"
PALETTE = ["#0f766e", "#d4af37", "#2563eb", "#e11d48", "#7c3aed", "#ea580c", "#059669", "#0891b2", "#9333ea", "#ca8a04"]
MEASURE_RX = re.compile(r"amount|total|value|net|sum|price|revenue|paid|payment|مبلغ|قيمة|إجمالي|اجمالي|سداد|صافي|مدفوع", re.I)


# matplotlib 3.11+ بتشكّل العربي بنفسها (libraqm)؛ لو شكّلناه إحنا كمان الحروف بتتعكس
NATIVE_SHAPING = "text.language" in matplotlib.rcParams


def ar(t):
    t = str(t)
    if arabic_reshaper and not NATIVE_SHAPING and re.search(r"[\u0600-\u06FF]", t):
        return get_display(arabic_reshaper.reshape(t))
    return t


def fnum(v, dec=None):
    if v is None or (isinstance(v, float) and (np.isnan(v) or np.isinf(v))):
        return "—"
    v = float(v)
    if dec is None:
        dec = 0 if abs(v) >= 100 else 2
    if abs(v) >= 1e9:
        return "%.2f مليار" % (v / 1e9)
    if abs(v) >= 1e6:
        return "%.2f مليون" % (v / 1e6)
    return format(round(v, dec), ",.%df" % dec)


# ---------------------------------------------------------------- قراءة وتنظيف
def list_sheets(data, name):
    if name.lower().endswith((".xlsx", ".xlsm", ".xls")):
        return pd.ExcelFile(io.BytesIO(data)).sheet_names
    return []


def read_table(data, name, sheet=None):
    if name.lower().endswith((".xlsx", ".xlsm", ".xls")):
        df = pd.read_excel(io.BytesIO(data), sheet_name=sheet if sheet is not None else 0)
    else:
        for enc in ("utf-8-sig", "cp1256", "latin1"):
            try:
                df = pd.read_csv(io.BytesIO(data), encoding=enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError("تعذّر قراءة الملف.")
    return clean(df)


def clean(df):
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all").dropna(axis=1, how="all")
    for c in df.columns:
        if not pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_datetime64_any_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c]):
            s = df[c].astype(str).str.replace(r"[,\s٬]", "", regex=True).str.replace("%", "", regex=False)
            num = pd.to_numeric(s, errors="coerce")
            if df[c].notna().sum() and num.notna().sum() >= 0.8 * df[c].notna().sum():
                df[c] = num
                continue
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                d = pd.to_datetime(df[c], errors="coerce")
            if df[c].notna().sum() and d.notna().sum() >= 0.8 * df[c].notna().sum():
                df[c] = d
    return df.reset_index(drop=True)


def classify(df):
    n = len(df)
    num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and df[c].nunique() > 2]
    date = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]
    cat = []
    for c in df.columns:
        if c in num or c in date:
            continue
        u = df[c].nunique()
        if 2 <= u <= 30 and u < max(3, 0.6 * n):
            cat.append(c)
    return {"num": num, "date": date, "cat": cat}


def pick_measure(df, num):
    for c in num:
        if MEASURE_RX.search(c):
            return c
    return num[0] if num else None


# ---------------------------------------------------------------- استخراج المعلومات (كل معلومة = شارت)
def build_insights(df, max_charts=8):
    k = classify(df)
    meas = pick_measure(df, k["num"])
    ins = []
    cats = sorted(k["cat"], key=lambda c: abs(df[c].nunique() - 8))[:3]

    def add(kind, title, labels, values, headline, explain, xl="", yl="", table=None):
        ins.append({"kind": kind, "title": title, "labels": [str(x) for x in labels], "values": [float(v) for v in values],
                    "headline": headline, "explain": explain, "x_label": xl, "y_label": yl,
                    "table": table if table is not None else pd.DataFrame({xl or "البند": labels, yl or "القيمة": values})})

    def by_cat(c):
        if meas:
            g = df.groupby(c)[meas].sum().sort_values(ascending=False)
            unit = "إجمالي %s" % meas
        else:
            g = df[c].value_counts()
            unit = "عدد السجلات"
        g = g[g > 0] if (g > 0).any() else g
        top = g.head(10)
        rest = g.iloc[10:].sum()
        if rest > 0:
            top = pd.concat([top, pd.Series({"أخرى": rest})])
        return top, g, unit

    if cats:
        c = cats[0]
        top, g, unit = by_cat(c)
        tot = g.sum() or 1
        ex = ["الأعلى: «%s» بقيمة %s (%.1f%% من الإجمالي)." % (g.index[0], fnum(g.iloc[0]), 100 * g.iloc[0] / tot)]
        if len(g) >= 3:
            ex.append("أعلى 3 بنود مجتمعين يمثلون %.1f%% من الإجمالي." % (100 * g.iloc[:3].sum() / tot))
        ex.append("الأقل: «%s» بقيمة %s." % (g.index[-1], fnum(g.iloc[-1])))
        add("bar", "توزيع %s حسب %s" % (unit, c), top.index, top.values, "%s: %s" % (g.index[0], fnum(g.iloc[0])), ex, c, unit)

    if k["date"] and (meas or True):
        dc = k["date"][0]
        s = df.dropna(subset=[dc]).set_index(dc)
        span = (s.index.max() - s.index.min()).days if len(s) else 0
        rule, rl = ("D", "يومياً") if span <= 62 else ("W", "أسبوعياً") if span <= 240 else ("MS", "شهرياً")
        ser = (s[meas].resample(rule).sum() if meas else s.iloc[:, 0].resample(rule).count())
        ser = ser[ser.index.notna()]
        if len(ser) >= 3:
            first, last = ser.iloc[0], ser.iloc[-1]
            ch = (last - first) / first * 100 if first else float("nan")
            peak = ser.idxmax()
            ex = ["أعلى فترة: %s بقيمة %s." % (peak.strftime("%Y-%m-%d"), fnum(ser.max())),
                  "المتوسط %s: %s، وآخر فترة %s." % (rl, fnum(ser.mean()), fnum(last))]
            if not np.isnan(ch):
                ex.append("التغيّر من أول فترة لآخر فترة: %+.1f%%." % ch)
            add("line", "الاتجاه الزمني (%s)" % rl, [d.strftime("%Y-%m-%d") for d in ser.index], ser.values,
                "ذروة: %s" % fnum(ser.max()), ex, dc, meas or "العدد")

    if len(cats) >= 2:
        c = cats[1]
        top, g, unit = by_cat(c)
        tot = g.sum() or 1
        small = g.head(6)
        lab = list(small.index) + (["أخرى"] if g.iloc[6:].sum() > 0 else [])
        val = list(small.values) + ([g.iloc[6:].sum()] if g.iloc[6:].sum() > 0 else [])
        add("donut", "حصة كل بند من %s (%s)" % (unit, c), lab, val, "%.0f%% لـ %s" % (100 * g.iloc[0] / tot, g.index[0]),
            ["«%s» يمثل أكبر حصة (%.1f%%)." % (g.index[0], 100 * g.iloc[0] / tot),
             "عدد البنود: %d." % len(g)], c, unit)

    if meas:
        v = df[meas].dropna()
        if len(v) >= 8:
            med, mean = v.median(), v.mean()
            skew = "مائل لليمين (قيم كبيرة قليلة ترفع المتوسط)" if mean > med * 1.15 else "متوازن نسبياً"
            hist, edges = np.histogram(v, bins=min(20, max(6, int(len(v) ** 0.5))))
            add("hist", "توزيع قيم %s" % meas, ["%s" % fnum(edges[i]) for i in range(len(hist))], hist,
                "متوسط %s" % fnum(mean),
                ["المتوسط %s والوسيط %s — التوزيع %s." % (fnum(mean), fnum(med), skew),
                 "أعلى قيمة %s وأقل قيمة %s." % (fnum(v.max()), fnum(v.min())),
                 "90%% من القيم أقل من %s." % fnum(v.quantile(.9))], "الشريحة", "عدد السجلات")

    if len(k["num"]) >= 2:
        cm = df[k["num"]].corr().abs()
        arr = cm.to_numpy(dtype=float, copy=True)
        np.fill_diagonal(arr, 0)
        a, b = np.unravel_index(np.nanargmax(arr), arr.shape)
        ca, cb = cm.index[a], cm.columns[b]
        r = df[[ca, cb]].dropna().corr().iloc[0, 1]
        if abs(r) >= 0.3:
            sub = df[[ca, cb]].dropna().head(400)
            add("scatter", "العلاقة بين %s و%s" % (ca, cb), sub[ca], sub[cb], "ارتباط %.2f" % r,
                ["معامل الارتباط %.2f — علاقة %s %s." % (r, "قوية" if abs(r) >= .7 else "متوسطة", "طردية" if r > 0 else "عكسية"),
                 "كل ما زادت %s %s %s." % (ca, "زادت" if r > 0 else "قلّت", cb)], ca, cb,
                table=sub.rename(columns={ca: ca, cb: cb}))

    if len(cats) >= 3:
        c = cats[2]
        top, g, unit = by_cat(c)
        tot = g.sum() or 1
        add("bar", "%s حسب %s" % (unit, c), top.index, top.values, "%s: %s" % (g.index[0], fnum(g.iloc[0])),
            ["الأعلى «%s» بنسبة %.1f%%." % (g.index[0], 100 * g.iloc[0] / tot)], c, unit)

    miss = df.isna().mean().sort_values(ascending=False)
    miss = miss[miss > 0].head(8)
    if len(miss):
        add("bar", "جودة البيانات: نسبة القيم الفاضية", miss.index, (miss * 100).values, "%.1f%% أعلى نسبة" % (miss.iloc[0] * 100),
            ["أكتر عمود فيه فراغات: «%s» (%.1f%%)." % (miss.index[0], miss.iloc[0] * 100), "راجع الأعمدة دي قبل الاعتماد على الأرقام."],
            "العمود", "نسبة الفراغ %")
    return ins[:max_charts]


def summary(df, ins, title="تقرير تحليل البيانات"):
    k = classify(df)
    meas = pick_measure(df, k["num"])
    kp = [("عدد السجلات", fnum(len(df))), ("عدد الأعمدة", fnum(len(df.columns)))]
    if meas:
        kp += [("إجمالي %s" % meas, fnum(df[meas].sum())), ("متوسط %s" % meas, fnum(df[meas].mean()))]
    return {"title": title, "kpis": kp[:4], "headlines": ["%s — %s" % (i["title"], i["headline"]) for i in ins],
            "date": dt.date.today().isoformat()}


# ---------------------------------------------------------------- الرسم
def _wrap(text, width=44):
    return textwrap.wrap(str(text), width=width) or [""]


def _page(i, total, title, brand="EJADA INTERNATIONAL BANK"):
    fig = plt.figure(figsize=(13.33, 7.5), facecolor=BG)
    fig.patches.append(plt.Rectangle((0, 0.93), 1, 0.07, transform=fig.transFigure, facecolor=INK, zorder=0))
    fig.patches.append(plt.Rectangle((0, 0.925), 1, 0.005, transform=fig.transFigure, facecolor=GOLD, zorder=1))
    fig.text(0.97, 0.965, ar(title), ha="right", va="center", color="white", fontsize=17, fontweight="bold")
    fig.text(0.03, 0.965, brand, ha="left", va="center", color=GOLD, fontsize=11, fontweight="bold")
    fig.text(0.5, 0.02, "%d / %d" % (i, total), ha="center", color=MUTED, fontsize=9)
    return fig


def draw_insight(ins, i, total):
    fig = _page(i, total, ins["title"])
    ax = fig.add_axes([0.06, 0.12, 0.55, 0.73])
    ax.set_facecolor("#f8fafc")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    L, V, kd = ins["labels"], ins["values"], ins["kind"]
    if kd == "bar":
        y = np.arange(len(L))[::-1]
        ax.barh(y, V, color=[PALETTE[0]] + [PALETTE[2]] * (len(L) - 1), height=.65)
        ax.set_yticks(y)
        ax.set_yticklabels([ar(x[:28]) for x in L], fontsize=10)
        for yy, vv in zip(y, V):
            ax.text(vv, yy, "  " + fnum(vv), va="center", fontsize=9, color=INK)
        ax.set_xlabel(ar(ins["y_label"]), fontsize=10, color=MUTED)
    elif kd == "line":
        ax.plot(range(len(L)), V, color=TEAL, linewidth=2.6, marker="o", markersize=4)
        ax.fill_between(range(len(L)), V, color=TEAL, alpha=.12)
        step = max(1, len(L) // 8)
        ax.set_xticks(range(0, len(L), step))
        ax.set_xticklabels([L[j] for j in range(0, len(L), step)], rotation=30, fontsize=9)
        ax.set_ylabel(ar(ins["y_label"]), fontsize=10, color=MUTED)
        ax.grid(axis="y", alpha=.25)
    elif kd == "donut":
        ax.set_facecolor(BG)
        w, _ = ax.pie(V, colors=PALETTE[:len(V)], startangle=90, wedgeprops={"width": .42, "edgecolor": "white"})
        tot = sum(V) or 1
        ax.legend(w, [ar("%s — %.1f%%" % (l[:24], 100 * v / tot)) for l, v in zip(L, V)], loc="center left", bbox_to_anchor=(1, .5), frameon=False, fontsize=10)
    elif kd == "hist":
        ax.bar(range(len(V)), V, color=PALETTE[2], width=.85)
        step = max(1, len(L) // 8)
        ax.set_xticks(range(0, len(L), step))
        ax.set_xticklabels([L[j] for j in range(0, len(L), step)], rotation=30, fontsize=9)
        ax.set_ylabel(ar("عدد السجلات"), fontsize=10, color=MUTED)
    elif kd == "scatter":
        ax.scatter(L_f(L), V, s=18, color=TEAL, alpha=.6)
        ax.set_xlabel(ar(ins["x_label"]), fontsize=10, color=MUTED)
        ax.set_ylabel(ar(ins["y_label"]), fontsize=10, color=MUTED)
        ax.grid(alpha=.25)
    # لوحة الشرح
    fig.patches.append(plt.Rectangle((0.64, 0.12), 0.33, 0.73, transform=fig.transFigure, facecolor="#f1f5f9", edgecolor="#e2e8f0", zorder=0))
    fig.text(0.955, 0.81, ar("أهم رقم"), ha="right", color=MUTED, fontsize=11)
    fig.text(0.955, 0.745, ar(ins["headline"]), ha="right", color=TEAL, fontsize=21, fontweight="bold")
    fig.text(0.955, 0.67, ar("الشرح والملخص"), ha="right", color=INK, fontsize=13, fontweight="bold")
    y = 0.62
    for b in ins["explain"]:
        for j, line in enumerate(_wrap(b, 40)):
            fig.text(0.955, y, ar(("• " if j == 0 else "  ") + line), ha="right", color="#334155", fontsize=11)
            y -= 0.038
        y -= 0.02
    return fig


def L_f(L):
    try:
        return [float(x) for x in L]
    except (TypeError, ValueError):
        return list(range(len(L)))


def draw_cover(sm, total):
    fig = plt.figure(figsize=(13.33, 7.5), facecolor=INK)
    fig.patches.append(plt.Rectangle((0.06, 0.58), 0.12, 0.006, transform=fig.transFigure, facecolor=GOLD))
    fig.text(0.94, 0.66, ar(sm["title"]), ha="right", color="white", fontsize=34, fontweight="bold")
    fig.text(0.94, 0.58, ar("تقرير تحليلي — %s" % sm["date"]), ha="right", color=GOLD, fontsize=16)
    fig.text(0.06, 0.93, "EJADA INTERNATIONAL BANK", ha="left", color=GOLD, fontsize=13, fontweight="bold")
    for n, (lab, val) in enumerate(sm["kpis"]):
        x = 0.94 - n * 0.22
        fig.patches.append(plt.Rectangle((x - 0.19, 0.22), 0.2, 0.2, transform=fig.transFigure, facecolor="#123f42", edgecolor=GOLD, linewidth=.8))
        fig.text(x - 0.01, 0.35, ar(val), ha="right", color="white", fontsize=19, fontweight="bold")
        fig.text(x - 0.01, 0.27, ar(lab[:22]), ha="right", color="#9cc9c4", fontsize=10)
    return fig


def draw_summary(sm, total):
    fig = _page(total, total, "الخلاصة التنفيذية")
    y = 0.84
    for h in sm["headlines"]:
        for j, line in enumerate(_wrap(h, 95)):
            fig.text(0.95, y, ar(("◆ " if j == 0 else "   ") + line), ha="right", color=INK, fontsize=13)
            y -= 0.05
        y -= 0.01
    return fig


def make_pdf(df, ins, title="تقرير تحليل البيانات"):
    sm = summary(df, ins, title)
    total = len(ins) + 2
    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        for fig in [draw_cover(sm, total)] + [draw_insight(x, n + 2, total) for n, x in enumerate(ins)] + [draw_summary(sm, total)]:
            pdf.savefig(fig)
            plt.close(fig)
    return buf.getvalue()


def png_of(ins, i, total):  # noqa: E302
    fig = draw_insight(ins, i, total)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=90)
    plt.close(fig)
    return buf.getvalue()


# ---------------------------------------------------------------- Excel
def make_excel(df, ins, title="تقرير تحليل البيانات"):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, LineChart, PieChart, ScatterChart, Reference, Series
    from openpyxl.styles import Font, PatternFill, Alignment
    sm = summary(df, ins, title)
    wb = Workbook()
    ws = wb.active
    ws.title = "الملخص"
    ws.sheet_view.rightToLeft = True
    ws["A1"], ws["A1"].font = title, Font(size=18, bold=True, color="0F766E")
    ws["A2"] = "EJADA INTERNATIONAL BANK — %s" % sm["date"]
    r = 4
    for lab, val in sm["kpis"]:
        ws.cell(r, 1, lab).font = Font(bold=True)
        ws.cell(r, 2, val)
        r += 1
    r += 1
    ws.cell(r, 1, "أهم النتائج").font = Font(size=14, bold=True)
    r += 1
    for i in ins:
        ws.cell(r, 1, i["title"]).font = Font(bold=True)
        ws.cell(r, 2, i["headline"])
        ws.cell(r, 3, " | ".join(i["explain"]))
        r += 1
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 42, 24, 100
    wd = wb.create_sheet("البيانات")
    wd.sheet_view.rightToLeft = True
    wd.append(list(df.columns))
    for c in wd[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0F766E")
    for row in df.head(100000).itertuples(index=False):
        wd.append([None if (isinstance(v, float) and np.isnan(v)) else (v.to_pydatetime() if isinstance(v, pd.Timestamp) else v) for v in row])
    wa = wb.create_sheet("التحليلات")
    wa.sheet_view.rightToLeft = True
    row = 1
    for n, i in enumerate(ins):
        wa.cell(row, 1, "%d) %s" % (n + 1, i["title"])).font = Font(size=13, bold=True, color="0F766E")
        t = i["table"]
        wa.cell(row + 1, 1, str(t.columns[0]))
        wa.cell(row + 1, 2, str(t.columns[1]))
        for j, (a, b) in enumerate(zip(t.iloc[:, 0], t.iloc[:, 1])):
            wa.cell(row + 2 + j, 1, a if not isinstance(a, (np.generic, pd.Timestamp)) else str(a))
            wa.cell(row + 2 + j, 2, float(b))
        n_rows = len(t)
        if i["kind"] == "line":
            ch = LineChart()
        elif i["kind"] == "donut":
            ch = PieChart()
        elif i["kind"] == "scatter":
            ch = ScatterChart()
        else:
            ch = BarChart()
            ch.type = "bar" if i["kind"] == "bar" else "col"
        ch.title, ch.height, ch.width = i["title"], 8, 16
        data = Reference(wa, min_col=2, min_row=row + 1, max_row=row + 1 + n_rows)
        cats = Reference(wa, min_col=1, min_row=row + 2, max_row=row + 1 + n_rows)
        if i["kind"] == "scatter":
            s = Series(Reference(wa, min_col=2, min_row=row + 2, max_row=row + 1 + n_rows), Reference(wa, min_col=1, min_row=row + 2, max_row=row + 1 + n_rows))
            s.marker.symbol, s.graphicalProperties.line.noFill = "circle", True
            ch.series.append(s)
        else:
            ch.add_data(data, titles_from_data=True)
            ch.set_categories(cats)
        wa.add_chart(ch, "D%d" % row)
        wa.cell(row + 2, 10).value = None
        for j, b in enumerate(i["explain"]):
            wa.cell(row + 2 + n_rows + 1 + j, 1, "• " + b)
        row += max(n_rows + len(i["explain"]) + 6, 20)
    wa.column_dimensions["A"].width, wa.column_dimensions["B"].width = 34, 18
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def polish(llm, ins):
    """اختياري: Claude يحسّن صياغة الشرح من غير ما يغيّر الأرقام."""
    if llm is None:
        return ins
    for i in ins:
        try:
            res = llm.ask_json("أنت محلل بيانات. أعد صياغة نقاط الشرح بالعربية بشكل احترافي ومختصر، وحافظ على الأرقام كما هي بالضبط. "
                               "أجب بـ JSON: {\"explain\": [\"...\"]}", "العنوان: %s\nالنقاط: %s" % (i["title"], i["explain"]), 600)
            new = [str(x) for x in res.get("explain", []) if str(x).strip()]
            if new:
                i["explain"] = new[:5]
        except Exception:                                          # noqa: BLE001
            pass
    return ins
