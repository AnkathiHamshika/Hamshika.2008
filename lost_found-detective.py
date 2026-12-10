from flask import Flask, request, redirect, url_for, render_template_string, flash
import sqlite3, os, re
from datetime import date
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "change-this-demo-secret"
DB = "lost_found.db"
UPLOAD_FOLDER = os.path.join("static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

PAGE = """
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lost & Found Detective</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:Arial,sans-serif;background:#f3f6fb;color:#172033}
header{background:#152746;color:white;padding:22px max(5%,calc((100% - 1050px)/2))}
header h1{margin:0;font-size:25px}header p{margin:7px 0 0;color:#d7e2f2}
main{max-width:1050px;margin:28px auto;padding:0 18px}.hero,.panel,.card{background:white;border-radius:15px;padding:22px;box-shadow:0 5px 20px #17274612;margin-bottom:18px}
.hero{background:linear-gradient(120deg,#e7f0ff,#fff);padding:30px}.hero h2{font-size:30px;margin:0 0 8px}
.actions{display:flex;gap:12px;flex-wrap:wrap;margin-top:18px}
a.btn,button{display:inline-block;background:#2358a5;color:white;border:0;border-radius:9px;padding:11px 16px;text-decoration:none;font-weight:bold;cursor:pointer}
a.alt{background:#16856b}a.light{background:#e9eff8;color:#17345d}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(245px,1fr));gap:16px}
label{display:block;font-weight:bold;margin:12px 0 6px}input,textarea,select{width:100%;padding:11px;border:1px solid #ccd5e2;border-radius:8px;font:inherit}
textarea{min-height:85px}small,.muted{color:#64748b}.tag{display:inline-block;background:#eaf1ff;color:#24539a;border-radius:20px;padding:5px 9px;font-size:12px}
.item-img{max-width:100%;max-height:170px;object-fit:contain;border-radius:8px;margin-top:10px}
.score{font-size:22px;font-weight:bold;color:#16856b}.notice{background:#e8f7ef;padding:12px;border-radius:8px;margin:12px 0}
.warning{background:#fff6df;padding:12px;border-radius:8px;margin:12px 0}
.flash{background:#fff0d9;padding:10px;border-radius:8px;margin-bottom:12px}
footer{text-align:center;color:#718096;padding:25px;font-size:13px}
@media(max-width:600px){.hero h2{font-size:24px}}
</style></head><body>
<header><h1>🕵️ The Lost & Found Detective</h1><p>Find what you lost. Return what you found.</p></header>
<main>
{% with messages = get_flashed_messages() %}{% for message in messages %}<div class="flash">{{message}}</div>{% endfor %}{% endwith %}
{{ content|safe }}
</main><footer>Hackathon prototype • Use sample information for your demo</footer></body></html>
"""

HOME = """
<section class="hero"><h2>Let's reunite people with their belongings.</h2>
<p>Report a lost or found item. Our matching engine checks descriptions, categories and locations to suggest possible matches.</p>
<div class="actions"><a class="btn" href="{{url_for('new_report', kind='lost')}}">I lost something</a>
<a class="btn alt" href="{{url_for('new_report', kind='found')}}">I found something</a>
<a class="btn light" href="{{url_for('all_reports')}}">View all reports</a></div></section>
<section class="panel"><h3>How it works</h3><div class="grid">
<div><b>1. Report</b><p class="muted">Share details about the item.</p></div>
<div><b>2. Match</b><p class="muted">Compare details to find possible matches.</p></div>
<div><b>3. Verify</b><p class="muted">Answer a private question before arranging return.</p></div></div></section>
"""

FORM = """
<section class="panel"><h2>Report a {{kind}} item</h2>
<form method="post" enctype="multipart/form-data">
<label>Item name *</label><input name="item_name" required placeholder="e.g. Blue water bottle">
<label>Category *</label><select name="category" required><option value="">Choose category</option>
{% for c in ['ID card','Electronics','Books','Wallet','Bottle','Bag','Clothing','Other'] %}<option>{{c}}</option>{% endfor %}</select>
<label>Description *</label><textarea name="description" required placeholder="Describe colour, brand, marks or other details"></textarea>
<label>Location *</label><input name="location" required placeholder="e.g. Library, Block A">
<label>Date *</label><input type="date" name="item_date" value="{{today}}" required>
<label>Contact (demo only)</label><input name="contact" placeholder="Use a dummy email for your presentation">
{% if kind == 'lost' %}
<div class="warning"><b>Private ownership check:</b> Enter a detail only the real owner should know. It will not be shown on the public report.</div>
<label>Private verification answer *</label><input name="secret_answer" required placeholder="e.g. A small star sticker on the back">
{% endif %}
<label>Item image (optional)</label><input type="file" name="image" accept="image/*">
<p><button type="submit">Submit {{kind}} report</button> <a class="btn light" href="{{url_for('home')}}">Cancel</a></p>
</form></section>
"""

MATCHES = """
<section class="panel"><h2>Possible matches</h2>
<p class="muted">Matching is based on category, shared description words and location. A score is a suggestion, not proof of ownership.</p>
{% if candidates %}
<div class="grid">{% for item in candidates %}
<article class="card"><span class="tag">{{item['report_type']|upper}} ITEM</span>
<h3>{{item['item_name']}}</h3><p>{{item['category']}} • {{item['location']}}</p>
<p>{{item['description']}}</p><p class="score">{{item['score']}}% match</p>
{% if item['image'] %}<img class="item-img" src="{{url_for('static',filename='uploads/'+item['image'])}}" alt="Item photo">{% endif %}
{% if current_type == 'found' and item['report_type'] == 'LOST' %}
<form method="post" action="{{url_for('verify', lost_id=item['id'])}}">
<label>Ownership verification</label><input name="answer" required placeholder="Enter the private detail provided by owner">
<button type="submit">Check answer</button></form>
{% endif %}
</article>{% endfor %}</div>
{% else %}<div class="notice">No possible matches yet. Add the opposite type of report (lost/found) to test matching.</div>{% endif %}
<p><a class="btn" href="{{url_for('home')}}">Back home</a> <a class="btn light" href="{{url_for('new_report',kind='lost')}}">Add lost item</a> <a class="btn light" href="{{url_for('new_report',kind='found')}}">Add found item</a></p></section>
"""

ALL = """
<section class="panel"><h2>All reports</h2><div class="grid">
{% for item in reports %}<article class="card"><span class="tag">{{item['report_type']|upper}}</span><h3>{{item['item_name']}}</h3>
<p>{{item['category']}} • {{item['location']}}</p><p>{{item['description']}}</p>
{% if item['image'] %}<img class="item-img" src="{{url_for('static',filename='uploads/'+item['image'])}}" alt="Item photo">{% endif %}
</article>{% else %}<p>No reports yet.</p>{% endfor %}</div><p><a class="btn" href="{{url_for('home')}}">Back home</a></p></section>
"""

def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS reports(
            id INTEGER PRIMARY KEY AUTOINCREMENT, report_type TEXT, item_name TEXT,
            category TEXT, description TEXT, location TEXT, item_date TEXT,
            contact TEXT, image TEXT, secret_answer TEXT)""")

def words(text):
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))

def match_score(a, b):
    score = 0
    if a["category"].lower() == b["category"].lower(): score += 35
    wa, wb = words(a["item_name"] + " " + a["description"]), words(b["item_name"] + " " + b["description"])
    overlap = len(wa & wb) / max(1, len(wa | wb))
    score += round(overlap * 40)
    if a["location"].strip().lower() == b["location"].strip().lower(): score += 20
    if a["item_date"] == b["item_date"]: score += 5
    return min(score, 100)

@app.route("/")
def home():
    return render_template_string(PAGE, content=render_template_string(HOME))

@app.route("/report/<kind>", methods=["GET","POST"])
def new_report(kind):
    if kind not in ("lost","found"): return redirect(url_for("home"))
    if request.method == "POST":
        f = request.files.get("image")
        filename = None
        if f and f.filename:
            safe = secure_filename(f.filename)
            ext = safe.rsplit(".",1)[-1].lower() if "." in safe else ""
            if ext not in ALLOWED_EXTENSIONS:
                flash("Please upload a JPG, PNG, GIF or WEBP image.")
                return redirect(request.url)
            filename = str(date.today()) + "_" + str(os.getpid()) + "_" + safe
            f.save(os.path.join(UPLOAD_FOLDER, filename))

        with db() as con:
            cur = con.execute("""
                INSERT INTO reports
                (report_type, item_name, category, description, location,
                 item_date, contact, image, secret_answer)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                kind,
                request.form["item_name"].strip(),
                request.form["category"],
                request.form["description"].strip(),
                request.form["location"].strip(),
                request.form["item_date"],
                request.form.get("contact", "").strip(),
                filename,
                normalize_answer(request.form.get("secret_answer", ""))
            ))
            new_id = cur.lastrowid

        return redirect(url_for("matches", report_id=new_id))

    content = render_template_string(FORM, kind=kind, today=date.today().isoformat())
    return render_template_string(PAGE, content=content)

