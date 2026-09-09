"""Email the summary (or an error) via Resend.

Usage: python scripts/notify.py --call calls/<dir> [--error "message"] [--cc a@b.com]
"""
from __future__ import annotations

import argparse
import html
import sys
from pathlib import Path

import resend

sys.path.insert(0, str(Path(__file__).parent))
from common import env, load_json  # noqa: E402


def md_to_html(md: str) -> str:
    out, in_table = [], False
    for line in md.splitlines():
        e = html.escape(line)
        if line.startswith("|"):
            if set(line.replace("|", "").strip()) <= {"-", " "}:
                continue  # separator row
            cells = [x.strip() for x in line.strip().strip("|").split("|")]
            tag = "td" if in_table else "th"
            if not in_table:
                out.append("<table style='border-collapse:collapse;margin:6px 0'>")
                in_table = True
            out.append("<tr>" + "".join(
                f"<{tag} style='border:1px solid #ddd;padding:4px 8px;text-align:left'>{html.escape(x)}</{tag}>" for x in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table>")
            in_table = False
        if line.startswith("# "):
            out.append(f"<h2>{e[2:]}</h2>")
        elif line.startswith("## "):
            out.append(f"<h3>{e[3:]}</h3>")
        elif line.startswith("- "):
            out.append(f"<li>{e[2:]}</li>")
        elif line.strip() == "":
            out.append("<br>")
        else:
            out.append(f"<p>{e}</p>")
    if in_table:
        out.append("</table>")
    body = "\n".join(out).replace("**", "")
    return f"<div style='font-family:-apple-system,Segoe UI,sans-serif;font-size:14px;line-height:1.5'>{body}</div>"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--call", required=True)
    ap.add_argument("--error", default=None)
    ap.add_argument("--cc", default=None)
    a = ap.parse_args()
    call = Path(a.call)
    meta = load_json(call / "meta.json", {}) or {}
    client, title, day = meta.get("client", "?"), meta.get("title") or "call", meta.get("date", "")

    resend.api_key = env("RESEND_API_KEY", required=True)
    to = [x.strip() for x in env("NOTIFY_TO", required=True).split(",")]
    cc = [a.cc] if a.cc else []
    if a.error:
        subject = f"[Call FAILED] {client} — {title} — {day}"
        body = f"<p>Pipeline failed.</p><pre>{html.escape(a.error)}</pre><p>Call dir: {html.escape(str(call))}</p>"
    else:
        subject = f"[Call] {client} — {title} — {day}"
        summ = (call / "summary.md").read_text(encoding="utf-8") if (call / "summary.md").exists() else "(no summary)"
        cost = (meta.get("cost") or {}).get("total_usd")
        body = md_to_html(summ) + (f"<p style='color:#888'>Run cost ~USD {cost}</p>" if cost is not None else "")
    payload = {"from": env("NOTIFY_FROM", "onboarding@resend.dev"), "to": to, "cc": cc, "subject": subject, "html": body}
    if not a.error:
        attachments = []
        for name in ("transcript.md", "summary.md"):
            fp = call / name
            if fp.exists():
                attachments.append({"filename": f"{day}-{client}-{name}", "content": list(fp.read_bytes())})
        if attachments:
            payload["attachments"] = attachments
    r = resend.Emails.send(payload)
    print("Sent", r)


if __name__ == "__main__":
    main()
