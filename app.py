import os, io, json, sqlite3, secrets, hmac, re, difflib
from datetime import datetime, timezone, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, jsonify
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload
import requests as http_requests

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DATABASE_PATH", os.path.join(APP_DIR, "portal.db"))
UPLOAD_DIR = os.path.join(APP_DIR, "static", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024
app.secret_key = os.environ.get("SECRET_KEY", "change-this-before-deployment")

ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH")
DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]

SYNONYMS = {
    "aadhaar": ["aadhar", "आधार", "uidai", "mobile link", "मोबाइल लिंक", "status", "स्टेटस", "update", "सुधार"],
    "pan": ["पैन", "uti", "nsdl", "pan card", "पैन कार्ड", "correction", "नया पैन"],
    "voter": ["वोटर", "मतदाता", "epic", "election", "चुनाव", "voter list", "वोटर लिस्ट", "nvsp"],
    "rtps": ["जाति", "आय", "निवास", "caste", "income", "residence", "प्रमाण पत्र", "certificate", "serviceonline"],
    "kisan": ["किसान", "pm kisan", "pmkisan", "पीएम किसान", "सम्मान निधि", "ekyc", "dbt"],
    "ayushman": ["आयुष्मान", "health", "card", "golden card", "pmjay", "nha", "इलाज"],
    "bhumi": ["भूमि", "जमीन", "जमाबंदी", "रसीद", "दाखिल खारिज", "lrc", "land"],
    "irctc": ["रेल", "टिकट", "train", "railway", "ticket", "pnr"],
    "result": ["रिजल्ट", "मार्कशीट", "marksheet", "admit card", "एडमिट कार्ड", "board", "परीक्षा", "बिहार बोर्ड"],
    "pension": ["पेंशन", "वृद्धा", "विधवा", "विकलांग", "labharthi", "लाभार्थी"],
    "digipay": ["बैंकिंग", "aeps", "पैसा", "निकासी", "banking", "csc"]
}

def db():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    return c

def add_col_if_missing(c, table, col, definition):
    cols = {r['name'] for r in c.execute(f'PRAGMA table_info({table})')}
    if col not in cols:
        c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")