@app.route("/matches/<int:report_id>")
def matches(report_id):
    with db() as con:
        current = con.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone()
        if not current: return redirect(url_for("home"))
        opposite = "found" if current["report_type"] == "lost" else "lost"
        others = con.execute("SELECT * FROM reports WHERE report_type=?", (opposite,)).fetchall()
    candidates = []
    for other in others:
        item = dict(other)
        item["score"] = match_score(current, other)
        item["report_type"] = other["report_type"].upper()
        candidates.append(item)
    candidates.sort(key=lambda x:x["score"], reverse=True)
    content = render_template_string(MATCHES, candidates=candidates, current_type=current["report_type"])
    return render_template_string(PAGE, content=content)


@app.route("/verify/<int:lost_id>", methods=["POST"])
def verify(lost_id):

    answer = normalize_answer(request.form.get("answer", ""))

    with db() as con:
        lost = con.execute(
            "SELECT secret_answer FROM reports WHERE id=? AND report_type='lost'",
            (lost_id,)
        ).fetchone()

    if not lost:
        flash("Lost item report not found.")

    elif answer and answer == normalize_answer(lost["secret_answer"]):
        flash("SUCCESS! Ownership verification completed.")

    else:
        flash("Answer did not match. Please check your answer.")

    return redirect(request.referrer or url_for("home"))

@app.route("/reports")
def all_reports():
    with db() as con: reports = con.execute("SELECT * FROM reports ORDER BY id DESC").fetchall()
    content = render_template_string(ALL, reports=reports)
    return render_template_string(PAGE, content=content)

if __name__ == "__main__":
    init_db()
    app.run(debug=True)