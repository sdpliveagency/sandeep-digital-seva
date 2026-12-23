import os
import json
import base64
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, jsonify, Response, flash
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "sdp-sandeep-digital-seva-secret-2026")

IST = timezone(timedelta(hours=5, minutes=30))

def now_ist():
    return datetime.now(IST)

def today_str():
    return now_ist().strftime("%Y-%m-%d")

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_PG = bool(DATABASE_URL)

if USE_PG:
    import psycopg2
    import psycopg2.extras

DB_PATH = os.environ.get("SQLITE_PATH", "sandeep_digital_seva.db")


class DBWrapper:
    def __init__(self, conn, is_pg=False):
        self.conn = conn
        self.is_pg = is_pg

    def _adapt(self, sql):
        if self.is_pg:
            return sql.replace("?", "%s")
        return sql

    def execute(self, sql, params=()):
        sql = self._adapt(sql)
        cur = self.conn.cursor()
        cur.execute(sql, params)
        return cur

    def fetchone(self, sql, params=()):
        cur = self.execute(sql, params)
        row = cur.fetchone()
        if row is None:
            return None
        if self.is_pg:
            cols = [d[0] for d in cur.description]
            return dict(zip(cols, row))
        return dict(row)

    def fetchall(self, sql, params=()):
        cur = self.execute(sql, params)
        rows = cur.fetchall()
        if self.is_pg:
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in rows]
        return [dict(r) for r in rows]

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()


