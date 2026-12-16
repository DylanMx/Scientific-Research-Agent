"""Approved projections. Figures are derived from the canonical table on every export."""

import json
import math
import html
import os
import uuid
import re
from .contracts import require, sha

ERR = "relative_l2"
TIME = "runtime_seconds"


def package(rows, facts, synthetic):
    origin = "SYNTHETIC" if synthetic else "MEASURED_NUMERICAL"
    require(all(r["data_origin"] == origin for r in rows), "ORIGIN")
    keys = [m["metric"] for m in facts["metrics"]] if synthetic else [ERR]
    return dict(
        origin=origin,
        version=rows[0]["dataset_version"],
        records=[r["record_id"] for r in rows],
        record_digests=[r["record_digest"] for r in rows],
        facts=facts,
        table=[
            {
                k: r[k]
                for k in (
                    "record_id",
                    "parameters",
                    "case_id",
                    "geometry",
                    "seed",
                    "method",
                    "method_version",
                    "status",
                    "hardware_id",
                    "protocol_id",
                    "source_id",
                    "precision",
                    "threads",
                    "timing",
                    *keys,
                )
            }
            for r in rows
        ],
        limitations="合成对照，仅演示计算。耗时比不能证明算法加速。"
        if synthetic
        else "单位方形光滑制造解与五点差分。局部阶只描述表内网格，不外推到任意方程。",
    )


def chart(base):
    rows = base["table"]
    measured = base["origin"] == "MEASURED_NUMERICAL"
    keys = [k for k in (ERR, TIME) if k in rows[0]]
    h = 240 * len(keys) + 32
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 660 {h}" width="660" height="{h}" role="img" aria-label="Recorded values"><rect width="100%" height="100%" fill="white"/><g font-family="Arial" font-size="13" fill="#183958">'
    ]

    def label(x, y, s):
        parts.append(f'<text x="{x}" y="{y}">{html.escape(str(s))}</text>')

    for j, k in enumerate(keys):
        bottom = 190 + j * 240
        vals = [r[k]["value"] if r["status"] == "ok" else None for r in rows]
        require(
            all(v is None or math.isfinite(v) and 0 <= v <= 1e15 for v in vals),
            "NUMERIC_RANGE",
        )
        xs = [r["parameters"]["h"] if measured else i for i, r in enumerate(rows)]
        scale = max([v for v in vals if v is not None] or [0]) or 1
        label(
            40,
            bottom - 164,
            f"{k} [{'ratio' if k == ERR else 's'}]   /   {base['origin']}   /   {base['version']}",
        )
        parts.append(
            f'<path d="M94 {bottom - 140}v140h515" stroke="#8498a6" fill="none"/>'
        )
        label(12, bottom - 134, f"{scale:.4g}")
        label(67, bottom, "0")
        label(285, bottom + 43, "h (unit square)" if measured else "Record ID")
        dots = []
        for x, v, row in zip(xs, vals, rows):
            px = 144 + 410 * (x - min(xs)) / (max(xs) - min(xs))
            label(px - 29, bottom + 21, str(x) if measured else row["record_id"])
            if v is None:
                label(px - 16, bottom - 8, "N/A")
                continue
            y = bottom - 132 * v / scale
            dots.append(f"{px:.2f},{y:.2f}")
            parts.append(f'<circle cx="{px}" cy="{y}" r="5" fill="#00897b"/>')
            label(px - 27, y - 10, f"{v:.4g}")
        if measured:
            parts.append(
                '<polyline stroke="#00897b" fill="none" points="'
                + " ".join(dots)
                + '"/>'
            )
    label(
        40, h - 8, "Source: " + ", ".join(base["records"]) + " | markers = observations"
    )
    return ("".join(parts) + "</g></svg>").encode()