def init_db():
    with db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS services(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            url TEXT NOT NULL,
            description TEXT DEFAULT '',
            keywords TEXT DEFAULT '',
            popular INTEGER DEFAULT 0,
            visible INTEGER DEFAULT 1,
            sort_order INTEGER DEFAULT 100
        )''')
        add_col_if_missing(c, 'services', 'is_paid', 'INTEGER DEFAULT 0')
        add_col_if_missing(c, 'services', 'price', 'REAL DEFAULT 0')
        add_col_if_missing(c, 'services', 'login_required', 'INTEGER DEFAULT 0')
        add_col_if_missing(c, 'services', 'membership_required', 'INTEGER DEFAULT 0')
        add_col_if_missing(c, 'services', 'icon_url', "TEXT DEFAULT ''")
        add_col_if_missing(c, 'services', 'open_count', 'INTEGER DEFAULT 0')

        c.execute('CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)')

        c.execute('''CREATE TABLE IF NOT EXISTS customers(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mobile TEXT UNIQUE NOT NULL,
            email TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            active INTEGER DEFAULT 0,
            blocked INTEGER DEFAULT 0,
            plan TEXT DEFAULT '',
            expires_at TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            last_login TEXT DEFAULT ''
        )''')
        add_col_if_missing(c, 'customers', 'full_name', "TEXT DEFAULT ''")
        add_col_if_missing(c, 'customers', 'block_reason', "TEXT DEFAULT ''")
        add_col_if_missing(c, 'customers', 'block_type', "TEXT DEFAULT ''")

        c.execute('''CREATE TABLE IF NOT EXISTS payments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER,
            amount REAL NOT NULL,
            plan TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            provider TEXT DEFAULT 'manual',
            reference TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(customer_id) REFERENCES customers(id)
        )''')
        add_col_if_missing(c, 'payments', 'screenshot', "TEXT DEFAULT ''")
        add_col_if_missing(c, 'payments', 'reject_reason', "TEXT DEFAULT ''")
        add_col_if_missing(c, 'payments', 'payment_type', "TEXT DEFAULT 'membership'")

        c.execute('''CREATE TABLE IF NOT EXISTS login_events(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER,
            mobile TEXT,
            success INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )''')

        c.execute('''CREATE TABLE IF NOT EXISTS media(
            id INTEGER PRIMARY KEY CHECK(id=1),
            logo TEXT DEFAULT '',
            banner TEXT DEFAULT '',
            profile TEXT DEFAULT ''
        )''')
        c.execute('INSERT OR IGNORE INTO media(id) VALUES(1)')
        add_col_if_missing(c, 'media', 'qr_code', "TEXT DEFAULT ''")

        c.execute('''CREATE TABLE IF NOT EXISTS headlines(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            active INTEGER DEFAULT 1,
            sort_order INTEGER DEFAULT 100
        )''')

        c.execute('''CREATE TABLE IF NOT EXISTS featured_updates(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT DEFAULT 'जरूरी अपडेट',
            url TEXT NOT NULL,
            details TEXT DEFAULT '',
            active INTEGER DEFAULT 1,
            sort_order INTEGER DEFAULT 100,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            image TEXT DEFAULT ''
        )''')
        add_col_if_missing(c, 'featured_updates', 'image', "TEXT DEFAULT ''")

        c.execute('''CREATE TABLE IF NOT EXISTS categories(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            sort_order INTEGER DEFAULT 100,
            active INTEGER DEFAULT 1
        )''')

        c.execute('''CREATE TABLE IF NOT EXISTS banners(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT DEFAULT '',
            image TEXT NOT NULL,
            link_url TEXT DEFAULT '',
            active INTEGER DEFAULT 1,
            sort_order INTEGER DEFAULT 100
        )''')

        c.execute('''CREATE TABLE IF NOT EXISTS ads(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT DEFAULT '',
            ad_type TEXT DEFAULT 'text',
            placement TEXT DEFAULT 'notice_below',
            content TEXT DEFAULT '',
            image TEXT DEFAULT '',
            link_url TEXT DEFAULT '',
            is_moving INTEGER DEFAULT 0,
            active INTEGER DEFAULT 1,
            sort_order INTEGER DEFAULT 100
        )''')

        c.execute('''CREATE TABLE IF NOT EXISTS analytics_logs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            target_id INTEGER DEFAULT 0,
            query_text TEXT DEFAULT '',
            customer_id INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )''')

        if c.execute('SELECT COUNT(*) FROM services').fetchone()[0] == 0:
            rows = [
                ("PAN कार्ड - UTI", "CSC Services", "https://www.myutiitsl.com/panonlineservices/CSCLogin", "CSC के माध्यम से नया और सुधार PAN सेवा", "pan पैन uti pan card", 1, 1, 1),
                ("PAN कार्ड - NSDL", "CSC Services", "https://egovcsc.csccloud.in/nsdl/", "CSC NSDL PAN सेवा पोर्टल", "pan पैन nsdl pan card", 1, 1, 2),
                ("वोटर सेवा पोर्टल", "पहचान पत्र", "https://voters.eci.gov.in/", "मतदाता सेवाओं का आधिकारिक पोर्टल", "voter वोटर मतदाता चुनाव epic", 1, 1, 3),
                ("मतदाता सूची में नाम खोजें", "पहचान पत्र", "https://electoralsearch.eci.gov.in/", "मतदाता सूची में अपना नाम खोजें", "voter search नाम खोज वोटर लिस्ट", 1, 1, 4),
                ("My Aadhaar (आधार सेवाएँ)", "पहचान पत्र", "https://myaadhaar.uidai.gov.in/", "आधार डाउनलोड, मोबाइल लिंक स्टेटस और ऑनलाइन सेवाएँ", "aadhaar aadhar आधार uidai mobile link status", 1, 1, 5),
                ("बिहार RTPS प्रमाण पत्र", "प्रमाण पत्र", "https://serviceonline.bihar.gov.in/", "जाति, आय, निवास एवं अन्य ऑनलाइन प्रमाणपत्र सेवाएँ", "rtps जाति आय निवास प्रमाणपत्र bihar", 1, 1, 6),
                ("PM-KISAN सम्मान निधि", "सरकारी योजनाएँ", "https://pmkisan.gov.in/", "किसान सम्मान निधि स्टेटस और e-KYC आधिकारिक वेबसाइट", "kisan किसान पीएम किसान ekyc", 1, 1, 7),
                ("आयुष्मान भारत लाभार्थी पोर्टल", "सरकारी योजनाएँ", "https://beneficiary.nha.gov.in/", "आयुष्मान कार्ड डाउनलोड और पात्रता जाँच", "ayushman आयुष्मान health card", 1, 1, 8),
                ("बिहार भूमि (दाखिल-खारिज/रसीद)", "प्रमाण पत्र", "https://biharbhumi.bihar.gov.in/", "जमीन, जमाबंदी और राजस्व से संबंधित सेवाएँ", "bhumi भूमि जमाबंदी जमीन रसीद", 0, 1, 9),
                ("ई-श्रम कार्ड पोर्टल", "सरकारी योजनाएँ", "https://eshram.gov.in/", "ई-श्रम की आधिकारिक वेबसाइट", "e shram श्रमिक card", 0, 1, 10),
                ("DigiLocker", "अन्य डिजिटल सेवाएँ", "https://www.digilocker.gov.in/", "डिजिटल दस्तावेज और मार्कशीट सेवाएँ", "digilocker डिजिलॉकर marksheet", 0, 1, 11),
                ("IRCTC रेल टिकट", "रेलवे एवं यात्रा", "https://www.irctc.co.in/", "रेल टिकट बुकिंग की आधिकारिक वेबसाइट", "train railway रेल टिकट irctc", 0, 1, 12)
            ]
            c.executemany('INSERT INTO services(title,category,url,description,keywords,popular,visible,sort_order) VALUES(?,?,?,?,?,?,?,?)', rows)

        default_cats = ["सरकारी योजनाएँ", "पहचान पत्र", "प्रमाण पत्र", "बैंकिंग एवं AEPS", "शिक्षा एवं रिजल्ट", "रेलवे एवं यात्रा", "CSC Services", "अन्य डिजिटल सेवाएँ"]
        for idx, cat in enumerate(default_cats, 1):
            c.execute('INSERT OR IGNORE INTO categories(name, sort_order, active) VALUES(?, ?, 1)', (cat, idx))
        for r in c.execute('SELECT DISTINCT category FROM services').fetchall():
            c.execute('INSERT OR IGNORE INTO categories(name, sort_order, active) VALUES(?, 50, 1)', (r['category'],))

        defaults = {
            "site_name": "Sandeep Digital Seva",
            "tagline": "Digital Services | जनसेवा",
            "owner": "संचालक: संदीप कुमार | CSC Centre",
            "address": "दुधियावा बाजार, ढ़ाढ़वा पंचायत, योगापट्टी, पश्चिम चंपारण, बिहार",
            "phone": "9798609313",
            "whatsapp": "919798609313",
            "whatsapp_template": "नमस्ते, मुझे {service} सेवा के बारे में जानकारी चाहिए।",
            "about": "Sandeep Digital Seva का उद्देश्य सभी सरकारी, गैर-सरकारी एवं डिजिटल सेवाओं के लिंक एक ही जगह उपलब्ध कराना है, ताकि लोगों को अलग-अलग वेबसाइट खोजने की जरूरत न पड़े।",
            "notice": "नई सूचना और सेवाओं के लिए इस पेज को देखते रहें।",
            "notice_image": "",
            "slider_enabled": "1",
            "ticker_enabled": "1",
            "ticker_moving": "1",
            "ai_enabled": "1",
            "ai_intro": "नमस्ते! मैं Sandeep AI Assistant हूँ। मैं सरकारी योजनाओं, दस्तावेजों और वेबसाइट की सेवाओं की जानकारी देने में आपकी मदद कर सकता हूँ।",
            "ai_system_prompt": "आप Sandeep Digital Seva के सहायक हैं। सरल हिंदी में सरकारी योजनाओं (PAN, Aadhaar, RTPS, PM-KISAN, Ayushman आदि) और डिजिटल सेवाओं की सटीक सामान्य जानकारी दें।",
            "gemini_api_key": "",
            "customer_login_required": "0",
            "customer_registration_enabled": "1",
            "customer_login_enabled": "1",
            "registration_paid": "0",
            "registration_fee": "49",
            "otp_enabled": "0",
            "admin_approval_required": "1",
            "payment_enabled": "0",
            "upi_id": "",
            "plan_monthly": "99",
            "plan_quarterly": "249",
            "plan_yearly": "899",
            "maintenance_mode": "0"
        }
        for k, v in defaults.items():
            c.execute('INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)', (k, v))
        c.execute("UPDATE settings SET value='Sandeep Digital Seva' WHERE key='site_name' AND value='Sandeep Digital Seva & CSC Centre'")

        if c.execute('SELECT COUNT(*) FROM headlines').fetchone()[0] == 0:
            lines = [
                "Sandeep Digital Seva में आपका स्वागत है — सभी सरकारी सेवाएँ एक ही जगह।",
                "PAN कार्ड (UTI/NSDL) और वोटर कार्ड सेवाओं के लिए नीचे दिए गए लिंक खोलें।",
                "PM-KISAN e-KYC और किसान सेवाओं की जानकारी उपलब्ध है।",
                "बिहार जाति, आय और निवास प्रमाणपत्र के लिए RTPS पोर्टल खोलें।"
            ]
            c.executemany('INSERT INTO headlines(text,active,sort_order) VALUES(?,1,?)', [(v, i) for i, v in enumerate(lines, 1)])

        if c.execute('SELECT COUNT(*) FROM featured_updates').fetchone()[0] == 0:
            starter = [
                ('बिहार बोर्ड की आधिकारिक वेबसाइट', 'बोर्ड सूचना', 'https://biharboardonline.bihar.gov.in/', 'एडमिट कार्ड, परीक्षा और बोर्ड की नई सूचनाएँ', 1),
                ('बिहार बोर्ड रिजल्ट पोर्टल', 'रिजल्ट / मार्कशीट', 'https://results.biharboardonline.com/', 'रिजल्ट जारी होने पर आधिकारिक पोर्टल पर देखें', 2),
                ('DigiLocker – डिजिटल मार्कशीट', 'मार्कशीट', 'https://www.digilocker.gov.in/', 'उपलब्ध डिजिटल शैक्षणिक दस्तावेज यहाँ देखें', 3)
            ]
            c.executemany('INSERT INTO featured_updates(title,category,url,details,active,sort_order) VALUES(?,?,?,?,1,?)', starter)

def setting(k, d=''):
    with db() as c:
        r = c.execute('SELECT value FROM settings WHERE key=?', (k,)).fetchone()
        return r['value'] if r else d

def set_setting(k, v):
    with db() as c:
        c.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (k, str(v)))

def admin_required(fn):
    @wraps(fn)
    def w(*a, **kw):
        if not session.get('admin'):
            return redirect(url_for('login', next=request.path))
        return fn(*a, **kw)
    return w

def current_customer():
    cid = session.get('customer')
    if not cid:
        return None
    with db() as c:
        u = c.execute('SELECT * FROM customers WHERE id=?', (cid,)).fetchone()
        if not u or u['blocked']:
            session.pop('customer', None)
            return None
        return u

def save_uploaded_image(f, prefix):
    if not f or not f.filename:
        return ''
    ext = os.path.splitext(secure_filename(f.filename))[1].lower()
    if ext not in ('.png', '.jpg', '.jpeg', '.webp'):
        raise ValueError('फोटो केवल PNG, JPG या WEBP होनी चाहिए।')
    data = f.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise ValueError('फोटो 5MB से कम होनी चाहिए।')
    valid = (
        (ext == '.png' and data.startswith(b'\x89PNG\r\n\x1a\n')) or
        (ext in ('.jpg', '.jpeg') and data.startswith(b'\xff\xd8\xff')) or
        (ext == '.webp' and data.startswith(b'RIFF') and data[8:12] == b'WEBP')
    )
    if not valid:
        raise ValueError('फोटो फाइल का फॉर्मेट सही नहीं है।')

    cloud_name = os.environ.get('CLOUDINARY_CLOUD_NAME')
    upload_preset = os.environ.get('CLOUDINARY_UPLOAD_PRESET')
    if cloud_name and upload_preset:
        try:
            res = http_requests.post(
                f"https://api.cloudinary.com/v1_1/{cloud_name}/image/upload",
                data={'upload_preset': upload_preset},
                files={'file': (f"upload{ext}", io.BytesIO(data))},
                timeout=15
            )
            if res.ok and res.json().get('secure_url'):
                return res.json()['secure_url']
        except Exception:
            pass

    fname = f"{prefix}-{secrets.token_hex(8)}{ext}"
    with open(os.path.join(UPLOAD_DIR, fname), 'wb') as out:
        out.write(data)
    return f"/static/uploads/{fname}"

def expand_query_tokens(q):
    q_low = q.lower().strip()
    tokens = set(re.findall(r'[\w\u0900-\u097F]+', q_low))
    expanded = set(tokens)
    for key, syns in SYNONYMS.items():
        group = [key] + syns
        if any(g in q_low or g in tokens for g in group):
            expanded.update(group)
    return q_low, tokens, expanded

def score_service(svc, q_low, tokens, expanded):
    title = (svc['title'] or '').lower()
    cat = (svc['category'] or '').lower()
    desc = (svc['description'] or '').lower()
    kw = (svc['keywords'] or '').lower()
    blob = f"{title} {cat} {desc} {kw}"
    score = 0
    if q_low in title:
        score += 100
    if q_low in blob:
        score += 50
    for t in tokens:
        if t in title:
            score += 35
        elif t in kw:
            score += 25
        elif t in desc or t in cat:
            score += 15
    for ex in expanded:
        if ex in blob:
            score += 12
    words = re.findall(r'[\w\u0900-\u097F]+', blob)
    for t in tokens:
        if len(t) >= 3:
            matches = difflib.get_close_matches(t, words, n=2, cutoff=0.72)
            if matches:
                score += 18
    return score

@app.context_processor
def inject():
    with db() as c:
        media = c.execute('SELECT * FROM media WHERE id=1').fetchone()
    return {
        'site_name': setting('site_name', 'Sandeep Digital Seva'),
        'tagline': setting('tagline', 'Digital Services | जनसेवा'),
        'site_media': media,
        'cust': current_customer()
    }

@app.route('/')
def home():
    if setting('maintenance_mode', '0') == '1' and not session.get('admin'):
        return render_template('maintenance.html'), 503
    if setting('customer_login_required', '0') == '1' and not session.get('customer') and not session.get('admin'):
        return redirect(url_for('customer_login', next=request.full_path))

    q = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()

    with db() as c:
        c.execute("INSERT INTO analytics_logs(event_type, query_text, customer_id) VALUES('visit', ?, ?)", (q, session.get('customer', 0)))
        if q:
            c.execute("INSERT INTO analytics_logs(event_type, query_text, customer_id) VALUES('search', ?, ?)", (q, session.get('customer', 0)))

        sql = 'SELECT * FROM services WHERE visible=1'
        p = []
        if category:
            sql += ' AND category=?'
            p.append(category)
        sql += ' ORDER BY popular DESC, sort_order, title'
        all_services = [dict(r) for r in c.execute(sql, p).fetchall()]

        if q:
            q_low, tokens, expanded = expand_query_tokens(q)
            scored = []
            for s in all_services:
                sc = score_service(s, q_low, tokens, expanded)
                if sc > 0:
                    s['_score'] = sc
                    scored.append(s)
            scored.sort(key=lambda x: (-x['_score'], -x['popular'], x['sort_order']))
            services = scored
        else:
            services = all_services

        categories = c.execute('SELECT * FROM categories WHERE active=1 ORDER BY sort_order, name').fetchall()
        headlines = c.execute('SELECT * FROM headlines WHERE active=1 ORDER BY sort_order, id').fetchall()
        updates = c.execute('SELECT * FROM featured_updates WHERE active=1 ORDER BY sort_order, id DESC').fetchall()
        banners = c.execute('SELECT * FROM banners WHERE active=1 ORDER BY sort_order, id DESC').fetchall()
        ads_banner = c.execute("SELECT * FROM ads WHERE active=1 AND placement='banner_area' ORDER BY sort_order, id DESC").fetchall()
        ads_notice = c.execute("SELECT * FROM ads WHERE active=1 AND placement='notice_below' ORDER BY sort_order, id DESC").fetchall()
        media = c.execute('SELECT * FROM media WHERE id=1').fetchone()

    return render_template(
        'home.html',
        media=media,
        services=services,
        popular=[s for s in services if s['popular']][:8],
        categories=categories,
        q=q,
        category=category,
        about=setting('about'),
        notice=setting('notice'),
        notice_image=setting('notice_image'),
        address=setting('address'),
        owner=setting('owner'),
        phone=setting('phone'),
        whatsapp=setting('whatsapp'),
        whatsapp_template=setting('whatsapp_template'),
        ai_enabled=setting('ai_enabled', '1'),
        ai_intro=setting('ai_intro'),
        slider_enabled=setting('slider_enabled', '1'),
        ticker_enabled=setting('ticker_enabled', '1'),
        ticker_moving=setting('ticker_moving', '1'),
        headlines=headlines,
        updates=updates,
        banners=banners,
        ads_banner=ads_banner,
        ads_notice=ads_notice
    )

@app.route('/go/<int:sid>')
def open_service(sid):
    if setting('customer_login_required', '0') == '1' and not session.get('customer') and not session.get('admin'):
        return redirect(url_for('customer_login', next=url_for('open_service', sid=sid)))
    with db() as c:
        row = c.execute('SELECT * FROM services WHERE id=? AND visible=1', (sid,)).fetchone()
    if not row:
        return ('सेवा उपलब्ध नहीं है', 404)

    u = current_customer()
    if not session.get('admin'):
        if row['login_required'] and not u:
            flash('इस सेवा का उपयोग करने के लिए ग्राहक लॉगिन आवश्यक है।', 'error')
            return redirect(url_for('customer_login', next=url_for('open_service', sid=sid)))
        if row['membership_required']:
            today = datetime.now().strftime('%Y-%m-%d')
            if not u or not u['active'] or (u['expires_at'] and u['expires_at'] < today):
                flash('यह सेवा केवल Active Membership वाले ग्राहकों के लिए है।', 'error')
                return redirect(url_for('customer_dashboard') if u else url_for('customer_login'))
        if row['is_paid'] and float(row['price'] or 0) > 0:
            if not u:
                flash(f"यह Paid सेवा है (शुल्क: ₹{row['price']})। कृपया पहले लॉगिन करें।", 'error')
                return redirect(url_for('customer_login', next=url_for('open_service', sid=sid)))
            with db() as c:
                paid_ok = c.execute(
                    "SELECT id FROM payments WHERE customer_id=? AND plan=? AND status='paid'",
                    (u['id'], f"Service: {row['title']}")
                ).fetchone()
            if not paid_ok:
                return redirect(url_for('service_payment', sid=sid))

    with db() as c:
        c.execute('UPDATE services SET open_count = COALESCE(open_count, 0) + 1 WHERE id=?', (sid,))
        c.execute("INSERT INTO analytics_logs(event_type, target_id, customer_id) VALUES('service_open', ?, ?)", (sid, u['id'] if u else 0))
    return redirect(row['url'])

@app.route('/service/<int:sid>/pay', methods=['GET', 'POST'])
def service_payment(sid):
    u = current_customer()
    if not u:
        return redirect(url_for('customer_login', next=url_for('service_payment', sid=sid)))
    with db() as c:
        row = c.execute('SELECT * FROM services WHERE id=? AND visible=1', (sid,)).fetchone()
        media = c.execute('SELECT * FROM media WHERE id=1').fetchone()
    if not row:
        return ('सेवा नहीं मिली', 404)
    if request.method == 'POST':
        utr = request.form.get('utr', '').strip()
        if not utr:
            flash('कृपया UTR / Transaction ID दर्ज करें।', 'error')
        else:
            with db() as c:
                dup = c.execute('SELECT id FROM payments WHERE reference=?', (utr,)).fetchone()
                if dup:
                    flash('यह UTR / Transaction ID पहले से दर्ज है। डुप्लीकेट एंट्री स्वीकार नहीं की जाती।', 'error')
                else:
                    try:
                        ss = save_uploaded_image(request.files.get('screenshot'), 'pay')
                        if not ss:
                            flash('Payment Screenshot अपलोड करना अनिवार्य है।', 'error')
                        else:
                            c.execute(
                                "INSERT INTO payments(customer_id, amount, plan, status, provider, reference, screenshot, payment_type) VALUES(?,?,?,'pending','upi_qr',?,?,'service')",
                                (u['id'], float(row['price'] or 0), f"Service: {row['title']}", utr, ss)
                            )
                            flash('भुगतान विवरण सबमिट हो गया है। Admin सत्यापन के बाद सेवा खुल जाएगी।', 'success')
                            return redirect(url_for('customer_dashboard'))
                    except ValueError as e:
                        flash(str(e), 'error')
    return render_template('customer_auth.html', mode='payment', service=row, media=media, upi_id=setting('upi_id'))

@app.route('/customer/register', methods=['GET', 'POST'])
def customer_register():
    if setting('customer_registration_enabled', '1') != '1':
        flash('नया ग्राहक पंजीकरण फिलहाल बंद है।', 'error')
        return redirect(url_for('customer_login'))
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        mobile = request.form.get('mobile', '').strip()
        email = request.form.get('email', '').strip().lower() or f"{mobile}@sandeepdigitalseva.local"
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        if not full_name or not mobile.isdigit() or len(mobile) != 10:
            flash('कृपया पूरा नाम और 10 अंकों का सही मोबाइल नंबर भरें।', 'error')
        elif len(password) < 6 or password != confirm:
            flash('पासवर्ड कम से कम 6 अक्षर का रखें और दोनों पासवर्ड एक जैसे भरें।', 'error')
        else:
            reg_paid = setting('registration_paid', '0') == '1'
            auto_active = 0 if (reg_paid or setting('admin_approval_required', '1') == '1') else 1
            try:
                with db() as c:
                    cur = c.execute(
                        'INSERT INTO customers(full_name, mobile, email, password_hash, active) VALUES(?,?,?,?,?)',
                        (full_name, mobile, email, generate_password_hash(password), auto_active)
                    )
                    cid = cur.lastrowid
                if reg_paid:
                    session['pending_reg_cid'] = cid
                    return redirect(url_for('registration_payment'))
                flash('पंजीकरण सफल रहा!' + (' अब आप लॉगिन कर सकते हैं।' if auto_active else ' Admin अनुमोदन के बाद आप लॉगिन कर सकेंगे।'), 'success')
                return redirect(url_for('customer_login'))
            except sqlite3.IntegrityError:
                flash('यह मोबाइल नंबर पहले से पंजीकृत है।', 'error')
    return render_template('customer_auth.html', mode='register')

@app.route('/customer/registration-payment', methods=['GET', 'POST'])
def registration_payment():
    cid = session.get('pending_reg_cid') or session.get('customer')
    if not cid:
        return redirect(url_for('customer_login'))
    fee = float(setting('registration_fee', '49') or 49)
    with db() as c:
        media = c.execute('SELECT * FROM media WHERE id=1').fetchone()
    if request.method == 'POST':
        utr = request.form.get('utr', '').strip()
        if not utr:
            flash('UTR / Transaction ID दर्ज करना अनिवार्य है।', 'error')
        else:
            with db() as c:
                if c.execute('SELECT id FROM payments WHERE reference=?', (utr,)).fetchone():
                    flash('यह UTR पहले से उपयोग हो चुका है।', 'error')
                else:
                    try:
                        ss = save_uploaded_image(request.files.get('screenshot'), 'regpay')
                        if not ss:
                            flash('Payment Screenshot अपलोड करना अनिवार्य है।', 'error')
                        else:
                            c.execute(
                                "INSERT INTO payments(customer_id, amount, plan, status, provider, reference, screenshot, payment_type) VALUES(?,?,'Registration Fee','pending','upi_qr',?,?,'registration')",
                                (cid, fee, utr, ss)
                            )
                            session.pop('pending_reg_cid', None)
                            flash('Registration Payment जमा हो गया है। Admin द्वारा Approve होते ही आपका खाता सक्रिय हो जाएगा।', 'success')
                            return redirect(url_for('customer_login'))
                    except ValueError as e:
                        flash(str(e), 'error')
    return render_template('customer_auth.html', mode='reg_payment', fee=fee, media=media, upi_id=setting('upi_id'))

@app.route('/customer/login', methods=['GET', 'POST'])
def customer_login():
    if setting('customer_login_enabled', '1') != '1':
        flash('ग्राहक लॉगिन फिलहाल बंद है।', 'error')
        return redirect(url_for('home'))
    if request.method == 'POST':
        mobile = request.form.get('mobile', '').strip()
        password = request.form.get('password', '')
        with db() as c:
            u = c.execute('SELECT * FROM customers WHERE mobile=?', (mobile,)).fetchone()
            if u and u['blocked']:
                c.execute('INSERT INTO login_events(customer_id,mobile,success) VALUES(?,?,0)', (u['id'], mobile))
                flash(f"आपका खाता ब्लॉक है। कारण: {u['block_reason'] or 'Admin से संपर्क करें'}", 'error')
                return render_template('customer_auth.html', mode='login')
            ok = bool(u and check_password_hash(u['password_hash'], password))
            c.execute('INSERT INTO login_events(customer_id,mobile,success) VALUES(?,?,?)', (u['id'] if u else None, mobile, 1 if ok else 0))
            if ok:
                if not u['active']:
                    flash('आपका खाता अभी सक्रिय नहीं है (Admin अनुमोदन या भुगतान लंबित है)।', 'error')
                else:
                    c.execute('UPDATE customers SET last_login=? WHERE id=?', (datetime.now().strftime('%Y-%m-%d %H:%M'), u['id']))
                    session['customer'] = u['id']
                    return redirect(request.args.get('next') or url_for('customer_dashboard'))
            else:
                flash('मोबाइल नंबर या पासवर्ड सही नहीं है।', 'error')
    return render_template('customer_auth.html', mode='login')

@app.route('/customer/dashboard', methods=['GET', 'POST'])
def customer_dashboard():
    u = current_customer()
    if not u:
        return redirect(url_for('customer_login'))
    with db() as c:
        media = c.execute('SELECT * FROM media WHERE id=1').fetchone()
        if request.method == 'POST':
            plan_key = request.form.get('plan', 'monthly')
            plans = {
                'monthly': ('मासिक प्लान', setting('plan_monthly', '99')),
                'quarterly': ('3 महीने प्लान', setting('plan_quarterly', '249')),
                'yearly': ('सालाना प्लान', setting('plan_yearly', '899'))
            }
            label, amt = plans.get(plan_key, ('मासिक प्लान', '99'))
            utr = request.form.get('utr', '').strip()
            if not utr:
                flash('UTR / Transaction ID भरें।', 'error')
            elif c.execute('SELECT id FROM payments WHERE reference=?', (utr,)).fetchone():
                flash('यह UTR पहले से दर्ज है।', 'error')
            else:
                try:
                    ss = save_uploaded_image(request.files.get('screenshot'), 'mem')
                    if not ss:
                        flash('Payment Screenshot अपलोड करना अनिवार्य है।', 'error')
                    else:
                        c.execute(
                            "INSERT INTO payments(customer_id, amount, plan, status, provider, reference, screenshot, payment_type) VALUES(?,?,?,'pending','upi_qr',?,?,'membership')",
                            (u['id'], float(amt or 0), label, utr, ss)
                        )
                        flash('मेंबरशिप भुगतान रिक्वेस्ट भेज दी गई है।', 'success')
                except ValueError as e:
                    flash(str(e), 'error')
        payments = c.execute('SELECT * FROM payments WHERE customer_id=? ORDER BY created_at DESC', (u['id'],)).fetchall()
        logins = c.execute('SELECT * FROM login_events WHERE customer_id=? ORDER BY created_at DESC LIMIT 20', (u['id'],)).fetchall()
    return render_template(
        'customer_auth.html',
        mode='dashboard',
        customer=u,
        payments=payments,
        logins=logins,
        media=media,
        upi_id=setting('upi_id'),
        plans={
            'monthly': setting('plan_monthly', '99'),
            'quarterly': setting('plan_quarterly', '249'),
            'yearly': setting('plan_yearly', '899')
        }
    )

@app.route('/customer/logout')
def customer_logout():
    session.pop('customer', None)
    return redirect(url_for('home'))

@app.route('/customer/forgot', methods=['GET', 'POST'])
def customer_forgot():
    if request.method == 'POST':
        flash('पासवर्ड रीसेट के लिए Admin से WhatsApp पर संपर्क करें।', 'error')
    return render_template('customer_auth.html', mode='forgot')

@app.route('/api/ai-chat', methods=['POST'])
def ai_chat():
    if setting('ai_enabled', '1') != '1':
        return jsonify({'reply': 'AI Assistant अभी बंद है। कृपया नीचे दिए गए WhatsApp बटन से संपर्क करें।'})
    data = request.get_json(silent=True) or {}
    msg = (data.get('message') or '').strip()
    if not msg:
        return jsonify({'reply': 'कृपया अपना प्रश्न लिखें।'})

    api_key = setting('gemini_api_key', '').strip() or os.environ.get('GEMINI_API_KEY', '').strip()
    sys_prompt = setting('ai_system_prompt', '')
    with db() as c:
        svcs = c.execute('SELECT title, category, description, keywords FROM services WHERE visible=1 LIMIT 30').fetchall()
    svc_context = ", ".join([f"{s['title']} ({s['category']})" for s in svcs])

    if not api_key:
        q_low, tokens, expanded = expand_query_tokens(msg)
        matched = [s['title'] for s in svcs if score_service(dict(s), q_low, tokens, expanded) > 0][:3]
        if matched:
            return jsonify({'reply': f"आपकी जरूरत के अनुसार हमारी वेबसाइट पर ये सेवाएँ उपलब्ध हैं: {', '.join(matched)}। आप होम पेज के सर्च बॉक्स में इन्हें खोल सकते हैं या WhatsApp पर संपर्क कर सकते हैं।"})
        return jsonify({'reply': f"{setting('ai_intro')} हमारे पास {svc_context} जैसी सेवाएँ उपलब्ध हैं। अधिक जानकारी के लिए WhatsApp बटन दबाएँ।"})

    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
        payload = {
            "contents": [{
                "parts": [{
                    "text": f"{sys_prompt}\nवेबसाइट का नाम: {setting('site_name')}\nपता: {setting('address')}\nउपलब्ध सेवाएँ: {svc_context}\n\nग्राहक का प्रश्न: {msg}\n(कृपया संक्षिप्त, स्पष्ट और विनम्र हिंदी में उत्तर दें।)"
                }]
            }]
        }
        r = http_requests.post(url, json=payload, timeout=15)
        if r.ok:
            ans = r.json()['candidates'][0]['content']['parts'][0]['text']
            return jsonify({'reply': ans})
    except Exception:
        pass
    return jsonify({'reply': 'अभी AI सेवा व्यस्त है। कृपया होम पेज पर सर्विस खोजें या सीधे WhatsApp पर मैसेज करें।'})

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        u = request.form.get('username', '')
        p = request.form.get('password', '')
        if ADMIN_PASSWORD_HASH and u == ADMIN_USERNAME and check_password_hash(ADMIN_PASSWORD_HASH, p):
            session.clear()
            session['admin'] = True
            return redirect(url_for('admin'))
        flash('यूजरनेम या पासवर्ड सही नहीं है।', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

@app.route('/admin')
@admin_required
def admin():
    with db() as c:
        services = c.execute('SELECT * FROM services ORDER BY sort_order, id').fetchall()
        categories = c.execute('SELECT * FROM categories ORDER BY sort_order, name').fetchall()
        headlines = c.execute('SELECT * FROM headlines ORDER BY sort_order, id').fetchall()
        updates = c.execute('SELECT * FROM featured_updates ORDER BY sort_order, id DESC').fetchall()
        banners = c.execute('SELECT * FROM banners ORDER BY sort_order, id DESC').fetchall()
        ads = c.execute('SELECT * FROM ads ORDER BY sort_order, id DESC').fetchall()
        customers = c.execute('SELECT * FROM customers ORDER BY created_at DESC').fetchall()
        payment_rows = c.execute('SELECT p.*, c.mobile, c.full_name FROM payments p LEFT JOIN customers c ON c.id=p.customer_id ORDER BY p.created_at DESC LIMIT 150').fetchall()
        media = c.execute('SELECT * FROM media WHERE id=1').fetchone()

        today_str = datetime.now().strftime('%Y-%m-%d')
        month_str = datetime.now().strftime('%Y-%m')
        stats = {
            'total_visits': c.execute("SELECT COUNT(*) FROM analytics_logs WHERE event_type='visit'").fetchone()[0],
            'daily_visits': c.execute("SELECT COUNT(*) FROM analytics_logs WHERE event_type='visit' AND created_at LIKE ?", (today_str + '%',)).fetchone()[0],
            'monthly_visits': c.execute("SELECT COUNT(*) FROM analytics_logs WHERE event_type='visit' AND created_at LIKE ?", (month_str + '%',)).fetchone()[0],
            'total_customers': c.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
            'active_customers': c.execute("SELECT COUNT(*) FROM customers WHERE active=1 AND blocked=0").fetchone()[0],
            'blocked_customers': c.execute("SELECT COUNT(*) FROM customers WHERE blocked=1").fetchone()[0],
            'total_logins': c.execute("SELECT COUNT(*) FROM login_events WHERE success=1").fetchone()[0],
            'pending_payments': c.execute("SELECT COUNT(*) FROM payments WHERE status='pending'").fetchone()[0],
            'approved_payments': c.execute("SELECT COUNT(*) FROM payments WHERE status='paid'").fetchone()[0],
            'rejected_payments': c.execute("SELECT COUNT(*) FROM payments WHERE status='rejected'").fetchone()[0],
            'top_services': c.execute("SELECT title, open_count FROM services ORDER BY open_count DESC LIMIT 5").fetchall(),
            'low_services': c.execute("SELECT title, open_count FROM services WHERE visible=1 ORDER BY open_count ASC LIMIT 5").fetchall(),
            'top_searches': c.execute("SELECT query_text, COUNT(*) as cnt FROM analytics_logs WHERE event_type='search' AND query_text!='' GROUP BY query_text ORDER BY cnt DESC LIMIT 8").fetchall()
        }

    keys = [
        'site_name', 'tagline', 'owner', 'address', 'phone', 'whatsapp', 'whatsapp_template',
        'about', 'notice', 'notice_image', 'slider_enabled', 'ticker_enabled', 'ticker_moving',
        'ai_enabled', 'ai_intro', 'ai_system_prompt', 'gemini_api_key',
        'customer_login_required', 'customer_registration_enabled', 'customer_login_enabled',
        'registration_paid', 'registration_fee', 'otp_enabled', 'admin_approval_required',
        'payment_enabled', 'upi_id', 'plan_monthly', 'plan_quarterly', 'plan_yearly', 'maintenance_mode'
    ]
    settings_dict = {k: setting(k) for k in keys}

    return render_template(
        'admin.html',
        services=services,
        categories=categories,
        settings=settings_dict,
        headlines=headlines,
        updates=updates,
        banners=banners,
        ads=ads,
        media=media,
        customers=customers,
        payment_rows=payment_rows,
        stats=stats,
        drive_ready=bool(setting('google_refresh_token')),
        backup_status=setting('backup_status', 'अभी बैकअप नहीं लिया गया।')
    )

@app.route('/admin/settings', methods=['POST'])
@admin_required
def save_settings():
    text_keys = [
        'site_name', 'tagline', 'owner', 'address', 'phone', 'whatsapp', 'whatsapp_template',
        'about', 'notice', 'ai_intro', 'ai_system_prompt', 'gemini_api_key',
        'registration_fee', 'upi_id', 'plan_monthly', 'plan_quarterly', 'plan_yearly'
    ]
    toggle_keys = [
        'slider_enabled', 'ticker_enabled', 'ticker_moving', 'ai_enabled',
        'customer_login_required', 'customer_registration_enabled', 'customer_login_enabled',
        'registration_paid', 'otp_enabled', 'admin_approval_required', 'payment_enabled', 'maintenance_mode'
    ]
    for k in text_keys:
        if k in request.form:
            set_setting(k, request.form.get(k, '').strip())
    section = request.form.get('_section', 'all')
    for k in toggle_keys:
        if section == 'all' or f"has_{k}" in request.form:
            set_setting(k, '1' if request.form.get(k) else '0')
    flash('सेटिंग्स सुरक्षित रूप से अपडेट हो गईं।', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/media', methods=['POST'])
@admin_required
def update_media():
    try:
        with db() as c:
            for field in ('logo', 'banner', 'profile', 'qr_code'):
                if request.form.get(f'remove_{field}'):
                    c.execute(f"UPDATE media SET {field}='' WHERE id=1")
                elif request.files.get(field) and request.files[field].filename:
                    p = save_uploaded_image(request.files[field], field)
                    c.execute(f"UPDATE media SET {field}=? WHERE id=1", (p,))
            if request.form.get('remove_notice_img'):
                set_setting('notice_image', '')
            elif request.files.get('notice_image') and request.files['notice_image'].filename:
                set_setting('notice_image', save_uploaded_image(request.files['notice_image'], 'notice'))
        flash('मीडिया और फोटो अपडेट हो गईं।', 'success')
    except ValueError as e:
        flash(str(e), 'error')
    return redirect(url_for('admin'))

@app.route('/admin/banner', methods=['POST'])
@admin_required
def add_banner():
    try:
        img = save_uploaded_image(request.files.get('image'), 'slider')
        if not img:
            flash('कृपया बैनर की फोटो चुनें।', 'error')
        else:
            with db() as c:
                c.execute(
                    'INSERT INTO banners(title, image, link_url, active, sort_order) VALUES(?,?,?,1,?)',
                    (request.form.get('title', '').strip(), img, request.form.get('link_url', '').strip(), int(request.form.get('sort_order') or 1))
                )
            flash('नया स्लाइडर बैनर जुड़ गया।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin'))

@app.route('/admin/banner/<int:bid>/toggle', methods=['POST'])
@admin_required
def toggle_banner(bid):
    with db() as c:
        c.execute('UPDATE banners SET active=1-active WHERE id=?', (bid,))
    return redirect(url_for('admin'))

@app.route('/admin/banner/<int:bid>/delete', methods=['POST'])
@admin_required
def delete_banner(bid):
    with db() as c:
        c.execute('DELETE FROM banners WHERE id=?', (bid,))
    return redirect(url_for('admin'))

@app.route('/admin/ad', methods=['POST'])
@admin_required
def add_ad():
    try:
        img = save_uploaded_image(request.files.get('image'), 'ad') if request.files.get('image') and request.files['image'].filename else ''
        with db() as c:
            c.execute(
                'INSERT INTO ads(title, ad_type, placement, content, image, link_url, is_moving, active, sort_order) VALUES(?,?,?,?,?,?,?,1,?)',
                (
                    request.form.get('title', '').strip(),
                    request.form.get('ad_type', 'text'),
                    request.form.get('placement', 'notice_below'),
                    request.form.get('content', '').strip(),
                    img,
                    request.form.get('link_url', '').strip(),
                    1 if request.form.get('is_moving') else 0,
                    int(request.form.get('sort_order') or 1)
                )
            )
        flash('विज्ञापन जोड़ दिया गया।', 'success')
    except Exception as e:
        flash(str(e), 'error')
    return redirect(url_for('admin'))

@app.route('/admin/ad/<int:aid>/toggle', methods=['POST'])
@admin_required
def toggle_ad(aid):
    with db() as c:
        c.execute('UPDATE ads SET active=1-active WHERE id=?', (aid,))
    return redirect(url_for('admin'))

@app.route('/admin/ad/<int:aid>/delete', methods=['POST'])
@admin_required
def delete_ad(aid):
    with db() as c:
        c.execute('DELETE FROM ads WHERE id=?', (aid,))
    return redirect(url_for('admin'))

@app.route('/admin/category', methods=['POST'])
@admin_required
def save_category():
    name = request.form.get('name', '').strip()
    order = int(request.form.get('sort_order') or 50)
    if name:
        with db() as c:
            c.execute('INSERT INTO categories(name, sort_order, active) VALUES(?,?,1) ON CONFLICT(name) DO UPDATE SET sort_order=excluded.sort_order', (name, order))
        flash('कैटेगरी सेव हो गई।', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/category/<int:cid>/delete', methods=['POST'])
@admin_required
def delete_category(cid):
    with db() as c:
        c.execute('DELETE FROM categories WHERE id=?', (cid,))
    return redirect(url_for('admin'))

@app.route('/admin/service', methods=['POST'])
@admin_required
def save_service():
    sid = request.form.get('id', '').strip()
    try:
        order = int(request.form.get('sort_order') or 100)
        price = float(request.form.get('price') or 0)
    except ValueError:
        order, price = 100, 0.0

    title = request.form.get('title', '').strip()
    cat = request.form.get('category', '').strip()
    url = request.form.get('url', '').strip()
    if not title or not cat or not url.startswith(('https://', 'http://')):
        flash('सेवा का नाम, श्रेणी और सही http/https लिंक भरें।', 'error')
        return redirect(url_for('admin'))

    icon_url = request.form.get('icon_url', '').strip()
    if request.files.get('icon_file') and request.files['icon_file'].filename:
        try:
            icon_url = save_uploaded_image(request.files['icon_file'], 'icon')
        except ValueError as e:
            flash(str(e), 'error')
            return redirect(url_for('admin'))

    vals = (
        title, cat, url,
        request.form.get('description', '').strip(),
        request.form.get('keywords', '').strip(),
        1 if request.form.get('popular') else 0,
        1 if request.form.get('visible') else 0,
        order,
        1 if request.form.get('is_paid') else 0,
        price,
        1 if request.form.get('login_required') else 0,
        1 if request.form.get('membership_required') else 0,
        icon_url
    )
    with db() as c:
        c.execute('INSERT OR IGNORE INTO categories(name, sort_order, active) VALUES(?, 50, 1)', (cat,))
        if sid:
            c.execute('''UPDATE services SET title=?,category=?,url=?,description=?,keywords=?,popular=?,visible=?,sort_order=?,is_paid=?,price=?,login_required=?,membership_required=?,icon_url=? WHERE id=?''', vals + (sid,))
        else:
            c.execute('''INSERT INTO services(title,category,url,description,keywords,popular,visible,sort_order,is_paid,price,login_required,membership_required,icon_url) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''', vals)
    flash('सेवा सफलतापूर्वक सेव हो गई।', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/service/<int:sid>/delete', methods=['POST'])
@admin_required
def delete_service(sid):
    with db() as c:
        c.execute('DELETE FROM services WHERE id=?', (sid,))
    flash('सेवा हटा दी गई।', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/headline', methods=['POST'])
@admin_required
def add_headline():
    t = request.form.get('text', '').strip()
    if t:
        with db() as c:
            c.execute('INSERT INTO headlines(text,active,sort_order) VALUES(?,?,?)', (t, 1 if request.form.get('active') else 0, int(request.form.get('sort_order') or 100)))
        flash('हेडलाइन जोड़ दी गई।', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/headline/<int:hid>/delete', methods=['POST'])
@admin_required
def delete_headline(hid):
    with db() as c:
        c.execute('DELETE FROM headlines WHERE id=?', (hid,))
    return redirect(url_for('admin'))

@app.route('/admin/headline/<int:hid>/toggle', methods=['POST'])
@admin_required
def toggle_headline(hid):
    with db() as c:
        c.execute('UPDATE headlines SET active=1-active WHERE id=?', (hid,))
    return redirect(url_for('admin'))

@app.route('/admin/update', methods=['POST'])
@admin_required
def add_update():
    title = request.form.get('title', '').strip()
    url = request.form.get('url', '').strip()
    cat = request.form.get('category', 'जरूरी अपडेट').strip()
    details = request.form.get('details', '').strip()
    if title and url.startswith(('https://', 'http://')):
        try:
            image_path = save_uploaded_image(request.files.get('image'), 'update')
            with db() as c:
                c.execute('INSERT INTO featured_updates(title,category,url,details,active,sort_order,image) VALUES(?,?,?,?,1,?,?)', (title, cat, url, details, int(request.form.get('sort_order') or 1), image_path or ''))
            flash('जरूरी अपडेट जोड़ दिया गया।', 'success')
        except ValueError as e:
            flash(str(e), 'error')
    else:
        flash('शीर्षक और सही http/https लिंक जरूरी है।', 'error')
    return redirect(url_for('admin'))

@app.route('/admin/update/<int:uid>/delete', methods=['POST'])
@admin_required
def delete_update(uid):
    with db() as c:
        c.execute('DELETE FROM featured_updates WHERE id=?', (uid,))
    return redirect(url_for('admin'))

@app.route('/admin/update/<int:uid>/toggle', methods=['POST'])
@admin_required
def toggle_update(uid):
    with db() as c:
        c.execute('UPDATE featured_updates SET active=1-active WHERE id=?', (uid,))
    return redirect(url_for('admin'))

@app.route('/admin/customer/add', methods=['POST'])
@admin_required
def admin_add_customer():
    name = request.form.get('full_name', '').strip()
    mobile = request.form.get('mobile', '').strip()
    pw = request.form.get('password', '').strip()
    if len(mobile) == 10 and mobile.isdigit() and len(pw) >= 6:
        try:
            with db() as c:
                c.execute('INSERT INTO customers(full_name, mobile, email, password_hash, active) VALUES(?,?,?,?,1)', (name or 'ग्राहक', mobile, f"{mobile}@sandeepdigitalseva.local", generate_password_hash(pw)))
            flash('नया ग्राहक जोड़ दिया गया।', 'success')
        except sqlite3.IntegrityError:
            flash('यह मोबाइल नंबर पहले से मौजूद है।', 'error')
    else:
        flash('10 अंकों का मोबाइल और कम से कम 6 अक्षर का पासवर्ड दें।', 'error')
    return redirect(url_for('admin'))

@app.route('/admin/customer/<int:cid>/activate', methods=['POST'])
@admin_required
def customer_activate(cid):
    plan = request.form.get('plan', 'monthly')
    plans = {
        'free': ('Free Access', 3650, '0'),
        'monthly': ('मासिक', 30, setting('plan_monthly', '99')),
        'quarterly': ('3 महीने', 90, setting('plan_quarterly', '249')),
        'yearly': ('सालाना', 365, setting('plan_yearly', '899'))
    }
    label, days, amount = plans.get(plan, ('मासिक', 30, '99'))
    expiry = (datetime.now() + timedelta(days=days)).strftime('%Y-%m-%d')
    with db() as c:
        c.execute('UPDATE customers SET active=1, blocked=0, plan=?, expires_at=? WHERE id=?', (label, expiry, cid))
        c.execute("INSERT INTO payments(customer_id,amount,plan,status,provider) VALUES(?,?,?,'paid','admin')", (cid, float(amount or 0), label))
    flash('ग्राहक सदस्यता सक्रिय कर दी गई।', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/customer/<int:cid>/block', methods=['POST'])
@admin_required
def customer_block(cid):
    reason = request.form.get('reason', 'नियम उल्लंघन').strip()
    btype = request.form.get('block_type', 'temporary')
    with db() as c:
        c.execute('UPDATE customers SET blocked=1, active=0, block_reason=?, block_type=? WHERE id=?', (reason, btype, cid))
    flash('ग्राहक को ब्लॉक कर दिया गया।', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/customer/<int:cid>/unblock', methods=['POST'])
@admin_required
def customer_unblock(cid):
    with db() as c:
        c.execute("UPDATE customers SET blocked=0, active=1, block_reason='', block_type='' WHERE id=?", (cid,))
    flash('ग्राहक को Unblock कर दिया गया।', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/customer/<int:cid>/reset', methods=['POST'])
@admin_required
def customer_reset(cid):
    pw = request.form.get('password', '')
    if len(pw) < 6:
        flash('पासवर्ड कम से कम 6 अक्षर का रखें।', 'error')
    else:
        with db() as c:
            c.execute('UPDATE customers SET password_hash=? WHERE id=?', (generate_password_hash(pw), cid))
        flash('ग्राहक का पासवर्ड रीसेट हो गया।', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/payment/<int:pid>/approve', methods=['POST'])
@admin_required
def approve_payment(pid):
    with db() as c:
        p = c.execute('SELECT * FROM payments WHERE id=?', (pid,)).fetchone()
        if p:
            c.execute("UPDATE payments SET status='paid' WHERE id=?", (pid,))
            if p['customer_id']:
                days = 365 if 'सालाना' in p['plan'] else (90 if '3 महीने' in p['plan'] else 30)
                expiry = (datetime.now() + timedelta(days=days)).strftime('%Y-%m-%d')
                if p['payment_type'] == 'registration':
                    c.execute('UPDATE customers SET active=1, blocked=0 WHERE id=?', (p['customer_id'],))
                elif p['payment_type'] == 'membership':
                    c.execute('UPDATE customers SET active=1, blocked=0, plan=?, expires_at=? WHERE id=?', (p['plan'], expiry, p['customer_id']))
    flash('Payment Approve कर दिया गया।', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/payment/<int:pid>/reject', methods=['POST'])
@admin_required
def reject_payment(pid):
    reason = request.form.get('reject_reason', 'UTR / विवरण मेल नहीं खाया').strip()
    with db() as c:
        c.execute("UPDATE payments SET status='rejected', reject_reason=? WHERE id=?", (reason, pid))
    flash('Payment Reject कर दिया गया।', 'error')
    return redirect(url_for('admin'))

def make_backup():
    with db() as c:
        data = {
            'format': 'sandeep-digital-seva-backup-v2',
            'created_at': datetime.now(timezone.utc).isoformat(),
            'services': [dict(x) for x in c.execute('SELECT * FROM services')],
            'categories': [dict(x) for x in c.execute('SELECT * FROM categories')],
            'settings': [dict(x) for x in c.execute("SELECT key,value FROM settings WHERE key NOT IN ('google_refresh_token','backup_status','gemini_api_key')")],
            'headlines': [dict(x) for x in c.execute('SELECT * FROM headlines')],
            'featured_updates': [dict(x) for x in c.execute('SELECT * FROM featured_updates')],
            'banners': [dict(x) for x in c.execute('SELECT * FROM banners')],
            'ads': [dict(x) for x in c.execute('SELECT * FROM ads')],
            'media': dict(c.execute('SELECT * FROM media WHERE id=1').fetchone() or {}),
            'customers': [dict(x) for x in c.execute('SELECT id,full_name,mobile,email,active,blocked,block_reason,plan,expires_at,created_at,last_login FROM customers')],
            'payments': [dict(x) for x in c.execute('SELECT * FROM payments')]
        }
    return json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')

@app.route('/admin/backup/download')
@admin_required
def backup_download():
    b = make_backup()
    return send_file(io.BytesIO(b), mimetype='application/json', as_attachment=True, download_name='sandeep-digital-seva-backup-' + datetime.now().strftime('%Y%m%d-%H%M') + '.json')

@app.route('/admin/backup/restore', methods=['POST'])
@admin_required
def backup_restore():
    f = request.files.get('backup_file')
    if not f:
        flash('पहले बैकअप फाइल चुनें।', 'error')
        return redirect(url_for('admin'))
    try:
        data = json.loads(f.read().decode('utf-8'))
        if data.get('format') not in ('sandeep-digital-seva-backup-v1', 'sandeep-digital-seva-backup-v2'):
            raise ValueError('गलत बैकअप फाइल')
        for s in data.get('services', []):
            if not s.get('title') or not s.get('url', '').startswith(('https://', 'http://')):
                raise ValueError('सेवा डेटा सही नहीं है')
        with db() as c:
            c.execute('DELETE FROM services')
            c.execute('DELETE FROM headlines')
            c.execute('DELETE FROM featured_updates')
            for s in data.get('services', []):
                c.execute('INSERT INTO services(id,title,category,url,description,keywords,popular,visible,sort_order,is_paid,price,login_required,membership_required,icon_url) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                          (s.get('id'), s['title'], s.get('category', 'अन्य डिजिटल सेवाएँ'), s['url'], s.get('description', ''), s.get('keywords', ''), s.get('popular', 0), s.get('visible', 1), s.get('sort_order', 100), s.get('is_paid', 0), s.get('price', 0), s.get('login_required', 0), s.get('membership_required', 0), s.get('icon_url', '')))
            for h in data.get('headlines', []):
                c.execute('INSERT INTO headlines(id,text,active,sort_order) VALUES(?,?,?,?)', (h.get('id'), h['text'], h.get('active', 1), h.get('sort_order', 100)))
            for u in data.get('featured_updates', []):
                c.execute('INSERT INTO featured_updates(id,title,category,url,details,active,sort_order,created_at,image) VALUES(?,?,?,?,?,?,?,?,?)', (u.get('id'), u['title'], u.get('category', 'जरूरी अपडेट'), u['url'], u.get('details', ''), u.get('active', 1), u.get('sort_order', 100), u.get('created_at'), u.get('image', '')))
            if data.get('media'):
                m = data['media']
                c.execute('INSERT OR IGNORE INTO media(id) VALUES(1)')
                c.execute('UPDATE media SET logo=?,banner=?,profile=?,qr_code=? WHERE id=1', (m.get('logo', ''), m.get('banner', ''), m.get('profile', ''), m.get('qr_code', '')))
            for x in data.get('settings', []):
                if x.get('key') not in ('google_refresh_token', 'backup_status', 'gemini_api_key'):
                    c.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (x['key'], x['value']))
        flash('बैकअप सफलतापूर्वक वापस आ गया।', 'success')
    except Exception as e:
        flash('बैकअप वापस नहीं हो सका: ' + str(e), 'error')
    return redirect(url_for('admin'))

def drive_credentials():
    cid = os.environ.get('GOOGLE_CLIENT_ID')
    secret = os.environ.get('GOOGLE_CLIENT_SECRET')
    refresh = setting('google_refresh_token')
    if not (cid and secret and refresh):
        return None
    return Credentials(None, refresh_token=refresh, token_uri='https://oauth2.googleapis.com/token', client_id=cid, client_secret=secret, scopes=DRIVE_SCOPES)

def drive_service():
    creds = drive_credentials()
    if not creds:
        raise RuntimeError('Google Drive अभी कनेक्ट नहीं है। Admin में Drive कनेक्शन सेट करें।')
    return build('drive', 'v3', credentials=creds, cache_discovery=False)

@app.route('/admin/google/connect')
@admin_required
def google_connect():
    cid = os.environ.get('GOOGLE_CLIENT_ID')
    secret = os.environ.get('GOOGLE_CLIENT_SECRET')
    if not cid or not secret:
        flash('पहले Render Environment में GOOGLE_CLIENT_ID और GOOGLE_CLIENT_SECRET जोड़ने होंगे।', 'error')
        return redirect(url_for('admin'))
    redirect_uri = os.environ.get('GOOGLE_REDIRECT_URI', request.url_root.rstrip('/') + '/admin/google/callback')
    flow = Flow.from_client_config({'web': {'client_id': cid, 'client_secret': secret, 'auth_uri': 'https://accounts.google.com/o/oauth2/auth', 'token_uri': 'https://oauth2.googleapis.com/token', 'redirect_uris': [redirect_uri]}}, scopes=DRIVE_SCOPES, redirect_uri=redirect_uri)
    url, state = flow.authorization_url(access_type='offline', include_granted_scopes='true', prompt='consent')
    session['google_oauth_state'] = state
    return redirect(url)

@app.route('/admin/google/callback')
@admin_required
def google_callback():
    cid = os.environ.get('GOOGLE_CLIENT_ID')
    secret = os.environ.get('GOOGLE_CLIENT_SECRET')
    redirect_uri = os.environ.get('GOOGLE_REDIRECT_URI', request.url_root.rstrip('/') + '/admin/google/callback')
    flow = Flow.from_client_config({'web': {'client_id': cid, 'client_secret': secret, 'auth_uri': 'https://accounts.google.com/o/oauth2/auth', 'token_uri': 'https://oauth2.googleapis.com/token', 'redirect_uris': [redirect_uri]}}, scopes=DRIVE_SCOPES, redirect_uri=redirect_uri, state=session.get('google_oauth_state'))
    try:
        flow.fetch_token(authorization_response=request.url)
        creds = flow.credentials
        if creds.refresh_token:
            set_setting('google_refresh_token', creds.refresh_token)
        flash('Google Drive कनेक्ट हो गया। अब मैनुअल और तय समय का बैकअप भेजा जा सकता है।', 'success')
    except Exception:
        flash('Google Drive कनेक्शन पूरा नहीं हुआ। सेटिंग और Redirect URL जाँचें।', 'error')
    return redirect(url_for('admin'))

def upload_drive_backup():
    service = drive_service()
    content = make_backup()
    name = 'Sandeep-Digital-Seva-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S') + '.json'
    media = MediaIoBaseUpload(io.BytesIO(content), mimetype='application/json', resumable=False)
    service.files().create(body={'name': name, 'mimeType': 'application/json'}, media_body=media, fields='id,name').execute()
    set_setting('backup_status', 'अंतिम Google Drive बैकअप: ' + datetime.now().strftime('%d-%m-%Y %I:%M %p'))
    return name

@app.route('/admin/backup/google', methods=['POST'])
@admin_required
def google_backup():
    try:
        name = upload_drive_backup()
        flash('Google Drive पर बैकअप सेव हो गया: ' + name, 'success')
    except Exception as e:
        flash('Google Drive बैकअप नहीं हो सका: ' + str(e), 'error')
    return redirect(url_for('admin'))

@app.route('/scheduled-backup', methods=['POST'])
def scheduled_backup():
    token = os.environ.get('BACKUP_JOB_TOKEN', '')
    supplied = request.headers.get('X-Backup-Token', '')
    if not token or not hmac.compare_digest(token, supplied):
        return ('Unauthorized', 401)
    try:
        name = upload_drive_backup()
        return jsonify({'status': 'ok', 'file': name})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/health')
def health():
    return {'status': 'ok'}

init_db()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