def get_db():
    if USE_PG:
        conn = psycopg2.connect(DATABASE_URL)
        return DBWrapper(conn, is_pg=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return DBWrapper(conn, is_pg=False)


DEFAULT_SETTINGS = {
    "site_title": "संदीप डिजिटल सेवा केंद्र",
    "site_subtitle": "ढ़ाढ़वा पंचायत, नवलपुर, योगापट्टी, पश्चिमी चंपारण (बिहार) — सभी सरकारी व डिजिटल सेवाएँ एक क्लिक में",
    "brand_short": "SDP",
    "admin_phone": "9798609313",
    "admin_whatsapp": "9798609313",
    "upi_id": "9798609313@ybl",
    "qr_image": "",
    "profile_image": "",
    "action_btn_text": "SDP खोलें →",
    "mobile_cols": "2",
    "desktop_cols": "4",
    "popular_layout": "grid",
    "popular_slider_cols": "3",
    "popular_limit": "12",
    "recent_layout": "slider",
    "recent_slider_cols": "3",
    "recent_limit": "12",
    "recent_auto_slide": "0",
    "all_layout": "grid",
    "all_slider_cols": "4",
    "all_scroll_rows": "4",
    "all_scroll_enabled": "1",
    "banner_show": "1",
    "banner_height": "slim",
    "banner_scroll_enabled": "1",
    "banner_scroll_speed": "22",
    "banner_slide_enabled": "1",
    "notice_show": "1",
    "notice_height": "slim",
    "notice_scroll_enabled": "1",
    "notice_scroll_speed": "20",
    "notice_lines": "1",
    "recent_enabled": "1",
    "recent_default_range": "24h",
    "recent_tabs_enabled": "1",
    "public_forgot_enabled": "0",
    "whatsapp_docs_enabled": "1",
    "order_from_us_enabled": "1",
    "portal_share_enabled": "1",
    "maintenance_mode": "0",
    "maintenance_title": "🚧 वेबसाइट पर नया अपडेट चल रहा है",
    "maintenance_message": "संदीप डिजिटल सेवा केंद्र (ढ़ाढ़वा पंचायत) की वेबसाइट को और बेहतर बनाया जा रहा है। कृपया थोड़ी देर बाद पुनः देखें। ज़रूरी काम के लिए WhatsApp करें: 9798609313",
    "center_status_show": "1",
    "center_is_open": "1",
    "center_open_text": "🟢 केंद्र अभी खुला है (सुबह 9:00 से शाम 7:00 बजे तक) — ढ़ाढ़वा पंचायत",
    "center_closed_text": "🔴 केंद्र अभी बंद है / फील्ड विज़िट पर हूँ — ज़रूरी काम के लिए WhatsApp करें: 9798609313",
    "helpline_show": "1",
    "reviews_show": "1",
    "quick_desk_show": "1",
    "total_site_views": "0"
}

DEFAULT_SERVICES = [
    ("आधार कार्ड डाउनलोड / स्टेटस", "UIDAI myAadhaar आधिकारिक पोर्टल", "https://myaadhaar.uidai.gov.in/", "आधार व पैन", "🆔", 1, 12, "आधार नंबर या एनरोलमेंट स्लिप, रजिस्टर्ड मोबाइल नंबर (OTP हेतु)", "₹20", 1),
    ("आय प्रमाण पत्र (Income Certificate)", "RTPS बिहार — सीधा आय आवेदन लिंक", "https://serviceonline.bihar.gov.in/", "प्रमाण पत्र (RTPS)", "📄", 2, 15, "आधार कार्ड, पासपोर्ट साइज फोटो, स्व-घोषणा पत्र, मोबाइल नंबर", "₹50", 1),
    ("जाति प्रमाण पत्र (Caste Certificate)", "RTPS बिहार — सीधा जाति आवेदन लिंक", "https://serviceonline.bihar.gov.in/", "प्रमाण पत्र (RTPS)", "📜", 3, 14, "आधार कार्ड, फोटो, जमीन की रसीद या खतियान, स्व-घोषणा पत्र", "₹50", 1),
    ("निवास / आवासीय प्रमाण पत्र", "RTPS बिहार — सीधा निवास आवेदन लिंक", "https://serviceonline.bihar.gov.in/", "प्रमाण पत्र (RTPS)", "🏠", 4, 13, "आधार कार्ड, पासपोर्ट साइज फोटो, स्व-घोषणा पत्र, मोबाइल नंबर", "₹50", 1),
    ("प्रमाण पत्र डाउनलोड (RTPS)", "आवेदन संख्या से सर्टिफिकेट डाउनलोड करें", "https://serviceonline.bihar.gov.in/", "प्रमाण पत्र (RTPS)", "⬇️", 5, 11, "आवेदन संख्या (Application Ref No.) और आवेदक का नाम", "₹10", 1),
    ("PM-KISAN सम्मान निधि स्टेटस", "किस्त और e-KYC की स्थिति जाँचें", "https://pmkisan.gov.in/", "किसान सेवाएँ", "🌾", 6, 10, "आधार कार्ड, किसान रजिस्ट्रेशन नंबर, बैंक पासबुक, मोबाइल नंबर", "₹20", 1),
    ("बिहार किसान पंजीकरण (DBT)", "डीबीटी कृषि विभाग पंजीकरण व पावती", "https://dbtagriculture.bihar.gov.in/", "किसान सेवाएँ", "🚜", 7, 7, "आधार कार्ड, बैंक पासबुक, जमीन की रसीद, मोबाइल नंबर", "₹30", 1),
    ("राशन कार्ड विवरण (EPDS Bihar)", "राशन कार्ड लिस्ट व नाम जोड़ने की जानकारी", "http://epds.bihar.gov.in/", "राशन व खाद्य", "🍚", 8, 9, "राशन कार्ड नंबर, परिवार के सभी सदस्यों का आधार कार्ड, आय व निवास प्रमाण पत्र", "₹50", 1),
    ("दाखिल-खारिज व जमाबंदी (भूमि बिहार)", "जमीन की रसीद, खाता-खेसरा व दाखिल-खारिज", "http://biharbhumi.bihar.gov.in/", "जमीन व राजस्व", "🏞️", 9, 8, "जमीन का केवाला / दस्तावेज, पुरानी रसीद, आधार कार्ड, मोबाइल नंबर", "₹50", 1),
    ("आयुष्मान भारत कार्ड (PMJAY)", "5 लाख तक मुफ्त इलाज कार्ड लिस्ट व डाउनलोड", "https://beneficiary.nha.gov.in/", "स्वास्थ्य व बीमा", "🏥", 10, 6, "आधार कार्ड, राशन कार्ड, आधार से लिंक मोबाइल नंबर", "₹30", 1),
    ("बिजली बिल चेक व भुगतान (NBPDCL)", "उत्तर बिहार बिजली बिल देखें और जमा करें", "https://nbpdcl.co.in/", "बिजली व बिल", "💡", 11, 5, "उपभोक्ता संख्या (CA Number) और मोबाइल नंबर", "₹10", 1),
    ("वोटर आईडी कार्ड (NVSP)", "नया वोटर कार्ड, सुधार व EPIC डाउनलोड", "https://voters.eci.gov.in/", "पहचान पत्र", "🗳️", 12, 5, "आधार कार्ड, पासपोर्ट साइज फोटो, जन्म प्रमाण पत्र / मार्कशीट, मोबाइल नंबर", "₹40", 1),
    ("नया पैन कार्ड / सुधार (NSDL)", "ऑनलाइन PAN आवेदन व ई-पैन डाउनलोड", "https://www.onlineservices.nsdl.com/paam/endUserRegisterContact.html", "आधार व पैन", "💳", 13, 6, "आधार कार्ड, 2 पासपोर्ट साइज फोटो, हस्ताक्षर, मोबाइल नंबर व Gmail", "₹150", 1),
]

DEFAULT_BANNERS = [
    ("मुख्य बैनर: संदीप डिजिटल सेवा केंद्र, ढ़ाढ़वा पंचायत में आय, जाति, निवास, राशन कार्ड, पैन कार्ड, आधार डाउनलोड, जमीन रसीद व सभी ऑनलाइन फॉर्म भरोसे के साथ भरे जाते हैं। संपर्क: 9798609313", "", "https://serviceonline.bihar.gov.in/", 1),
]

DEFAULT_NOTICES = [
    ("सूचना: नया राशन कार्ड बनवाने, नाम जुड़वाने या सुधार कराने के लिए परिवार के सभी सदस्यों का आधार कार्ड, आवासीय व आय प्रमाण पत्र लेकर संदीप डिजिटल सेवा केंद्र पर संपर्क करें।", 1),
]

DEFAULT_HELPLINES = [
    ("पुलिस / आपातकालीन सेवा", "112", "🚓", 1),
    ("एम्बुलेंस सेवा (बिहार)", "102", "🚑", 2),
    ("अग्निशमन (फायर ब्रिगेड)", "101", "🚒", 3),
    ("बिहार बिजली शिकायत (NBPDCL)", "1912", "⚡", 4),
    ("किसान कॉल सेंटर", "18001801551", "🌾", 5),
    ("राशन कार्ड / खाद्य हेल्पलाइन", "1967", "🍚", 6),
    ("साइबर क्राइम हेल्पलाइन", "1930", "🛡️", 7),
    ("महिला हेल्पलाइन", "181", "👩", 8),
    ("चाइल्ड हेल्पलाइन", "1098", "👶", 9),
]


def init_db():
    db = get_db()
    id_col = "SERIAL PRIMARY KEY" if USE_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS settings (
            k TEXT PRIMARY KEY,
            v TEXT
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS users (
            id {id_col},
            name TEXT NOT NULL,
            phone TEXT UNIQUE NOT NULL,
            email TEXT DEFAULT '',
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'member',
            is_active INTEGER DEFAULT 1,
            created_at TEXT
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS services (
            id {id_col},
            title TEXT NOT NULL,
            subtitle TEXT DEFAULT '',
            url TEXT NOT NULL,
            category TEXT DEFAULT 'अन्य सेवाएँ',
            icon TEXT DEFAULT '🌐',
            sort_order INTEGER DEFAULT 100,
            boost_clicks INTEGER DEFAULT 0,
            real_clicks INTEGER DEFAULT 0,
            required_docs TEXT DEFAULT '',
            service_fee TEXT DEFAULT '',
            show_whatsapp_order INTEGER DEFAULT 1,
            is_active INTEGER DEFAULT 1
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS service_clicks (
            id {id_col},
            service_id INTEGER NOT NULL,
            click_date TEXT NOT NULL,
            clicked_at TEXT NOT NULL
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS daily_views (
            view_date TEXT PRIMARY KEY,
            views INTEGER DEFAULT 0
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS visitor_logs (
            id {id_col},
            visitor_key TEXT NOT NULL,
            visit_date TEXT NOT NULL
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS banners (
            id {id_col},
            text_content TEXT DEFAULT '',
            image_data TEXT DEFAULT '',
            link_url TEXT DEFAULT '',
            views_count INTEGER DEFAULT 0,
            clicks_count INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS notices (
            id {id_col},
            text_content TEXT NOT NULL,
            views_count INTEGER DEFAULT 0,
            clicks_count INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS helplines (
            id {id_col},
            title TEXT NOT NULL,
            number TEXT NOT NULL,
            icon TEXT DEFAULT '📞',
            sort_order INTEGER DEFAULT 1,
            is_active INTEGER DEFAULT 1
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS reviews (
            id {id_col},
            customer_name TEXT NOT NULL,
            village TEXT DEFAULT '',
            rating INTEGER DEFAULT 5,
            comment TEXT NOT NULL,
            is_approved INTEGER DEFAULT 0,
            created_at TEXT
        )
    """)

    for k, v in DEFAULT_SETTINGS.items():
        existing = db.fetchone("SELECT k FROM settings WHERE k = ?", (k,))
        if not existing:
            db.execute("INSERT INTO settings (k, v) VALUES (?, ?)", (k, str(v)))

    admin_user = os.environ.get("ADMIN_USER", "9798609313").strip()
    admin_pass = os.environ.get("ADMIN_PASS", "Sandeep@123").strip()
    existing_admin = db.fetchone("SELECT id FROM users WHERE role = 'admin'")
    if not existing_admin:
        db.execute(
            "INSERT INTO users (name, phone, email, password_hash, role, is_active, created_at) VALUES (?, ?, ?, ?, 'admin', 1, ?)",
            ("Sandeep Admin", admin_user, "admin@sdpdigitalseva.in", generate_password_hash(admin_pass), now_ist().strftime("%Y-%m-%d %H:%M"))
        )

    svc_count = db.fetchone("SELECT COUNT(*) as c FROM services")["c"]
    if svc_count == 0:
        for s in DEFAULT_SERVICES:
            db.execute("""
                INSERT INTO services (title, subtitle, url, category, icon, sort_order, boost_clicks, required_docs, service_fee, show_whatsapp_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, s)

    b_count = db.fetchone("SELECT COUNT(*) as c FROM banners")["c"]
    if b_count == 0:
        for b in DEFAULT_BANNERS:
            db.execute("INSERT INTO banners (text_content, image_data, link_url, is_active) VALUES (?, ?, ?, ?)", b)

    n_count = db.fetchone("SELECT COUNT(*) as c FROM notices")["c"]
    if n_count == 0:
        for n in DEFAULT_NOTICES:
            db.execute("INSERT INTO notices (text_content, is_active) VALUES (?, ?)", n)

    h_count = db.fetchone("SELECT COUNT(*) as c FROM helplines")["c"]
    if h_count == 0:
        for h in DEFAULT_HELPLINES:
            db.execute("INSERT INTO helplines (title, number, icon, sort_order) VALUES (?, ?, ?, ?)", h)

    r_count = db.fetchone("SELECT COUNT(*) as c FROM reviews")["c"]
    if r_count == 0:
        db.execute(
            "INSERT INTO reviews (customer_name, village, rating, comment, is_approved, created_at) VALUES (?, ?, ?, ?, 1, ?)",
            ("राजू कुमार", "ढ़ाढ़वा पंचायत", 5, "आय और जाति प्रमाण पत्र बहुत जल्दी बन गया, घर बैठे WhatsApp पर कागज की जानकारी भी मिल गई।", today_str())
        )
        db.execute(
            "INSERT INTO reviews (customer_name, village, rating, comment, is_approved, created_at) VALUES (?, ?, ?, ?, 1, ?)",
            ("मुकेश प्रसाद", "नवलपुर", 5, "संदीप डिजिटल सेवा केंद्र पर सभी सरकारी काम साफ-सुथरे और सही समय पर होते हैं।", today_str())
        )

    db.commit()
    db.close()


init_db()


def get_settings():
    db = get_db()
    rows = db.fetchall("SELECT k, v FROM settings")
    db.close()
    res = dict(DEFAULT_SETTINGS)
    for r in rows:
        res[r["k"]] = r["v"]
    return res


def update_setting(k, v):
    db = get_db()
    existing = db.fetchone("SELECT k FROM settings WHERE k = ?", (k,))
    if existing:
        db.execute("UPDATE settings SET v = ? WHERE k = ?", (str(v), k))
    else:
        db.execute("INSERT INTO settings (k, v) VALUES (?, ?)", (k, str(v)))
    db.commit()
    db.close()


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("role") != "admin":
            flash("कृपया पहले लॉगिन करें।", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            flash("कृपया पहले लॉगिन करें।", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def get_popular_services(db, limit=12):
    limit = max(4, min(20, int(limit or 12)))
    rows = db.fetchall("""
        SELECT *, (COALESCE(boost_clicks, 0) + COALESCE(real_clicks, 0)) AS total_score
        FROM services
        WHERE is_active = 1
        ORDER BY total_score DESC, sort_order ASC, id ASC
        LIMIT ?
    """, (limit,))
    return rows


def get_recent_services(db, range_key="24h", limit=12):
    limit = max(4, min(20, int(limit or 12)))
    now = now_ist()
    if range_key == "7d":
        cutoff = (now - timedelta(days=6)).strftime("%Y-%m-%d")
        rows = db.fetchall("""
            SELECT s.*, COUNT(sc.id) AS recent_hits, MAX(sc.clicked_at) AS last_hit
            FROM service_clicks sc
            JOIN services s ON s.id = sc.service_id
            WHERE sc.click_date >= ? AND s.is_active = 1
            GROUP BY s.id
            ORDER BY last_hit DESC, recent_hits DESC
            LIMIT ?
        """, (cutoff, limit))
    elif range_key == "28d":
        cutoff = (now - timedelta(days=27)).strftime("%Y-%m-%d")
        rows = db.fetchall("""
            SELECT s.*, COUNT(sc.id) AS recent_hits, MAX(sc.clicked_at) AS last_hit
            FROM service_clicks sc
            JOIN services s ON s.id = sc.service_id
            WHERE sc.click_date >= ? AND s.is_active = 1
            GROUP BY s.id
            ORDER BY last_hit DESC, recent_hits DESC
            LIMIT ?
        """, (cutoff, limit))
    else:
        t_str = today_str()
        rows = db.fetchall("""
            SELECT s.*, COUNT(sc.id) AS recent_hits, MAX(sc.clicked_at) AS last_hit
            FROM service_clicks sc
            JOIN services s ON s.id = sc.service_id
            WHERE sc.click_date = ? AND s.is_active = 1
            GROUP BY s.id
            ORDER BY last_hit DESC, recent_hits DESC
            LIMIT ?
        """, (t_str, limit))
    return rows


@app.context_processor
def inject_globals():
    settings = get_settings()
    return {
        "cfg": settings,
        "current_user_name": session.get("user_name"),
        "current_user_phone": session.get("user_phone"),
        "current_role": session.get("role"),
        "today_ist": today_str()
    }


@app.before_request
def check_maintenance_mode():
    # Allow static files, icons, manifest, login/logout, and admin routes
    allowed_paths = ("/static/", "/login", "/logout", "/app-icon.png", "/manifest.json")
    if any(request.path.startswith(p) for p in allowed_paths) or request.path.startswith("/admin"):
        return None

    settings = get_settings()
    if settings.get("maintenance_mode") == "1":
        # Allow admin or approved/active logged-in users
        uid = session.get("user_id")
        role = session.get("role")
        if role == "admin":
            return None
        if uid:
            db = get_db()
            u = db.fetchone("SELECT is_active FROM users WHERE id = ?", (uid,))
            db.close()
            if u and int(u.get("is_active", 0)) == 1:
                return None
        return render_template("maintenance.html", cfg=settings), 503
    return None


@app.route("/")
def home():
    settings = get_settings()
    db = get_db()

    t_str = today_str()
    dv = db.fetchone("SELECT views FROM daily_views WHERE view_date = ?", (t_str,))
    if dv:
        db.execute("UPDATE daily_views SET views = views + 1 WHERE view_date = ?", (t_str,))
    else:
        db.execute("INSERT INTO daily_views (view_date, views) VALUES (?, 1)", (t_str,))

    total_v = int(settings.get("total_site_views", "0") or 0) + 1
    db.execute("UPDATE settings SET v = ? WHERE k = 'total_site_views'", (str(total_v),))

    v_key = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()
    existing_v = db.fetchone("SELECT id FROM visitor_logs WHERE visitor_key = ? AND visit_date = ?", (v_key, t_str))
    if not existing_v:
        db.execute("INSERT INTO visitor_logs (visitor_key, visit_date) VALUES (?, ?)", (v_key, t_str))

    banners = db.fetchall("SELECT * FROM banners WHERE is_active = 1 ORDER BY id DESC")
    banner_start_idx = 0
    if banners and settings.get("banner_show") == "1":
        # Rotate starting banner across refreshes / new visitors for equal views
        if settings.get("banner_slide_enabled", "1") == "1" and len(banners) > 1:
            last_idx = session.get("last_banner_idx")
            if last_idx is None:
                # Pick least-viewed banner for new visitors to ensure equal exposure
                min_views = min(int(b.get("views_count") or 0) for b in banners)
                least_indices = [i for i, b in enumerate(banners) if int(b.get("views_count") or 0) == min_views]
                banner_start_idx = random.choice(least_indices)
            else:
                banner_start_idx = (int(last_idx) + 1) % len(banners)
            session["last_banner_idx"] = banner_start_idx
            # Count view for the displayed starting banner (others counted on slide)
            db.execute("UPDATE banners SET views_count = COALESCE(views_count, 0) + 1 WHERE id = ?", (banners[banner_start_idx]["id"],))
        else:
            for b in banners:
                db.execute("UPDATE banners SET views_count = COALESCE(views_count, 0) + 1 WHERE id = ?", (b["id"],))

    notices = db.fetchall("SELECT * FROM notices WHERE is_active = 1 ORDER BY id DESC")
    if notices and settings.get("notice_show") == "1":
        for n in notices:
            db.execute("UPDATE notices SET views_count = COALESCE(views_count, 0) + 1 WHERE id = ?", (n["id"],))

    all_services = db.fetchall("""
        SELECT *, (COALESCE(boost_clicks, 0) + COALESCE(real_clicks, 0)) AS total_score
        FROM services
        WHERE is_active = 1
        ORDER BY sort_order ASC, id ASC
    """)

    pop_limit = int(settings.get("popular_limit", "12") or 12)
    rec_limit = int(settings.get("recent_limit", "12") or 12)

    popular_services = get_popular_services(db, limit=pop_limit)
    default_range = settings.get("recent_default_range", "24h")
    recent_services = get_recent_services(db, range_key=default_range, limit=rec_limit)

    categories = []
    seen_cats = set()
    for s in all_services:
        c = (s.get("category") or "अन्य सेवाएँ").strip()
        if c and c not in seen_cats:
            seen_cats.add(c)
            categories.append(c)

    helplines = db.fetchall("SELECT * FROM helplines WHERE is_active = 1 ORDER BY sort_order ASC, id ASC")
    reviews = db.fetchall("SELECT * FROM reviews WHERE is_approved = 1 ORDER BY id DESC LIMIT 12")

    db.commit()
    db.close()

    return render_template(
        "home.html",
        all_services=all_services,
        popular_services=popular_services,
        recent_services=recent_services,
        categories=categories,
        banners=banners,
        banner_start_idx=banner_start_idx,
        notices=notices,
        helplines=helplines,
        reviews=reviews,
        default_range=default_range
    )


@app.route("/api/service-click/<int:service_id>", methods=["POST"])
def api_service_click(service_id):
    db = get_db()
    svc = db.fetchone("SELECT id FROM services WHERE id = ?", (service_id,))
    if svc:
        db.execute("UPDATE services SET real_clicks = COALESCE(real_clicks, 0) + 1 WHERE id = ?", (service_id,))
        db.execute(
            "INSERT INTO service_clicks (service_id, click_date, clicked_at) VALUES (?, ?, ?)",
            (service_id, today_str(), now_ist().strftime("%Y-%m-%d %H:%M:%S"))
        )
        db.commit()
    db.close()
    return jsonify({"ok": True})


@app.route("/api/ad-view/<ad_type>/<int:ad_id>", methods=["POST"])
def api_ad_view(ad_type, ad_id):
    db = get_db()
    if ad_type == "banner":
        db.execute("UPDATE banners SET views_count = COALESCE(views_count, 0) + 1 WHERE id = ?", (ad_id,))
    elif ad_type == "notice":
        db.execute("UPDATE notices SET views_count = COALESCE(views_count, 0) + 1 WHERE id = ?", (ad_id,))
    db.commit()
    db.close()
    return jsonify({"ok": True})


@app.route("/api/ad-click/<ad_type>/<int:ad_id>", methods=["POST"])
def api_ad_click(ad_type, ad_id):
    db = get_db()
    if ad_type == "banner":
        db.execute("UPDATE banners SET clicks_count = COALESCE(clicks_count, 0) + 1 WHERE id = ?", (ad_id,))
    elif ad_type == "notice":
        db.execute("UPDATE notices SET clicks_count = COALESCE(clicks_count, 0) + 1 WHERE id = ?", (ad_id,))
    db.commit()
    db.close()
    return jsonify({"ok": True})


@app.route("/api/live-sections")
def api_live_sections():
    settings = get_settings()
    range_key = request.args.get("range", "24h")
    if range_key not in ("24h", "7d", "28d"):
        range_key = "24h"
    pop_limit = int(settings.get("popular_limit", "12") or 12)
    rec_limit = int(settings.get("recent_limit", "12") or 12)
    db = get_db()
    pop = get_popular_services(db, limit=pop_limit)
    rec = get_recent_services(db, range_key=range_key, limit=rec_limit)
    db.close()
    return jsonify({
        "popular": pop,
        "recent": rec,
        "range": range_key,
        "today": today_str()
    })


@app.route("/submit-review", methods=["POST"])
def submit_review():
    name = request.form.get("customer_name", "").strip()
    village = request.form.get("village", "").strip()
    rating = int(request.form.get("rating", 5) or 5)
    comment = request.form.get("comment", "").strip()
    if name and comment:
        rating = max(1, min(5, rating))
        db = get_db()
        db.execute(
            "INSERT INTO reviews (customer_name, village, rating, comment, is_approved, created_at) VALUES (?, ?, ?, ?, 0, ?)",
            (name, village, rating, comment, today_str())
        )
        db.commit()
        db.close()
        flash("धन्यवाद! आपकी राय भेज दी गई है, एडमिन अप्रूवल के बाद वेबसाइट पर दिखेगी।", "success")
    return redirect(url_for("home"))


@app.route("/login", methods=["GET", "POST"])
def login():
    settings = get_settings()
    if request.method == "POST":
        action = request.form.get("action", "login")
        db = get_db()

        if action == "login":
            phone = request.form.get("phone", "").strip()
            password = request.form.get("password", "").strip()
            user = db.fetchone("SELECT * FROM users WHERE phone = ?", (phone,))
            if user and check_password_hash(user["password_hash"], password):
                if int(user.get("is_active", 0)) != 1 and user.get("role") != "admin":
                    db.close()
                    flash("आपका खाता अभी एडमिन अप्रूवल की प्रतीक्षा में है या निष्क्रिय है। कृपया संदीप डिजिटल सेवा केंद्र से संपर्क करें।", "error")
                    return redirect(url_for("login"))
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]
                session["user_phone"] = user["phone"]
                session["role"] = user["role"]
                db.close()
                flash(f"स्वागत है, {user['name']}!", "success")
                return redirect(url_for("admin_panel") if user["role"] == "admin" else url_for("home"))
            db.close()
            flash("गलत मोबाइल नंबर या पासवर्ड!", "error")
            return redirect(url_for("login"))

        elif action == "register":
            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            email = request.form.get("email", "").strip()
            password = request.form.get("password", "").strip()
            if not name or not phone or not password:
                db.close()
                flash("कृपया नाम, मोबाइल नंबर और पासवर्ड ज़रूर भरें।", "error")
                return redirect(url_for("login"))
            exists = db.fetchone("SELECT id FROM users WHERE phone = ?", (phone,))
            if exists:
                db.close()
                flash("यह मोबाइल नंबर पहले से रजिस्टर है। कृपया लॉगिन करें।", "error")
                return redirect(url_for("login"))
            # Manual admin approval required (is_active = 0 by default)
            db.execute(
                "INSERT INTO users (name, phone, email, password_hash, role, is_active, created_at) VALUES (?, ?, ?, ?, 'member', 0, ?)",
                (name, phone, email, generate_password_hash(password), now_ist().strftime("%Y-%m-%d %H:%M"))
            )
            db.commit()
            db.close()
            flash("रजिस्ट्रेशन अनुरोध प्राप्त हुआ! एडमिन (संदीप कुमार) द्वारा अप्रूव होने के बाद आप लॉगिन कर सकेंगे।", "success")
            return redirect(url_for("login"))

        elif action == "forgot":
            if settings.get("public_forgot_enabled") != "1":
                db.close()
                flash("पब्लिक पासवर्ड रीसेट अभी बंद है। कृपया संदीप डिजिटल सेवा केंद्र से संपर्क करें।", "error")
                return redirect(url_for("login"))
            phone = request.form.get("phone", "").strip()
            email = request.form.get("email", "").strip().lower()
            new_pass = request.form.get("new_password", "").strip()
            user = db.fetchone("SELECT * FROM users WHERE phone = ? AND role = 'member'", (phone,))
            if not user or not email or (user.get("email") or "").strip().lower() != email:
                db.close()
                flash("मोबाइल नंबर और रजिस्टर्ड Gmail ID मेल नहीं खा रही है।", "error")
                return redirect(url_for("login"))
            if len(new_pass) < 4:
                db.close()
                flash("नया पासवर्ड कम से कम 4 अक्षरों का रखें।", "error")
                return redirect(url_for("login"))
            db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(new_pass), user["id"]))
            db.commit()
            db.close()
            flash("पासवर्ड सफलतापूर्वक बदल गया है! अब नए पासवर्ड से लॉगिन करें।", "success")
            return redirect(url_for("login"))

        db.close()

    return render_template("login.html")


@app.route("/change-password", methods=["POST"])
@login_required
def change_password():
    old_pass = request.form.get("old_password", "").strip()
    new_pass = request.form.get("new_password", "").strip()
    uid = session.get("user_id")
    db = get_db()
    user = db.fetchone("SELECT * FROM users WHERE id = ?", (uid,))
    if not user or not check_password_hash(user["password_hash"], old_pass):
        db.close()
        flash("पुराना पासवर्ड गलत है!", "error")
        return redirect(request.referrer or url_for("home"))
    if len(new_pass) < 4:
        db.close()
        flash("नया पासवर्ड कम से कम 4 अक्षरों का होना चाहिए।", "error")
        return redirect(request.referrer or url_for("home"))
    db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(new_pass), uid))
    db.commit()
    db.close()
    flash("आपका पासवर्ड सफलतापूर्वक बदल दिया गया है!", "success")
    return redirect(request.referrer or url_for("home"))


@app.route("/logout")
def logout():
    session.clear()
    flash("आप लॉगआउट हो गए हैं।", "success")
    return redirect(url_for("home"))


@app.route("/admin")
@admin_required
def admin_panel():
    settings = get_settings()
    db = get_db()
    t_str = today_str()

    dv = db.fetchone("SELECT views FROM daily_views WHERE view_date = ?", (t_str,))
    today_views = dv["views"] if dv else 0
    total_views = int(settings.get("total_site_views", "0") or 0)
    today_unique = db.fetchone("SELECT COUNT(*) as c FROM visitor_logs WHERE visit_date = ?", (t_str,))["c"]
    total_unique = db.fetchone("SELECT COUNT(*) as c FROM visitor_logs")["c"]

    services = db.fetchall("""
        SELECT *, (COALESCE(boost_clicks, 0) + COALESCE(real_clicks, 0)) AS total_score
        FROM services
        ORDER BY sort_order ASC, id ASC
    """)
    total_service_clicks = sum(int(s.get("real_clicks") or 0) for s in services)
    total_service_score = sum(int(s.get("total_score") or 0) for s in services)

    banners = db.fetchall("SELECT * FROM banners ORDER BY id DESC")
    notices = db.fetchall("SELECT * FROM notices ORDER BY id DESC")
    total_ad_views = sum(int(b.get("views_count") or 0) for b in banners) + sum(int(n.get("views_count") or 0) for n in notices)
    total_ad_clicks = sum(int(b.get("clicks_count") or 0) for b in banners) + sum(int(n.get("clicks_count") or 0) for n in notices)

    members = db.fetchall("SELECT * FROM users WHERE role != 'admin' ORDER BY id DESC")
    helplines = db.fetchall("SELECT * FROM helplines ORDER BY sort_order ASC, id ASC")
    reviews = db.fetchall("SELECT * FROM reviews ORDER BY id DESC")

    db.close()

    return render_template(
        "admin.html",
        today_views=today_views,
        total_views=total_views,
        today_unique=today_unique,
        total_unique=total_unique,
        services=services,
        total_service_clicks=total_service_clicks,
        total_service_score=total_service_score,
        banners=banners,
        notices=notices,
        total_ad_views=total_ad_views,
        total_ad_clicks=total_ad_clicks,
        members=members,
        helplines=helplines,
        reviews=reviews,
        is_pg_connected=USE_PG
    )


@app.route("/admin/save-settings", methods=["POST"])
@admin_required
def admin_save_settings():
    checkbox_keys = [
        "all_scroll_enabled", "banner_show", "banner_scroll_enabled", "banner_slide_enabled",
        "notice_show", "notice_scroll_enabled", "recent_enabled",
        "recent_tabs_enabled", "recent_auto_slide", "public_forgot_enabled",
        "whatsapp_docs_enabled", "order_from_us_enabled", "portal_share_enabled",
        "maintenance_mode", "center_status_show",
        "center_is_open", "helpline_show", "reviews_show", "quick_desk_show"
    ]
    for k in DEFAULT_SETTINGS.keys():
        if k == "total_site_views":
            continue
        if k in checkbox_keys:
            update_setting(k, "1" if request.form.get(k) == "1" else "0")
        elif k in request.form:
            update_setting(k, request.form.get(k, "").strip())

    new_admin_id = request.form.get("admin_login_id", "").strip()
    if new_admin_id:
        db = get_db()
        db.execute("UPDATE users SET phone = ? WHERE id = ?", (new_admin_id, session.get("user_id")))
        db.commit()
        db.close()
        session["user_phone"] = new_admin_id

    flash("सभी सेटिंग्स सुरक्षित सेव हो गई हैं!", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/service/save", methods=["POST"])
@admin_required
def admin_save_service():
    sid = request.form.get("service_id", "").strip()
    title = request.form.get("title", "").strip()
    subtitle = request.form.get("subtitle", "").strip()
    url = request.form.get("url", "").strip()
    category = request.form.get("category", "अन्य सेवाएँ").strip() or "अन्य सेवाएँ"
    icon = request.form.get("icon", "🌐").strip() or "🌐"
    sort_order = int(request.form.get("sort_order", 100) or 100)
    boost_clicks = int(request.form.get("boost_clicks", 0) or 0)
    required_docs = request.form.get("required_docs", "").strip()
    service_fee = request.form.get("service_fee", "").strip()
    show_wa = 1 if request.form.get("show_whatsapp_order") == "1" else 0
    is_active = 1 if request.form.get("is_active") == "1" else 0

    if not title or not url:
        flash("सेवा का नाम और लिंक ज़रूरी है।", "error")
        return redirect(url_for("admin_panel"))

    db = get_db()
    if sid:
        db.execute("""
            UPDATE services
            SET title=?, subtitle=?, url=?, category=?, icon=?, sort_order=?,
                boost_clicks=?, required_docs=?, service_fee=?, show_whatsapp_order=?, is_active=?
            WHERE id=?
        """, (title, subtitle, url, category, icon, sort_order, boost_clicks, required_docs, service_fee, show_wa, is_active, int(sid)))
        flash("सेवा अपडेट हो गई है!", "success")
    else:
        db.execute("""
            INSERT INTO services (title, subtitle, url, category, icon, sort_order, boost_clicks, required_docs, service_fee, show_whatsapp_order, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (title, subtitle, url, category, icon, sort_order, boost_clicks, required_docs, service_fee, show_wa, is_active))
        flash("नई सेवा जुड़ गई है!", "success")
    db.commit()
    db.close()
    return redirect(url_for("admin_panel"))


@app.route("/admin/service/delete/<int:sid>", methods=["POST"])
@admin_required
def admin_delete_service(sid):
    db = get_db()
    db.execute("DELETE FROM services WHERE id = ?", (sid,))
    db.execute("DELETE FROM service_clicks WHERE service_id = ?", (sid,))
    db.commit()
    db.close()
    flash("सेवा हटा दी गई है।", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/banner/save", methods=["POST"])
@admin_required
def admin_save_banner():
    bid = request.form.get("banner_id", "").strip()
    text_content = request.form.get("text_content", "").strip()
    image_data = request.form.get("image_data", "").strip()
    link_url = request.form.get("link_url", "").strip()
    is_active = 1 if request.form.get("is_active") == "1" else 0

    db = get_db()
    if bid:
        if image_data:
            db.execute(
                "UPDATE banners SET text_content=?, image_data=?, link_url=?, is_active=? WHERE id=?",
                (text_content, image_data, link_url, is_active, int(bid))
            )
        else:
            db.execute(
                "UPDATE banners SET text_content=?, link_url=?, is_active=? WHERE id=?",
                (text_content, link_url, is_active, int(bid))
            )
        flash("बैनर अपडेट हो गया है!", "success")
    else:
        db.execute(
            "INSERT INTO banners (text_content, image_data, link_url, is_active) VALUES (?, ?, ?, ?)",
            (text_content, image_data, link_url, is_active)
        )
        flash("नया बैनर जुड़ गया है!", "success")
    db.commit()
    db.close()
    return redirect(url_for("admin_panel"))


@app.route("/admin/banner/delete/<int:bid>", methods=["POST"])
@admin_required
def admin_delete_banner(bid):
    db = get_db()
    db.execute("DELETE FROM banners WHERE id = ?", (bid,))
    db.commit()
    db.close()
    flash("बैनर हटा दिया गया है।", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/notice/save", methods=["POST"])
@admin_required
def admin_save_notice():
    nid = request.form.get("notice_id", "").strip()
    text_content = request.form.get("text_content", "").strip()
    is_active = 1 if request.form.get("is_active") == "1" else 0
    if not text_content:
        flash("नोटिस टेक्स्ट लिखें।", "error")
        return redirect(url_for("admin_panel"))
    db = get_db()
    if nid:
        db.execute("UPDATE notices SET text_content=?, is_active=? WHERE id=?", (text_content, is_active, int(nid)))
        flash("नोटिस अपडेट हो गया!", "success")
    else:
        db.execute("INSERT INTO notices (text_content, is_active) VALUES (?, ?)", (text_content, is_active))
        flash("नया नोटिस जुड़ गया!", "success")
    db.commit()
    db.close()
    return redirect(url_for("admin_panel"))


@app.route("/admin/notice/delete/<int:nid>", methods=["POST"])
@admin_required
def admin_delete_notice(nid):
    db = get_db()
    db.execute("DELETE FROM notices WHERE id = ?", (nid,))
    db.commit()
    db.close()
    flash("नोटिस हटा दिया गया।", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/member/toggle/<int:uid>", methods=["POST"])
@admin_required
def admin_toggle_member(uid):
    db = get_db()
    u = db.fetchone("SELECT is_active FROM users WHERE id = ? AND role != 'admin'", (uid,))
    if u:
        new_st = 0 if int(u["is_active"]) == 1 else 1
        db.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_st, uid))
        db.commit()
        flash("सदस्य की स्थिति बदल दी गई है।", "success")
    db.close()
    return redirect(url_for("admin_panel"))


@app.route("/admin/member/reset-pass/<int:uid>", methods=["POST"])
@admin_required
def admin_reset_member_pass(uid):
    new_pass = request.form.get("new_password", "").strip()
    if len(new_pass) < 4:
        flash("पासवर्ड कम से कम 4 अक्षरों का रखें।", "error")
        return redirect(url_for("admin_panel"))
    db = get_db()
    db.execute("UPDATE users SET password_hash = ? WHERE id = ? AND role != 'admin'", (generate_password_hash(new_pass), uid))
    db.commit()
    db.close()
    flash("सदस्य का नया पासवर्ड सेट कर दिया गया है!", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/helpline/save", methods=["POST"])
@admin_required
def admin_save_helpline():
    hid = request.form.get("helpline_id", "").strip()
    title = request.form.get("title", "").strip()
    number = request.form.get("number", "").strip()
    icon = request.form.get("icon", "📞").strip() or "📞"
    sort_order = int(request.form.get("sort_order", 1) or 1)
    is_active = 1 if request.form.get("is_active") == "1" else 0
    if title and number:
        db = get_db()
        if hid:
            db.execute("UPDATE helplines SET title=?, number=?, icon=?, sort_order=?, is_active=? WHERE id=?",
                       (title, number, icon, sort_order, is_active, int(hid)))
        else:
            db.execute("INSERT INTO helplines (title, number, icon, sort_order, is_active) VALUES (?, ?, ?, ?, ?)",
                       (title, number, icon, sort_order, is_active))
        db.commit()
        db.close()
        flash("हेल्पलाइन नंबर सेव हो गया!", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/helpline/delete/<int:hid>", methods=["POST"])
@admin_required
def admin_delete_helpline(hid):
    db = get_db()
    db.execute("DELETE FROM helplines WHERE id = ?", (hid,))
    db.commit()
    db.close()
    flash("हेल्पलाइन हटा दी गई।", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/review/approve/<int:rid>", methods=["POST"])
@admin_required
def admin_approve_review(rid):
    db = get_db()
    r = db.fetchone("SELECT is_approved FROM reviews WHERE id = ?", (rid,))
    if r:
        db.execute("UPDATE reviews SET is_approved = ? WHERE id = ?", (0 if int(r["is_approved"]) == 1 else 1, rid))
        db.commit()
    db.close()
    flash("राय की स्थिति अपडेट हो गई।", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/review/delete/<int:rid>", methods=["POST"])
@admin_required
def admin_delete_review(rid):
    db = get_db()
    db.execute("DELETE FROM reviews WHERE id = ?", (rid,))
    db.commit()
    db.close()
    flash("राय हटा दी गई।", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/backup/download")
@admin_required
def admin_backup_download():
    db = get_db()
    backup_data = {
        "exported_at": now_ist().strftime("%Y-%m-%d %H:%M:%S"),
        "settings": db.fetchall("SELECT * FROM settings"),
        "services": db.fetchall("SELECT * FROM services"),
        "banners": db.fetchall("SELECT * FROM banners"),
        "notices": db.fetchall("SELECT * FROM notices"),
        "helplines": db.fetchall("SELECT * FROM helplines"),
        "reviews": db.fetchall("SELECT * FROM reviews"),
        "users": db.fetchall("SELECT * FROM users")
    }
    db.close()
    filename = f"sdp-backup-{today_str()}.json"
    return Response(
        json.dumps(backup_data, ensure_ascii=False, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": f"attachment;filename={filename}"}
    )


@app.route("/admin/backup/restore", methods=["POST"])
@admin_required
def admin_backup_restore():
    f = request.files.get("backup_file")
    if not f:
        flash("कृपया बैकअप .json फ़ाइल चुनें।", "error")
        return redirect(url_for("admin_panel"))
    try:
        data = json.loads(f.read().decode("utf-8"))
        db = get_db()
        if "settings" in data:
            for row in data["settings"]:
                ex = db.fetchone("SELECT k FROM settings WHERE k = ?", (row["k"],))
                if ex:
                    db.execute("UPDATE settings SET v = ? WHERE k = ?", (row["v"], row["k"]))
                else:
                    db.execute("INSERT INTO settings (k, v) VALUES (?, ?)", (row["k"], row["v"]))

        if "services" in data:
            db.execute("DELETE FROM services")
            for s in data["services"]:
                db.execute("""
                    INSERT INTO services (title, subtitle, url, category, icon, sort_order, boost_clicks, real_clicks, required_docs, service_fee, show_whatsapp_order, is_active)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    s.get("title"), s.get("subtitle", ""), s.get("url"), s.get("category", "अन्य सेवाएँ"),
                    s.get("icon", "🌐"), s.get("sort_order", 100), s.get("boost_clicks", 0),
                    s.get("real_clicks", 0), s.get("required_docs", ""), s.get("service_fee", ""),
                    s.get("show_whatsapp_order", 1), s.get("is_active", 1)
                ))

        if "banners" in data:
            db.execute("DELETE FROM banners")
            for b in data["banners"]:
                db.execute("INSERT INTO banners (text_content, image_data, link_url, views_count, clicks_count, is_active) VALUES (?, ?, ?, ?, ?, ?)",
                           (b.get("text_content", ""), b.get("image_data", ""), b.get("link_url", ""), b.get("views_count", 0), b.get("clicks_count", 0), b.get("is_active", 1)))

        if "notices" in data:
            db.execute("DELETE FROM notices")
            for n in data["notices"]:
                db.execute("INSERT INTO notices (text_content, views_count, clicks_count, is_active) VALUES (?, ?, ?, ?)",
                           (n.get("text_content", ""), n.get("views_count", 0), n.get("clicks_count", 0), n.get("is_active", 1)))

        if "helplines" in data:
            db.execute("DELETE FROM helplines")
            for h in data["helplines"]:
                db.execute("INSERT INTO helplines (title, number, icon, sort_order, is_active) VALUES (?, ?, ?, ?, ?)",
                           (h.get("title"), h.get("number"), h.get("icon", "📞"), h.get("sort_order", 1), h.get("is_active", 1)))

        if "users" in data:
            for u in data["users"]:
                if u.get("role") == "admin":
                    continue
                ex = db.fetchone("SELECT id FROM users WHERE phone = ?", (u.get("phone"),))
                if not ex:
                    db.execute("INSERT INTO users (name, phone, email, password_hash, role, is_active, created_at) VALUES (?, ?, ?, ?, 'member', ?, ?)",
                               (u.get("name"), u.get("phone"), u.get("email", ""), u.get("password_hash"), u.get("is_active", 0), u.get("created_at", today_str())))

        db.commit()
        db.close()
        flash("पूरा बैकअप सफलतापूर्वक Restore हो गया है!", "success")
    except Exception as e:
        flash(f"बैकअप फाइल पढ़ने में त्रुटि: {e}", "error")
    return redirect(url_for("admin_panel"))


@app.route("/app-icon.png")
def dynamic_app_icon():
    settings = get_settings()
    img_data = (settings.get("profile_image") or "").strip()
    if img_data.startswith("data:image") and "," in img_data:
        try:
            header, b64_str = img_data.split(",", 1)
            mime = header.split(";")[0].replace("data:", "") or "image/png"
            raw_bytes = base64.b64decode(b64_str)
            return Response(raw_bytes, mimetype=mime)
        except Exception:
            pass
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
      <rect width="512" height="512" rx="110" fill="#0f172a"/>
      <circle cx="256" cy="256" r="210" fill="#f59e0b"/>
      <text x="256" y="290" font-family="sans-serif" font-size="145" font-weight="900" fill="#0f172a" text-anchor="middle">SDP</text>
    </svg>"""
    return Response(svg, mimetype="image/svg+xml")


@app.route("/manifest.json")
def dynamic_manifest():
    settings = get_settings()
    short_name = f"{settings.get('brand_short', 'SDP')} Seva"
    manifest = {
        "name": settings.get("site_title", "संदीप डिजिटल सेवा केंद्र"),
        "short_name": short_name,
        "start_url": "/",
        "display": "standalone",
        "background_color": "#f4f6f9",
        "theme_color": "#0f172a",
        "icons": [
            {
                "src": "/app-icon.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any maskable"
            },
            {
                "src": "/app-icon.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any maskable"
            }
        ]
    }
    return Response(json.dumps(manifest, ensure_ascii=False), mimetype="application/manifest+json")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
