"""공지문. 정산표의 결과로 notice.html과 채팅방에 붙여 넣을 짧은 글을 만든다.

금액은 settlement.py가 계산한 값을 그대로 쓰고 여기서 다시 계산하지 않는다. 계좌번호와 PIN은 넣지 않는다.
"""

from html import escape

from features import settlement

FILE_NAME = "notice.html"

PAGE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} 정산 안내</title>
<style>
body {{ margin: 0; padding: 24px 16px; background: #F4F6F8; color: #2B2620; line-height: 1.6;
       font-family: -apple-system, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif; }}
main {{ max-width: 420px; margin: 0 auto; padding: 24px 20px; background: #FFFDF6; border-top: 4px solid #3F74A8; }}
h1 {{ margin: 0; font-size: 20px; text-align: center; }}
h2 {{ margin: 20px 0 4px; font-size: 15px; }}
p {{ margin: 4px 0; }}
.when {{ text-align: center; }}
.small {{ color: #6B6152; font-size: 13px; }}
table {{ width: 100%; border-collapse: collapse; }}
td {{ padding: 6px 0; border-top: 1px dashed #CFC3A8; vertical-align: top; overflow-wrap: anywhere; }}
td:last-child {{ text-align: right; white-space: nowrap; }}
.total td {{ font-weight: bold; }}
</style>
</head>
<body>
<main>
<h1>{title} 정산 안내</h1>
<p class="when small">{when}</p>
<h2>쓴 돈</h2>
<table>
{spent}
<tr class="total"><td>낼 돈 합계</td><td>{charged}</td></tr>
</table>
<h2>보낼 돈</h2>
<table>
{dues}
</table>
<p>{ask}</p>
{note}</main>
</body>
</html>
"""


def won(amount):
    return f"{amount:,}원"


def _parts(data):
    """공지문에 넣을 값. data는 settlement.table()이 돌려준 "ready" 결과다."""
    result, total = data["settlement"], data["totals"]
    rounded = total["charged"] != sum(e["total_amount"] for e in result["expenses"])
    return {
        "title": result["title"] or "모임",
        "when": " · ".join(v for v in (result["confirmed_time"], result["confirmed_place"]) if v),
        "expenses": result["expenses"],
        "charged": won(total["charged"]),
        # 총무 본인과 낼 돈이 없는 사람은 뺀다
        "dues": [(m["name"], won(m["total_due"])) for m in result["member_summary"]
                 if m["name"] != result["organizer"] and m["total_due"]],
        "ask": f"{result['organizer']}에게 보내 주세요.",
        "note": "1인당 금액은 1원 단위로 올려서, 합계가 쓴 돈보다 조금 클 수 있습니다." if rounded else "",
    }


def text(data):
    """채팅방에 붙여 넣을 짧은 글."""
    p = _parts(data)
    lines = [f"[{p['title']}] 정산 안내", p["when"], "", "■ 쓴 돈"]
    lines += [f"- {e['item']} {won(e['total_amount'])} ({len(e['targets'])}명, 1인당 {won(e['per_person_amount'])})"
              for e in p["expenses"]]
    lines += [f"낼 돈 합계 {p['charged']}", "", "■ 보낼 돈"]
    lines += [f"- {name} {due}" for name, due in p["dues"]]
    lines += ["", p["ask"], p["note"]]
    return "\n".join(lines).strip() + "\n"


def page(data):
    """notice.html의 내용. 이름과 사용처는 사람이 적은 글이므로 태그로 읽히지 않게 바꿔 넣는다."""
    p = _parts(data)
    spent = "\n".join(
        f"<tr><td>{escape(e['item'])}<br><span class=\"small\">{escape(', '.join(e['targets']))}"
        f" · 1인당 {won(e['per_person_amount'])}</span></td><td>{won(e['total_amount'])}</td></tr>" for e in p["expenses"])
    dues = "\n".join(f"<tr><td>{escape(name)}</td><td>{due}</td></tr>" for name, due in p["dues"])
    return PAGE.format(title=escape(str(p["title"])), when=escape(p["when"]), spent=spent, charged=p["charged"], dues=dues,
                       ask=escape(p["ask"]), note=f"<p class=\"small\">{p['note']}</p>\n" if p["note"] else "")


def save(workspace):
    """지금 정산표로 notice.html을 새로 쓰고 공지문을 돌려준다.

    정산표가 없거나 계산하지 못하면 옛 금액이 남지 않게 notice.html을 지우고, 정산표의 상태를 그대로 돌려준다.
    """
    data, path = settlement.table(workspace), workspace / FILE_NAME
    if data["state"] != "ready":
        path.unlink(missing_ok=True)
        return {key: data[key] for key in ("state", "message") if key in data}
    html = page(data)
    draft = path.with_suffix(".tmp")   # 쓰다 멈춰도 반쪽 파일이 남지 않게, 다 쓴 뒤 바꾼다
    draft.write_text(html, encoding="utf-8")
    draft.replace(path)
    return {"state": "ready", "text": text(data), "html": html}