def render(obj, fmt):
    b = obj["facts"]
    svg = chart(b)
    require(sha(svg) == b["plot"]["svg_sha256"], "ARTIFACT_MISMATCH")
    if fmt == "json":
        return json.dumps(obj, ensure_ascii=False, indent=2)
    is_html = fmt == "html"

    def esc(value):
        s = html.escape(str(value)).replace("\n", " ")
        return s if is_html else re.sub(r"([\\|*_\[\]()!#])", r"\\\1", s)

    rows = b["table"]
    keys = [k for k in (ERR, TIME) if k in rows[0]]
    title = b["title"] + " · " + b["version"] + " · " + b["origin"]
    body = [
        '<!doctype html><html lang="zh"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>'
        + esc(title)
        + "</title><style>body{max-width:1060px;margin:4% auto;padding:0 3%;font:16px/1.65 system-ui;color:#173751;overflow-wrap:anywhere}h2{color:#007469}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:8px;border-bottom:1px solid #bbcfd3;text-align:left}th{background:#edf6f5}svg{max-width:100%;height:auto}</style><main><h1>"
        + esc(title)
        + "</h1>"
        if is_html
        else "# " + esc(title)
    ]

    def p(s, tag="p"):
        body.append(
            f"<{tag}>" + esc(s) + f"</{tag}>"
            if is_html
            else ("## " if tag == "h2" else "") + esc(s)
        )

    p("已批准 · 共 " + str(len(rows)) + " 条记录。" + b["limitations"])
    if "approval" in obj:
        from datetime import datetime, timezone

        a = obj["approval"]
        p(
            "批准时间 "
            + datetime.fromtimestamp(a["accepted_at"], timezone.utc).isoformat()
            + " · 内容摘要 "
            + a["digest"]
            + " · 授权回执 "
            + a["proof"]
        )
    p("结果与可比性", "h2")
    facts = b["facts"]
    if "orders" in facts:
        p(
            "同方法、同协议。按粗细步长与相对误差的对数比估阶。相邻局部阶依次为 "
            + ", ".join(f"{x:.6f}" for x in facts["orders"])
        )
    else:
        for m in facts["metrics"]:
            label = (
                "误差下降 (基准−候选)/基准"
                if m["metric"] == ERR
                else "耗时比 基准/候选"
            )
            p(
                label
                + " · "
                + (
                    m["value"] + m["unit"]
                    if m["comparable"]
                    else "不可比 · " + ", ".join(m["reasons"])
                )
            )
    p("实验参数与观测", "h2")
    table = [
        ["记录", "方法", "seed", "n", "h", "幅度", "阶数"]
        + [k + " (" + rows[0][k]["unit"] + ")" for k in keys]
    ]
    for r in rows:
        table.append(
            [
                r["record_id"],
                r["method"],
                r["seed"],
                *[r["parameters"][k] for k in ("n", "h", "amplitude", "degree")],
                *[r[k]["value"] if r["status"] == "ok" else None for k in keys],
            ]
        )
    lines = []
    for i, line in enumerate(table):
        cells = [esc(v if v is not None else "—") for v in line]
        tag = "td" if i else "th"
        lines.append(
            "<tr>" + "".join(f"<{tag}>{v}</{tag}>" for v in cells) + "</tr>"
            if is_html
            else "| " + " | ".join(cells) + " |"
        )
        if not i and not is_html:
            lines.append("|" + "---|" * len(line))
    body.append(
        ("<table>" if is_html else "")
        + "\n".join(lines)
        + ("</table>" if is_html else "")
    )
    body.append(svg.decode())
    p("来源与复核", "h2")
    for r, d in zip(rows, b["record_digests"]):
        p(
            " · ".join(
                str(r[k])
                for k in (
                    "record_id",
                    "case_id",
                    "geometry",
                    "protocol_id",
                    "hardware_id",
                    "source_id",
                )
            )
            + " · SHA256 "
            + d
        )
        for k in keys:
            p(k + " · " + r[k]["definition"] + " · " + r[k]["aggregation"])
    if b["source"]:
        s = b["source"]
        p(
            f"{s['doc']} {s['version']} · {s['anchor']} [{s['start']},{s['end']}) · {s['id']}"
        )
        p(s["text"])
    p("执行回执 " + " / ".join(obj["refs"]))
    p("SVG SHA256 " + b["plot"]["svg_sha256"])
    if is_html:
        body.append("</main></html>")
    return "\n\n".join(body)


def publish(path, raw):
    # 同目录临时文件与独占硬链接。已有文件只可复用相同字节。
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(uuid.uuid4().hex + ".tmp")
    with temp.open("xb") as f:
        f.write(raw)
    try:
        try:
            os.link(temp, path)
        except FileExistsError:
            require(
                not path.is_symlink() and path.read_bytes() == raw, "EXPORT_CONFLICT"
            )
    finally:
        temp.unlink()
