import os
import sqlite3
import json
import base64
import random
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from werkzeug.security import generate_password_hash, check_password_hash
import requests

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "sandeep_digital_seva_dhadhwa_2026_secret")
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB max upload

DB_PATH = os.environ.get("DB_PATH", "sandeep_seva.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    # Settings table (key-value)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    # Users table (admin & customers)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            mobile TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'customer',
            membership_status TEXT DEFAULT 'none',
            membership_expires_at TEXT,
            favorites_json TEXT DEFAULT '[]',
            recent_json TEXT DEFAULT '[]',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Services table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            subtitle TEXT DEFAULT '',
            category TEXT DEFAULT 'सरकारी सेवाएँ',
            url TEXT NOT NULL,
            icon TEXT DEFAULT '🌐',
            keywords TEXT DEFAULT '',
            open_count INTEGER DEFAULT 0,
            boost_multiplier INTEGER DEFAULT 1,
            is_paid INTEGER DEFAULT 0,
            fee_amount INTEGER DEFAULT 10,
            show_on_home INTEGER DEFAULT 1,
            show_in_category INTEGER DEFAULT 1,
            show_in_search INTEGER DEFAULT 1,
            allow_in_popular INTEGER DEFAULT 1,
            show_whatsapp INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Banners & Notices table (with persistent base64 or URL image + fair rotation stats)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS banners (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slot_type TEXT DEFAULT 'banner',
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            image_data TEXT DEFAULT '',
            link_url TEXT DEFAULT '',
            is_active INTEGER DEFAULT 1,
            views_count INTEGER DEFAULT 0,
            clicks_count INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Membership Payments table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            user_name TEXT,
            user_mobile TEXT,
            amount INTEGER DEFAULT 10,
            utr_number TEXT NOT NULL,
            screenshot_data TEXT DEFAULT '',
            status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            approved_at TEXT
        )
    """)

    # About / Contact Submissions (service_request, ad_inquiry, suggestion)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            box_type TEXT NOT NULL,
            sender_name TEXT NOT NULL,
            sender_mobile TEXT NOT NULL,
            subject TEXT DEFAULT '',
            message TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Safe column migrations for existing DBs
    existing_service_cols = [r["name"] for r in cur.execute("PRAGMA table_info(services)").fetchall()]
    migrations = [
        ("boost_multiplier", "INTEGER DEFAULT 1"),
        ("is_paid", "INTEGER DEFAULT 0"),
        ("fee_amount", "INTEGER DEFAULT 10"),
        ("show_on_home", "INTEGER DEFAULT 1"),
        ("show_in_category", "INTEGER DEFAULT 1"),
        ("show_in_search", "INTEGER DEFAULT 1"),
        ("allow_in_popular", "INTEGER DEFAULT 1"),
        ("show_whatsapp", "INTEGER DEFAULT 0"),
        ("keywords", "TEXT DEFAULT ''"),
    ]
    for col, col_def in migrations:
        if col not in existing_service_cols:
            cur.execute(f"ALTER TABLE services ADD COLUMN {col} {col_def}")

    # Default settings
    default_settings = {
        "site_name": "संदीप डिजिटल सेवा केंद्र",
        "site_tagline": "ढ़ाढ़वा पंचायत, नवलपुर, योगापट्टी, पश्चिमी चंपारण (बिहार) — सभी सरकारी व डिजिटल सेवाएँ एक क्लिक में",
        "owner_name": "संदीप कुमार",
        "contact_mobile": "9798609313",
        "whatsapp_number": "919798609313",
        "upi_id": "9798609313@ybl",
        "upi_qr_image": "",
        "profile_photo": "",
        "show_banner_section": "1",
        "show_notice_section": "1",
        "show_recent_section": "1",
        "recent_limit": "10",
        "popular_limit": "8",
        "show_paid_section": "0",          # Default OFF as requested
        "paid_system_enabled": "0",        # Default OFF (Free mode initially)
        "monthly_charge": "10",
        "membership_days": "30",
        "global_whatsapp_service": "0",    # Default OFF on all service cards
        "show_contact_whatsapp": "0",      # Hide/Show WhatsApp contact button
        "show_contact_call": "1",          # Hide/Show Call button
        "show_box_service_req": "1",       # Hide/Show Request New Service box
        "show_box_advertise": "1",         # Hide/Show Advertise With Us box
        "show_box_suggestion": "1",        # Hide/Show Suggestion box
        "gemini_api_key": "",
        "about_text": "संदीप डिजिटल सेवा केंद्र (ढ़ाढ़वा पंचायत) का उद्देश्य ग्रामीण नागरिकों को बिना किसी भटकाव के सीधे आय, जाति, निवास, राशन कार्ड, किसान पंजीकरण, पैन कार्ड और अन्य सरकारी पोर्टल की सुविधा उपलब्ध कराना है।"
    }
    for k, v in default_settings.items():
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

    # Create default admin if no admin exists
    admin_exists = cur.execute("SELECT id FROM users WHERE role = 'admin'").fetchone()
    if not admin_exists:
        cur.execute(
            "INSERT INTO users (name, mobile, password_hash, role) VALUES (?, ?, ?, 'admin')",
            ("Sandeep Kumar (Admin)", "admin", generate_password_hash("sandeep123"))
        )

    # Seed initial rural Bihar & CSC services if table is empty
    svc_count = cur.execute("SELECT COUNT(*) as c FROM services").fetchone()["c"]
    if svc_count == 0:
        initial_services = [
            ("आय प्रमाण पत्र (Income Certificate)", "RTPS बिहार — सीधा आय आवेदन लिंक", "प्रमाण पत्र (RTPS)", "https://serviceonline.bihar.gov.in/", "📄", "aay income aaye आय प्रमाण पत्र rtps", 48, 1, 0, 10, 1, 1, 1, 1, 0),
            ("जाति प्रमाण पत्र (Caste Certificate)", "RTPS बिहार — सीधा जाति आवेदन लिंक", "प्रमाण पत्र (RTPS)", "https://serviceonline.bihar.gov.in/", "📋", "jati caste jaati जाति प्रमाण पत्र rtps", 45, 1, 0, 10, 1, 1, 1, 1, 0),
            ("निवास / आवासीय प्रमाण पत्र", "RTPS बिहार — सीधा निवास आवेदन लिंक", "प्रमाण पत्र (RTPS)", "https://serviceonline.bihar.gov.in/", "🏠", "niwas nivas awasiya residence निवास आवासीय rtps", 44, 1, 0, 10, 1, 1, 1, 1, 0),
            ("प्रमाण पत्र डाउनलोड (RTPS)", "आवेदन संख्या से सर्टिफिकेट डाउनलोड करें", "प्रमाण पत्र (RTPS)", "https://serviceonline.bihar.gov.in/", "⬇️", "download certificate rtps डाउनलोड", 40, 1, 0, 10, 1, 1, 1, 1, 0),
            ("PM-KISAN सम्मान निधि स्टेटस", "किस्त और e-KYC की स्थिति जाँचें", "किसान सेवाएँ", "https://pmkisan.gov.in/", "🌾", "pm kisan paisa 2000 kist kyc किसान", 42, 1, 0, 10, 1, 1, 1, 1, 0),
            ("बिहार किसान पंजीकरण (DBT)", "डीबीटी कृषि विभाग पंजीकरण व पावती", "किसान सेवाएँ", "https://dbtagriculture.bihar.gov.in/", "🚜", "kisan panjikaran dbt bihar किसान रजिस्ट्रेशन", 36, 1, 0, 10, 1, 1, 1, 1, 0),
            ("राशन कार्ड विवरण (EPDS Bihar)", "राशन कार्ड लिस्ट व नाम जोड़ने की जानकारी", "राशन व खाद्य", "http://epds.bihar.gov.in/", "🍚", "ration card epds anaj राशन कार्ड", 39, 1, 0, 10, 1, 1, 1, 1, 0),
            ("आधार कार्ड डाउनलोड / स्टेटस", "UIDAI myAadhaar आधिकारिक पोर्टल", "आधार व पैन", "https://myaadhaar.uidai.gov.in/", "🪪", "aadhaar aadhar adhar download आधार कार्ड", 50, 1, 0, 10, 1, 1, 1, 1, 0),
            ("नया पैन कार्ड / सुधार (NSDL)", "ऑनलाइन PAN आवेदन व ई-पैन डाउनलोड", "आधार व पैन", "https://www.onlineservices.nsdl.com/paam/endUserRegisterContact.html", "💳", "pan card nsdl pen पैन कार्ड", 34, 1, 0, 10, 1, 1, 1, 1, 0),
            ("वोटर आईडी कार्ड (NVSP)", "नया वोटर कार्ड, सुधार व EPIC डाउनलोड", "पहचान पत्र", "https://voters.eci.gov.in/", "🗳️", "voter id epic nvsp चुनाव पहचान पत्र", 30, 1, 0, 10, 1, 1, 1, 1, 0),
            ("बिजली बिल चेक व भुगतान (NBPDCL)", "उत्तर बिहार बिजली बिल देखें और जमा करें", "बिजली व बिल", "https://nbpdcl.co.in/", "💡", "bijli bill nbpdcl electricity बिजली बिल", 33, 1, 0, 10, 1, 1, 1, 1, 0),
            ("आयुष्मान भारत कार्ड (PMJAY)", "5 लाख तक मुफ्त इलाज कार्ड लिस्ट व डाउनलोड", "स्वास्थ्य व बीमा", "https://beneficiary.nha.gov.in/", "🏥", "ayushman card pmjay golden card आयुष्मान", 31, 1, 0, 10, 1, 1, 1, 1, 0),
            ("दाखिल-खारिज व जमाबंदी (भूमि बिहार)", "जमीन की रसीद, खाता-खेसरा व दाखिल-खारिज", "जमीन व राजस्व", "http://biharbhumi.bihar.gov.in/", "🗺️", "jamin rasid dakhil kharij jamabandi भूमि बिहार", 37, 1, 1, 10, 1, 1, 1, 1, 0),
            ("मैट्रिक / इंटर रिजल्ट व एडमिट कार्ड", "BSEB बिहार बोर्ड परीक्षा अपडेट", "शिक्षा व छात्रवृत्ति", "http://biharboardonline.bihar.gov.in/", "🎓", "bseb result matric inter admit card रिजल्ट", 28, 1, 0, 10, 0, 1, 1, 1, 0),
            ("ई-श्रम कार्ड पंजीकरण (e-Shram)", "असंगठित कामगार कार्ड बनाएं व अपडेट करें", "सरकारी योजनाएँ", "https://eshram.gov.in/", "👷", "eshram shramik card ई श्रम कार्ड", 25, 1, 0, 10, 0, 1, 1, 1, 0),
        ]
        cur.executemany("""
            INSERT INTO services (
                title, subtitle, category, url, icon, keywords, open_count, boost_multiplier,
                is_paid, fee_amount, show_on_home, show_in_category, show_in_search, allow_in_popular, show_whatsapp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, initial_services)

    # Seed default banner and notice if empty
    b_count = cur.execute("SELECT COUNT(*) as c FROM banners").fetchone()["c"]
    if b_count == 0:
        cur.execute("""
            INSERT INTO banners (slot_type, title, description, image_data, link_url, is_active)
            VALUES ('banner', 'संदीप डिजिटल सेवा केंद्र — ढ़ाढ़वा पंचायत में आपका स्वागत है',
                    'आय, जाति, निवास, किसान पंजीकरण, पैन कार्ड, आधार और सभी सरकारी सेवाओं के सीधे लिंक अब एक ही जगह।', '', '', 1)
        """)
        cur.execute("""
            INSERT INTO banners (slot_type, title, description, image_data, link_url, is_active)
            VALUES ('notice', '📢 जरूरी सूचना: सभी सरकारी प्रमाण पत्रों के लिए सीधा लिंक उपलब्ध है',
                    'ऊपर सर्च बॉक्स में सेवा का नाम (जैसे आय, जाति, निवास, राशन) लिखें और सीधे पोर्टल खोलें।', '', '', 1)
        """)

    conn.commit()
    conn.close()


init_db()


def get_settings():
    conn = get_db()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    conn.close()
    return {r["key"]: r["value"] for r in rows}


def get_current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    if not user:
        conn.close()
        session.clear()
        return None

    # Auto-expire membership check
    user_dict = dict(user)
    if user_dict.get("membership_status") == "active" and user_dict.get("membership_expires_at"):
        try:
            exp = datetime.fromisoformat(user_dict["membership_expires_at"])
            if datetime.now() >= exp:
                conn.execute("UPDATE users SET membership_status = 'expired' WHERE id = ?", (uid,))
                conn.commit()
                user_dict["membership_status"] = "expired"
        except Exception:
            pass
    conn.close()
    return user_dict


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user or user["role"] != "admin":
            flash("कृपया पहले Admin लॉगिन करें।", "error")
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated


def file_to_data_uri(file_storage):
    if not file_storage or not file_storage.filename:
        return ""
    data = file_storage.read()
    if not data:
        return ""
    mime = file_storage.mimetype or "image/png"
    b64 = base64.b64encode(data).decode("utf-8")
    return f"data:{mime};base64,{b64}"


@app.context_processor
def inject_globals():
    return {
        "cfg": get_settings(),
        "current_user": get_current_user()
    }


# ==================== PUBLIC ROUTES ====================

@app.route("/")
def home():
    cfg = get_settings()
    user = get_current_user()
    conn = get_db()

    all_svcs = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY id DESC").fetchall()]
    for s in all_svcs:
        s["popularity_score"] = int(s["open_count"] or 0) * max(1, int(s["boost_multiplier"] or 1))

    # Most Popular: sorted by popularity_score (even if hidden from Home list, if allow_in_popular=1)
    popular_limit = int(cfg.get("popular_limit", 8) or 8)
    popular_svcs = sorted(
        [s for s in all_svcs if int(s.get("allow_in_popular", 1)) == 1],
        key=lambda x: (x["popularity_score"], x["id"]),
        reverse=True
    )[:popular_limit]

    # Paid / Membership services (1-line slider, hidden by default via cfg.show_paid_section)
    paid_svcs = [s for s in all_svcs if int(s.get("is_paid", 0)) == 1]

    # Home visible services
    home_svcs = [s for s in all_svcs if int(s.get("show_on_home", 1)) == 1]

    # Category list (only services with show_in_category=1)
    cat_svcs = [s for s in all_svcs if int(s.get("show_in_category", 1)) == 1]
    categories = sorted(list({s["category"] for s in cat_svcs if s["category"]}))

    # Recent used & Favorites for logged-in user (or session fallback)
    recent_ids = []
    fav_ids = []
    if user:
        try:
            recent_ids = json.loads(user.get("recent_json") or "[]")
            fav_ids = json.loads(user.get("favorites_json") or "[]")
        except Exception:
            pass
    else:
        recent_ids = session.get("guest_recent", [])
        fav_ids = session.get("guest_fav", [])

    svc_map = {s["id"]: s for s in all_svcs}
    recent_limit = int(cfg.get("recent_limit", 10) or 10)
    recent_svcs = [svc_map[i] for i in recent_ids if i in svc_map][:recent_limit]
    fav_svcs = [svc_map[i] for i in fav_ids if i in svc_map]

    # Fair rotation for Banners & Notices (least viewed shown first + slight shuffle)
    banners = [dict(r) for r in conn.execute(
        "SELECT * FROM banners WHERE slot_type='banner' AND is_active=1 ORDER BY views_count ASC, id DESC"
    ).fetchall()]
    notices = [dict(r) for r in conn.execute(
        "SELECT * FROM banners WHERE slot_type='notice' AND is_active=1 ORDER BY views_count ASC, id DESC"
    ).fetchall()]

    # Increment view count for active banners/notices
    for b in banners + notices:
        conn.execute("UPDATE banners SET views_count = views_count + 1 WHERE id = ?", (b["id"],))
    conn.commit()
    conn.close()

    return render_template(
        "home.html",
        all_svcs=all_svcs,
        home_svcs=home_svcs,
        cat_svcs=cat_svcs,
        popular_svcs=popular_svcs,
        paid_svcs=paid_svcs,
        recent_svcs=recent_svcs,
        fav_svcs=fav_svcs,
        fav_ids=fav_ids,
        categories=categories,
        banners=banners,
        notices=notices,
    )


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/submit-feedback", methods=["POST"])
def submit_feedback():
    box_type = request.form.get("box_type", "suggestion")
    sender_name = request.form.get("sender_name", "").strip()
    sender_mobile = request.form.get("sender_mobile", "").strip()
    subject = request.form.get("subject", "").strip()
    message = request.form.get("message", "").strip()

    if not sender_name or not sender_mobile or not message:
        flash("कृपया नाम, मोबाइल नंबर और संदेश जरूर भरें।", "error")
        return redirect(url_for("about"))

    conn = get_db()
    conn.execute(
        "INSERT INTO submissions (box_type, sender_name, sender_mobile, subject, message) VALUES (?, ?, ?, ?, ?)",
        (box_type, sender_name, sender_mobile, subject, message)
    )
    conn.commit()
    conn.close()
    flash("आपका संदेश सफलतापूर्वक भेज दिया गया है! धन्यवाद।", "success")
    return redirect(url_for("about"))


@app.route("/api/service-open/<int:svc_id>", methods=["POST"])
def track_service_open(svc_id):
    cfg = get_settings()
    user = get_current_user()
    conn = get_db()
    svc = conn.execute("SELECT * FROM services WHERE id = ?", (svc_id,)).fetchone()
    if not svc:
        conn.close()
        return jsonify({"ok": False, "error": "Service not found"}), 404

    svc_dict = dict(svc)
    paid_enabled = cfg.get("paid_system_enabled") == "1"

    # Check if paid access is required and system is ON
    if paid_enabled and int(svc_dict.get("is_paid", 0)) == 1:
        is_admin = user and user["role"] == "admin"
        has_active_pass = user and user.get("membership_status") == "active"
        if not is_admin and not has_active_pass:
            conn.close()
            return jsonify({
                "ok": False,
                "require_membership": True,
                "redirect_url": url_for("membership")
            })

    # Increment real open count
    conn.execute("UPDATE services SET open_count = open_count + 1 WHERE id = ?", (svc_id,))

    # Update Recent Used list
    if user:
        try:
            rec = json.loads(user.get("recent_json") or "[]")
        except Exception:
            rec = []
        if svc_id in rec:
            rec.remove(svc_id)
        rec.insert(0, svc_id)
        rec = rec[:25]
        conn.execute("UPDATE users SET recent_json = ? WHERE id = ?", (json.dumps(rec), user["id"]))
    else:
        rec = session.get("guest_recent", [])
        if svc_id in rec:
            rec.remove(svc_id)
        rec.insert(0, svc_id)
        session["guest_recent"] = rec[:25]

    conn.commit()
    conn.close()
    return jsonify({"ok": True, "url": svc_dict["url"]})


@app.route("/api/toggle-fav/<int:svc_id>", methods=["POST"])
def toggle_fav(svc_id):
    user = get_current_user()
    if user:
        conn = get_db()
        try:
            favs = json.loads(user.get("favorites_json") or "[]")
        except Exception:
            favs = []
        if svc_id in favs:
            favs.remove(svc_id)
            liked = False
        else:
            favs.insert(0, svc_id)
            liked = True
        conn.execute("UPDATE users SET favorites_json = ? WHERE id = ?", (json.dumps(favs), user["id"]))
        conn.commit()
        conn.close()
        return jsonify({"ok": True, "liked": liked})
    else:
        favs = session.get("guest_fav", [])
        if svc_id in favs:
            favs.remove(svc_id)
            liked = False
        else:
            favs.insert(0, svc_id)
            liked = True
        session["guest_fav"] = favs
        return jsonify({"ok": True, "liked": liked})


@app.route("/api/banner-click/<int:banner_id>", methods=["POST"])
def banner_click(banner_id):
    conn = get_db()
    conn.execute("UPDATE banners SET clicks_count = clicks_count + 1 WHERE id = ?", (banner_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# ==================== AI ASSISTANT API ====================

@app.route("/api/ai-chat", methods=["POST"])
def ai_chat():
    data = request.get_json(silent=True) or {}
    user_msg = (data.get("message") or "").strip()
    if not user_msg:
        return jsonify({"reply": "कृपया अपना सवाल लिखें—जैसे 'आय प्रमाण पत्र कैसे बनेगा?' या 'राशन कार्ड लिंक'।" })

    cfg = get_settings()
    api_key = (cfg.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY") or "").strip()

    conn = get_db()
    svcs = [dict(r) for r in conn.execute("SELECT title, subtitle, category, url, keywords FROM services WHERE show_in_search=1").fetchall()]
    conn.close()

    # Local smart keyword matcher fallback (always works even without API key)
    q_low = user_msg.lower()
    matched = []
    for s in svcs:
        hay = f"{s['title']} {s['subtitle']} {s['category']} {s['keywords']}".lower()
        if any(tok in hay for tok in q_low.split() if len(tok) >= 2):
            matched.append(s)

    if api_key:
        try:
            service_list_text = "\n".join([f"- {s['title']} ({s['category']}): {s['subtitle']}" for s in svcs[:35]])
            prompt = (
                f"तुम '{cfg.get('site_name', 'संदीप डिजिटल सेवा केंद्र')}' के मददगार हिंदी AI सहायक हो। "
                f"ग्रामीण यूज़र को सरल और स्पष्ट हिंदी में जवाब दो। वेबसाइट पर उपलब्ध सेवाएँ:\n{service_list_text}\n\n"
                f"यूज़र का सवाल: {user_msg}"
            )
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}",
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=12
            )
            if resp.status_code == 200:
                res_json = resp.json()
                reply_text = res_json["candidates"][0]["content"]["parts"][0]["text"]
                return jsonify({"reply": reply_text, "services": matched[:3]})
        except Exception:
            pass

    if matched:
        names = ", ".join([m["title"] for m in matched[:4]])
        reply = f"आपके सवाल से जुड़ी ये सेवाएँ हमारी वेबसाइट पर उपलब्ध हैं: **{names}**। आप ऊपर सर्च बॉक्स में नाम लिखकर या नीचे दिए लिंक से सीधे खोल सकते हैं।"
    else:
        reply = "नमस्ते! आप ऊपर Search Box में 'आय', 'जाति', 'निवास', 'राशन', 'किसान', 'पैन' या 'बिजली बिल' लिखकर सीधे सरकारी पोर्टल खोल सकते हैं।"
    return jsonify({"reply": reply, "services": matched[:3]})


# ==================== CUSTOMER AUTH & MEMBERSHIP ====================

@app.route("/customer-login", methods=["GET", "POST"])
def customer_login():
    if request.method == "POST":
        action = request.form.get("action", "login")
        mobile = request.form.get("mobile", "").strip()
        password = request.form.get("password", "").strip()
        name = request.form.get("name", "").strip()

        conn = get_db()
        if action == "register":
            if not name or not mobile or not password:
                flash("कृपया नाम, मोबाइल नंबर और पासवर्ड भरें।", "error")
                conn.close()
                return redirect(url_for("customer_login"))
            exists = conn.execute("SELECT id FROM users WHERE mobile = ?", (mobile,)).fetchone()
            if exists:
                flash("यह मोबाइल नंबर पहले से पंजीकृत है, कृपया लॉगिन करें।", "error")
                conn.close()
                return redirect(url_for("customer_login"))
            cur = conn.execute(
                "INSERT INTO users (name, mobile, password_hash, role) VALUES (?, ?, ?, 'customer')",
                (name, mobile, generate_password_hash(password))
            )
            conn.commit()
            session["user_id"] = cur.lastrowid
            conn.close()
            flash("आपका खाता बन गया है और लॉगिन हो गया है!", "success")
            return redirect(url_for("home"))
        else:
            user = conn.execute("SELECT * FROM users WHERE mobile = ? AND role = 'customer'", (mobile,)).fetchone()
            conn.close()
            if user and check_password_hash(user["password_hash"], password):
                session["user_id"] = user["id"]
                flash(f"स्वागत है, {user['name']}!", "success")
                return redirect(url_for("home"))
            flash("गलत मोबाइल नंबर या पासवर्ड।", "error")
    return render_template("login.html", is_admin_page=False)


@app.route("/admin-login", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("mobile", "").strip()
        password = request.form.get("password", "").strip()
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE mobile = ? AND role = 'admin'", (username,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            flash("Admin Dashboard में स्वागत है!", "success")
            return redirect(url_for("admin_dashboard"))
        flash("गलत Admin ID या पासवर्ड।", "error")
    return render_template("login.html", is_admin_page=True)


@app.route("/logout")
def logout():
    session.clear()
    flash("आप लॉगआउट हो गए हैं।", "success")
    return redirect(url_for("home"))


@app.route("/membership", methods=["GET", "POST"])
def membership():
    cfg = get_settings()
    user = get_current_user()
    if request.method == "POST":
        if not user:
            flash("मेंबरशिप लेने के लिए कृपया पहले Customer Login करें।", "error")
            return redirect(url_for("customer_login"))
        utr = request.form.get("utr_number", "").strip()
        ss_data = file_to_data_uri(request.files.get("screenshot"))
        if not utr:
            flash("कृपया पेमेंट का UTR / Transaction नंबर लिखें।", "error")
            return redirect(url_for("membership"))
        conn = get_db()
        conn.execute(
            "INSERT INTO payments (user_id, user_name, user_mobile, amount, utr_number, screenshot_data, status) VALUES (?, ?, ?, ?, ?, ?, 'pending')",
            (user["id"], user["name"], user["mobile"], int(cfg.get("monthly_charge", 10)), utr, ss_data)
        )
        conn.execute("UPDATE users SET membership_status = 'pending' WHERE id = ?", (user["id"],))
        conn.commit()
        conn.close()
        flash("आपका पेमेंट विवरण भेज दिया गया है! Admin द्वारा Approve होते ही 30 दिनों का समय शुरू हो जाएगा।", "success")
        return redirect(url_for("membership"))

    user_payments = []
    if user:
        conn = get_db()
        user_payments = [dict(r) for r in conn.execute(
            "SELECT * FROM payments WHERE user_id = ? ORDER BY id DESC", (user["id"],)
        ).fetchall()]
        conn.close()

    return render_template("membership.html", user_payments=user_payments)


# ==================== ADMIN DASHBOARD & ACTIONS ====================

@app.route("/admin")
@admin_required
def admin_dashboard():
    conn = get_db()
    services = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY id DESC").fetchall()]
    for s in services:
        s["popularity_score"] = int(s["open_count"] or 0) * max(1, int(s["boost_multiplier"] or 1))
    banners = [dict(r) for r in conn.execute("SELECT * FROM banners ORDER BY id DESC").fetchall()]
    payments = [dict(r) for r in conn.execute("SELECT * FROM payments ORDER BY id DESC").fetchall()]
    submissions = [dict(r) for r in conn.execute("SELECT * FROM submissions ORDER BY id DESC").fetchall()]
    users = [dict(r) for r in conn.execute("SELECT * FROM users WHERE role = 'customer' ORDER BY id DESC").fetchall()]
    conn.close()

    return render_template(
        "admin.html",
        services=services,
        banners=banners,
        payments=payments,
        submissions=submissions,
        users=users
    )


@app.route("/admin/settings", methods=["POST"])
@admin_required
def admin_save_settings():
    conn = get_db()
    text_keys = [
        "site_name", "site_tagline", "owner_name", "contact_mobile", "whatsapp_number",
        "upi_id", "recent_limit", "popular_limit", "monthly_charge", "membership_days",
        "gemini_api_key", "about_text"
    ]
    for k in text_keys:
        if k in request.form:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, request.form.get(k, "").strip()))

    toggle_keys = [
        "show_banner_section", "show_notice_section", "show_recent_section",
        "show_paid_section", "paid_system_enabled", "global_whatsapp_service",
        "show_contact_whatsapp", "show_contact_call",
        "show_box_service_req", "show_box_advertise", "show_box_suggestion"
    ]
    for k in toggle_keys:
        val = "1" if request.form.get(k) == "1" else "0"
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, val))

    # Persistent profile photo & UPI QR (stored as base64 data URI in DB or URL)
    profile_url = request.form.get("profile_photo_url", "").strip()
    profile_file = file_to_data_uri(request.files.get("profile_photo_file"))
    if profile_file:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('profile_photo', ?)", (profile_file,))
    elif profile_url:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('profile_photo', ?)", (profile_url,))

    qr_url = request.form.get("upi_qr_url", "").strip()
    qr_file = file_to_data_uri(request.files.get("upi_qr_file"))
    if qr_file:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('upi_qr_image', ?)", (qr_file,))
    elif qr_url:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('upi_qr_image', ?)", (qr_url,))

    # Optional admin credentials update
    new_admin_user = request.form.get("new_admin_username", "").strip()
    new_admin_pass = request.form.get("new_admin_password", "").strip()
    if new_admin_user:
        conn.execute("UPDATE users SET mobile = ? WHERE role = 'admin'", (new_admin_user,))
    if new_admin_pass:
        conn.execute("UPDATE users SET password_hash = ? WHERE role = 'admin'", (generate_password_hash(new_admin_pass),))

    conn.commit()
    conn.close()
    flash("सभी वेबसाइट सेटिंग्स सुरक्षित रूप से सेव हो गई हैं!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/service/save", methods=["POST"])
