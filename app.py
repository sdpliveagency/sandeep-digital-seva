import os, sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import check_password_hash, generate_password_hash

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "portal.db")
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-before-deployment")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, category TEXT NOT NULL, url TEXT NOT NULL,
            description TEXT DEFAULT '', keywords TEXT DEFAULT '',
            popular INTEGER DEFAULT 0, visible INTEGER DEFAULT 1, sort_order INTEGER DEFAULT 100
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY, value TEXT NOT NULL
        )""")
        count = con.execute("SELECT COUNT(*) FROM services").fetchone()[0]
        if count == 0:
            seed = [
                ("PAN कार्ड - UTI", "PAN कार्ड", "https://www.myutiitsl.com/panonlineservices/CSCLogin", "CSC के माध्यम से PAN सेवा", "pan पैन uti", 1, 1, 1),
                ("PAN कार्ड - NSDL", "PAN कार्ड", "https://egovcsc.csccloud.in/nsdl/", "CSC PAN सेवा पोर्टल", "pan पैन nsdl", 1, 1, 2),
                ("वोटर सेवा पोर्टल", "वोटर कार्ड", "https://voters.eci.gov.in/", "मतदाता सेवाओं का आधिकारिक पोर्टल", "voter वोटर मतदाता चुनाव", 1, 1, 3),
                ("मतदाता सूची में नाम खोजें", "वोटर कार्ड", "https://electoralsearch.eci.gov.in/", "मतदाता सूची में अपना नाम खोजें", "voter search नाम खोज", 1, 1, 4),
                ("My Aadhaar", "आधार", "https://myaadhaar.uidai.gov.in/", "आधार की ऑनलाइन सेवाएँ", "aadhaar aadhar आधार uidai", 1, 1, 5),
                ("बिहार RTPS", "बिहार सेवाएँ", "https://serviceonline.bihar.gov.in/", "बिहार की ऑनलाइन प्रमाणपत्र सेवाएँ", "rtps जाति आय निवास प्रमाणपत्र", 1, 1, 6),
                ("PM-KISAN", "किसान सेवाएँ", "https://pmkisan.gov.in/", "किसान सम्मान निधि की आधिकारिक वेबसाइट", "kisan किसान पीएम किसान", 1, 1, 7),
                ("आयुष्मान भारत लाभार्थी पोर्टल", "स्वास्थ्य", "https://beneficiary.nha.gov.in/", "आयुष्मान कार्ड से संबंधित सेवाएँ", "ayushman आयुष्मान health", 1, 1, 8),
                ("बिहार भूमि", "बिहार सेवाएँ", "https://biharbhumi.bihar.gov.in/", "जमीन और राजस्व से संबंधित सेवाएँ", "bhumi भूमि जमाबंदी जमीन", 0, 1, 9),
                ("ई-श्रम", "श्रमिक सेवाएँ", "https://eshram.gov.in/", "ई-श्रम की आधिकारिक वेबसाइट", "e shram श्रमिक", 0, 1, 10),
                ("DigiLocker", "अन्य सरकारी सेवाएँ", "https://www.digilocker.gov.in/", "डिजिटल दस्तावेज सेवाएँ", "digilocker डिजिलॉकर", 0, 1, 11),
                ("IRCTC", "यात्रा", "https://www.irctc.co.in/", "रेल टिकट बुकिंग की आधिकारिक वेबसाइट", "train railway रेल टिकट", 0, 1, 12),
            ]
            con.executemany("""INSERT INTO services
                (title,category,url,description,keywords,popular,visible,sort_order)
                VALUES (?,?,?,?,?,?,?,?)""", seed)
        defaults = {
            "site_name": "Sandeep Digital Seva & CSC Centre",
            "owner": "संचालक: संदीप कुमार | CSC VLE",
            "address": "दुधियावा बाजार, ढा़ढ़वा पंचायत, योगापट्टी, पश्चिम चंपारण, बिहार",
            "phone": "",
            "whatsapp": "",
            "about": "आपकी हर डिजिटल सेवा, एक ही जगह। सरकारी सेवाओं के सही लिंक और आसान जानकारी।",
            "notice": "नई सूचना और सेवाओं के लिए इस पेज को देखते रहें।",
            "ai_intro": "नमस्ते! मैं Sandeep AI Assistant हूँ। मैं सरकारी सेवाओं की सामान्य जानकारी और सही पोर्टल खोजने में मदद कर सकता हूँ।"
        }
        for k,v in defaults.items():
            con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(k,v))

def setting(key, default=""):
    with db() as con:
        row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper

@app.context_processor
def inject_settings():
    return {"site_name": setting("site_name", "Sandeep Digital Seva & CSC Centre")}

@app.route("/")
def home():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    with db() as con:
        sql = "SELECT * FROM services WHERE visible=1"
        params = []
        if category:
            sql += " AND category=?"; params.append(category)
        if q:
            sql += " AND (title LIKE ? OR category LIKE ? OR description LIKE ? OR keywords LIKE ?)"
            like = "%" + q + "%"
            params.extend([like, like, like, like])
        sql += " ORDER BY popular DESC, sort_order ASC, title ASC"
        services = con.execute(sql, params).fetchall()
        categories = con.execute("SELECT DISTINCT category FROM services WHERE visible=1 ORDER BY category").fetchall()
    popular = [s for s in services if s["popular"]]
    return render_template("home.html", services=services, popular=popular, categories=categories,
        q=q, category=category, about=setting("about"), notice=setting("notice"),
        address=setting("address"), owner=setting("owner"), phone=setting("phone"),
        whatsapp=setting("whatsapp"), ai_intro=setting("ai_intro"))

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username","")
        password = request.form.get("password","")
        if not ADMIN_PASSWORD_HASH:
            flash("पहले सर्वर पर ADMIN_PASSWORD_HASH सेट करें। README देखें।", "error")
        elif username == ADMIN_USERNAME and check_password_hash(ADMIN_PASSWORD_HASH, password):
            session.clear()
            session["admin"] = True
            return redirect(url_for("admin"))
        else:
            flash("यूजरनेम या पासवर्ड सही नहीं है।", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin")
@admin_required
def admin():
    with db() as con:
        services = con.execute("SELECT * FROM services ORDER BY sort_order,id").fetchall()
    keys = ["site_name","owner","address","phone","whatsapp","about","notice","ai_intro"]
    settings = {k: setting(k) for k in keys}
    return render_template("admin.html", services=services, settings=settings)

@app.route("/admin/service", methods=["POST"])
@admin_required
def save_service():
    sid = request.form.get("id","").strip()
    values = (
        request.form.get("title","").strip(), request.form.get("category","").strip(),
        request.form.get("url","").strip(), request.form.get("description","").strip(),
        request.form.get("keywords","").strip(), 1 if request.form.get("popular") else 0,
        1 if request.form.get("visible") else 0, int(request.form.get("sort_order") or 100)
    )
    if not values[0] or not values[1] or not values[2].startswith(("https://","http://")):
        flash("नाम, श्रेणी और सही http/https लिंक भरें।", "error")
        return redirect(url_for("admin"))
    with db() as con:
        if sid:
            con.execute("""UPDATE services SET title=?,category=?,url=?,description=?,keywords=?,popular=?,visible=?,sort_order=? WHERE id=?""", values+(sid,))
        else:
            con.execute("""INSERT INTO services(title,category,url,description,keywords,popular,visible,sort_order) VALUES(?,?,?,?,?,?,?,?)""", values)
    flash("सेवा सेव हो गई।", "success")
    return redirect(url_for("admin"))

@app.route("/admin/service/<int:sid>/delete", methods=["POST"])
@admin_required
def delete_service(sid):
    with db() as con:
        con.execute("DELETE FROM services WHERE id=?", (sid,))
    flash("सेवा हटा दी गई।", "success")
    return redirect(url_for("admin"))

@app.route("/admin/settings", methods=["POST"])
@admin_required
def save_settings():
    keys = ["site_name","owner","address","phone","whatsapp","about","notice","ai_intro"]
    with db() as con:
        for key in keys:
            con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, request.form.get(key,"").strip()))
    flash("वेबसाइट की जानकारी अपडेट हो गई।", "success")
    return redirect(url_for("admin"))

@app.route("/health")
def health():
    return {"status":"ok"}

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