@admin_required
def admin_save_service():
    svc_id = request.form.get("svc_id", "").strip()
    title = request.form.get("title", "").strip()
    subtitle = request.form.get("subtitle", "").strip()
    category = request.form.get("category", "सरकारी सेवाएँ").strip() or "सरकारी सेवाएँ"
    url = request.form.get("url", "").strip()
    icon = request.form.get("icon", "🌐").strip() or "🌐"
    keywords = request.form.get("keywords", "").strip()
    open_count = int(request.form.get("open_count") or 0)
    boost_multiplier = max(1, int(request.form.get("boost_multiplier") or 1))
    is_paid = 1 if request.form.get("is_paid") == "1" else 0
    fee_amount = int(request.form.get("fee_amount") or 10)
    show_on_home = 1 if request.form.get("show_on_home") == "1" else 0
    show_in_category = 1 if request.form.get("show_in_category") == "1" else 0
    show_in_search = 1 if request.form.get("show_in_search") == "1" else 0
    allow_in_popular = 1 if request.form.get("allow_in_popular") == "1" else 0
    show_whatsapp = 1 if request.form.get("show_whatsapp") == "1" else 0

    if not title or not url:
        flash("सेवा का नाम और लिंक अनिवार्य है।", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_db()
    if svc_id:
        conn.execute("""
            UPDATE services SET
                title=?, subtitle=?, category=?, url=?, icon=?, keywords=?,
                open_count=?, boost_multiplier=?, is_paid=?, fee_amount=?,
                show_on_home=?, show_in_category=?, show_in_search=?, allow_in_popular=?, show_whatsapp=?
            WHERE id=?
        """, (
            title, subtitle, category, url, icon, keywords,
            open_count, boost_multiplier, is_paid, fee_amount,
            show_on_home, show_in_category, show_in_search, allow_in_popular, show_whatsapp, svc_id
        ))
        flash("सेवा अपडेट कर दी गई है!", "success")
    else:
        conn.execute("""
            INSERT INTO services (
                title, subtitle, category, url, icon, keywords,
                open_count, boost_multiplier, is_paid, fee_amount,
                show_on_home, show_in_category, show_in_search, allow_in_popular, show_whatsapp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            title, subtitle, category, url, icon, keywords,
            open_count, boost_multiplier, is_paid, fee_amount,
            show_on_home, show_in_category, show_in_search, allow_in_popular, show_whatsapp
        ))
        flash("नई सेवा जोड़ दी गई है!", "success")
    conn.commit()
    conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/service/delete/<int:svc_id>", methods=["POST"])
@admin_required
def admin_delete_service(svc_id):
    conn = get_db()
    conn.execute("DELETE FROM services WHERE id = ?", (svc_id,))
    conn.commit()
    conn.close()
    flash("सेवा हटा दी गई है।", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/banner/add", methods=["POST"])
@admin_required
def admin_add_banner():
    slot_type = request.form.get("slot_type", "banner")
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    link_url = request.form.get("link_url", "").strip()
    img_url = request.form.get("image_url", "").strip()
    img_file = file_to_data_uri(request.files.get("image_file"))
    image_data = img_file if img_file else img_url

    if not title:
        flash("कृपया शीर्षक लिखें।", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_db()
    conn.execute(
        "INSERT INTO banners (slot_type, title, description, image_data, link_url, is_active) VALUES (?, ?, ?, ?, ?, 1)",
        (slot_type, title, description, image_data, link_url)
    )
    conn.commit()
    conn.close()
    flash("बैनर / सूचना स्थायी रूप से जोड़ दी गई है!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/banner/toggle/<int:bid>", methods=["POST"])
@admin_required
def admin_toggle_banner(bid):
    conn = get_db()
    conn.execute("UPDATE banners SET is_active = CASE WHEN is_active=1 THEN 0 ELSE 1 END WHERE id = ?", (bid,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/banner/delete/<int:bid>", methods=["POST"])
@admin_required
def admin_delete_banner(bid):
    conn = get_db()
    conn.execute("DELETE FROM banners WHERE id = ?", (bid,))
    conn.commit()
    conn.close()
    flash("बैनर / सूचना हटा दी गई है।", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/payment/<int:pid>/<action>", methods=["POST"])
@admin_required
def admin_payment_action(pid, action):
    cfg = get_settings()
    days = int(cfg.get("membership_days", 30) or 30)
    conn = get_db()
    pay = conn.execute("SELECT * FROM payments WHERE id = ?", (pid,)).fetchone()
    if pay:
        if action == "approve":
            now = datetime.now()
            expires_at = (now + timedelta(days=days)).isoformat()
            conn.execute(
                "UPDATE payments SET status = 'approved', approved_at = ? WHERE id = ?",
                (now.isoformat(), pid)
            )
            conn.execute(
                "UPDATE users SET membership_status = 'active', membership_expires_at = ? WHERE id = ?",
                (expires_at, pay["user_id"])
            )
            flash(f"पेमेंट Approve हो गया! ठीक अभी से {days} दिनों का काउंटडाउन शुरू हो गया है।", "success")
        elif action == "reject":
            conn.execute("UPDATE payments SET status = 'rejected' WHERE id = ?", (pid,))
            conn.execute("UPDATE users SET membership_status = 'rejected' WHERE id = ?", (pay["user_id"],))
            flash("पेमेंट अस्वीकार (Reject) कर दिया गया।", "error")
    conn.commit()
    conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/submission/delete/<int:sid>", methods=["POST"])
@admin_required
def admin_delete_submission(sid):
    conn = get_db()
    conn.execute("DELETE FROM submissions WHERE id = ?", (sid,))
    conn.commit()
    conn.close()
    flash("संदेश हटा दिया गया।", "success")
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
