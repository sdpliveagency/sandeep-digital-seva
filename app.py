import os, io, json, sqlite3, secrets, hmac
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, jsonify
from werkzeug.security import check_password_hash
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload, MediaIoBaseDownload

APP_DIR=os.path.dirname(os.path.abspath(__file__))
DB_PATH=os.environ.get("DATABASE_PATH", os.path.join(APP_DIR,"portal.db"))
app=Flask(__name__)
app.secret_key=os.environ.get("SECRET_KEY","change-this-before-deployment")
ADMIN_USERNAME=os.environ.get("ADMIN_USERNAME","admin")
ADMIN_PASSWORD_HASH=os.environ.get("ADMIN_PASSWORD_HASH")
DRIVE_SCOPES=["https://www.googleapis.com/auth/drive.file"]

def db():
    c=sqlite3.connect(DB_PATH,timeout=30); c.row_factory=sqlite3.Row; return c

def init_db():
    with db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS services(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,category TEXT NOT NULL,url TEXT NOT NULL,description TEXT DEFAULT '',keywords TEXT DEFAULT '',popular INTEGER DEFAULT 0,visible INTEGER DEFAULT 1,sort_order INTEGER DEFAULT 100)''')
        c.execute('CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        c.execute('''CREATE TABLE IF NOT EXISTS headlines(id INTEGER PRIMARY KEY AUTOINCREMENT,text TEXT NOT NULL,active INTEGER DEFAULT 1,sort_order INTEGER DEFAULT 100)''')
        c.execute('''CREATE TABLE IF NOT EXISTS featured_updates(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,category TEXT DEFAULT 'जरूरी अपडेट',url TEXT NOT NULL,details TEXT DEFAULT '',active INTEGER DEFAULT 1,sort_order INTEGER DEFAULT 100,created_at TEXT DEFAULT CURRENT_TIMESTAMP)''')
        if c.execute('SELECT COUNT(*) FROM services').fetchone()[0]==0:
            rows=[("PAN कार्ड - UTI","PAN कार्ड","https://www.myutiitsl.com/panonlineservices/CSCLogin","CSC के माध्यम से PAN सेवा","pan पैन uti",1,1,1),("PAN कार्ड - NSDL","PAN कार्ड","https://egovcsc.csccloud.in/nsdl/","CSC PAN सेवा पोर्टल","pan पैन nsdl",1,1,2),("वोटर सेवा पोर्टल","वोटर कार्ड","https://voters.eci.gov.in/","मतदाता सेवाओं का आधिकारिक पोर्टल","voter वोटर मतदाता चुनाव",1,1,3),("मतदाता सूची में नाम खोजें","वोटर कार्ड","https://electoralsearch.eci.gov.in/","मतदाता सूची में अपना नाम खोजें","voter search नाम खोज",1,1,4),("My Aadhaar","आधार","https://myaadhaar.uidai.gov.in/","आधार की ऑनलाइन सेवाएँ","aadhaar aadhar आधार uidai",1,1,5),("बिहार RTPS","बिहार सेवाएँ","https://serviceonline.bihar.gov.in/","बिहार की ऑनलाइन प्रमाणपत्र सेवाएँ","rtps जाति आय निवास प्रमाणपत्र",1,1,6),("PM-KISAN","किसान सेवाएँ","https://pmkisan.gov.in/","किसान सम्मान निधि की आधिकारिक वेबसाइट","kisan किसान पीएम किसान",1,1,7),("आयुष्मान भारत लाभार्थी पोर्टल","स्वास्थ्य","https://beneficiary.nha.gov.in/","आयुष्मान कार्ड से संबंधित सेवाएँ","ayushman आयुष्मान health",1,1,8),("बिहार भूमि","बिहार सेवाएँ","https://biharbhumi.bihar.gov.in/","जमीन और राजस्व से संबंधित सेवाएँ","bhumi भूमि जमाबंदी जमीन",0,1,9),("ई-श्रम","श्रमिक सेवाएँ","https://eshram.gov.in/","ई-श्रम की आधिकारिक वेबसाइट","e shram श्रमिक",0,1,10),("DigiLocker","अन्य सरकारी सेवाएँ","https://www.digilocker.gov.in/","डिजिटल दस्तावेज सेवाएँ","digilocker डिजिलॉकर",0,1,11),("IRCTC","यात्रा","https://www.irctc.co.in/","रेल टिकट बुकिंग की आधिकारिक वेबसाइट","train railway रेल टिकट",0,1,12)]
            c.executemany('INSERT INTO services(title,category,url,description,keywords,popular,visible,sort_order) VALUES(?,?,?,?,?,?,?,?)',rows)
        defaults={"site_name":"Sandeep Digital Seva & CSC Centre","owner":"संचालक: संदीप कुमार | CSC VLE","address":"दुधियावा बाजार, ढा़ढ़वा पंचायत, योगापट्टी, पश्चिम चंपारण, बिहार","phone":"","whatsapp":"","about":"आपकी हर डिजिटल सेवा, एक ही जगह। सरकारी सेवाओं के सही लिंक और आसान जानकारी।","notice":"नई सूचना और सेवाओं के लिए इस पेज को देखते रहें।","ai_intro":"नमस्ते! मैं Sandeep AI Assistant हूँ। मैं सरकारी सेवाओं की सामान्य जानकारी और सही पोर्टल खोजने में मदद कर सकता हूँ।"}
        for k,v in defaults.items(): c.execute('INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)',(k,v))
        if c.execute('SELECT COUNT(*) FROM headlines').fetchone()[0]==0:
            lines=["नई सूचना और सेवाओं के लिए इस पेज को देखते रहें।","PAN कार्ड और वोटर कार्ड से संबंधित जानकारी के लिए संपर्क करें।","PM-KISAN e-KYC और किसान सेवाओं की जानकारी उपलब्ध है।","बिहार जाति, आय और निवास प्रमाणपत्र के लिए RTPS पोर्टल खोलें।","सभी सरकारी आवेदन संबंधित आधिकारिक पोर्टल पर ही करें।"]
            c.executemany('INSERT INTO headlines(text,active,sort_order) VALUES(?,1,?)',[(v,i) for i,v in enumerate(lines,1)])
        if c.execute('SELECT COUNT(*) FROM featured_updates').fetchone()[0]==0:
            starter=[('बिहार बोर्ड की आधिकारिक वेबसाइट','बोर्ड सूचना','https://biharboardonline.bihar.gov.in/','एडमिट कार्ड, परीक्षा और बोर्ड की नई सूचनाएँ',1),('बिहार बोर्ड रिजल्ट पोर्टल','रिजल्ट / मार्कशीट','https://results.biharboardonline.com/','रिजल्ट जारी होने पर आधिकारिक पोर्टल पर देखें',2),('DigiLocker – डिजिटल मार्कशीट','मार्कशीट','https://www.digilocker.gov.in/','उपलब्ध डिजिटल शैक्षणिक दस्तावेज यहाँ देखें',3)]
            c.executemany('INSERT INTO featured_updates(title,category,url,details,active,sort_order) VALUES(?,?,?,?,1,?)',starter)

def setting(k,d=''):
    with db() as c:
        r=c.execute('SELECT value FROM settings WHERE key=?',(k,)).fetchone(); return r['value'] if r else d

def set_setting(k,v):
    with db() as c: c.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,v))

def admin_required(fn):
    @wraps(fn)
    def w(*a,**kw):
        if not session.get('admin'): return redirect(url_for('login',next=request.path))
        return fn(*a,**kw)
    return w

@app.context_processor
def inject(): return {'site_name':setting('site_name','Sandeep Digital Seva & CSC Centre')}

@app.route('/')
def home():
    q=request.args.get('q','').strip(); category=request.args.get('category','').strip()
    with db() as c:
        sql='SELECT * FROM services WHERE visible=1'; p=[]
        if category: sql+=' AND category=?'; p.append(category)
        if q:
            sql+=' AND (title LIKE ? OR category LIKE ? OR description LIKE ? OR keywords LIKE ?)'; like='%'+q+'%'; p += [like]*4
        sql+=' ORDER BY popular DESC,sort_order,title'; services=c.execute(sql,p).fetchall()
        categories=c.execute('SELECT DISTINCT category FROM services WHERE visible=1 ORDER BY category').fetchall()
        headlines=c.execute('SELECT * FROM headlines WHERE active=1 ORDER BY sort_order,id').fetchall()
        updates=c.execute('SELECT * FROM featured_updates WHERE active=1 ORDER BY sort_order,id DESC').fetchall()
    return render_template('home.html',services=services,popular=[s for s in services if s['popular']],categories=categories,q=q,category=category,about=setting('about'),notice=setting('notice'),address=setting('address'),owner=setting('owner'),phone=setting('phone'),whatsapp=setting('whatsapp'),ai_intro=setting('ai_intro'),headlines=headlines,updates=updates)

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        if ADMIN_PASSWORD_HASH and request.form.get('username','')==ADMIN_USERNAME and check_password_hash(ADMIN_PASSWORD_HASH,request.form.get('password','')):
            session.clear(); session['admin']=True; return redirect(url_for('admin'))
        flash('यूजरनेम या पासवर्ड सही नहीं है।','error')
    return render_template('login.html')
@app.route('/logout')
def logout(): session.clear(); return redirect(url_for('home'))

@app.route('/admin')
@admin_required
def admin():
    with db() as c:
        services=c.execute('SELECT * FROM services ORDER BY sort_order,id').fetchall(); headlines=c.execute('SELECT * FROM headlines ORDER BY sort_order,id').fetchall(); updates=c.execute('SELECT * FROM featured_updates ORDER BY sort_order,id DESC').fetchall()
    keys=['site_name','owner','address','phone','whatsapp','about','notice','ai_intro']; settings={k:setting(k) for k in keys}
    return render_template('admin.html',services=services,settings=settings,headlines=headlines,updates=updates,drive_ready=bool(setting('google_refresh_token')),backup_status=setting('backup_status','अभी बैकअप नहीं लिया गया।'))

@app.route('/admin/service',methods=['POST'])
@admin_required
def save_service():
    sid=request.form.get('id','').strip()
    try: order=int(request.form.get('sort_order') or 100)
    except ValueError: order=100
    vals=(request.form.get('title','').strip(),request.form.get('category','').strip(),request.form.get('url','').strip(),request.form.get('description','').strip(),request.form.get('keywords','').strip(),1 if request.form.get('popular') else 0,1 if request.form.get('visible') else 0,order)
    if not vals[0] or not vals[1] or not vals[2].startswith(('https://','http://')): flash('नाम, श्रेणी और सही लिंक भरें।','error'); return redirect(url_for('admin'))
    with db() as c:
        if sid: c.execute('UPDATE services SET title=?,category=?,url=?,description=?,keywords=?,popular=?,visible=?,sort_order=? WHERE id=?',vals+(sid,))
        else: c.execute('INSERT INTO services(title,category,url,description,keywords,popular,visible,sort_order) VALUES(?,?,?,?,?,?,?,?)',vals)
    flash('सेवा सेव हो गई।','success'); return redirect(url_for('admin'))
@app.route('/admin/service/<int:sid>/delete',methods=['POST'])
@admin_required
def delete_service(sid):
    with db() as c: c.execute('DELETE FROM services WHERE id=?',(sid,))
    flash('सेवा हटा दी गई।','success'); return redirect(url_for('admin'))
@app.route('/admin/settings',methods=['POST'])
@admin_required
def save_settings():
    for k in ['site_name','owner','address','phone','whatsapp','about','notice','ai_intro']: set_setting(k,request.form.get(k,'').strip())
    flash('वेबसाइट की जानकारी अपडेट हो गई।','success'); return redirect(url_for('admin'))

@app.route('/admin/headline',methods=['POST'])
@admin_required
def add_headline():
    t=request.form.get('text','').strip()
    if t:
        try: order=int(request.form.get('sort_order') or 100)
        except ValueError: order=100
        with db() as c: c.execute('INSERT INTO headlines(text,active,sort_order) VALUES(?,?,?)',(t,1 if request.form.get('active') else 0,order))
    flash('हेडलाइन जोड़ दी गई।','success'); return redirect(url_for('admin'))
@app.route('/admin/headline/<int:hid>/delete',methods=['POST'])
@admin_required
def delete_headline(hid):
    with db() as c: c.execute('DELETE FROM headlines WHERE id=?',(hid,))
    return redirect(url_for('admin'))
@app.route('/admin/headline/<int:hid>/toggle',methods=['POST'])
@admin_required
def toggle_headline(hid):
    with db() as c: c.execute('UPDATE headlines SET active=1-active WHERE id=?',(hid,))
    return redirect(url_for('admin'))

@app.route('/admin/update',methods=['POST'])
@admin_required
def add_update():
    title=request.form.get('title','').strip(); url=request.form.get('url','').strip(); cat=request.form.get('category','जरूरी अपडेट').strip(); details=request.form.get('details','').strip()
    try: order=int(request.form.get('sort_order') or 1)
    except ValueError: order=1
    if title and url.startswith(('https://','http://')):
        with db() as c: c.execute('INSERT INTO featured_updates(title,category,url,details,active,sort_order) VALUES(?,?,?,?,1,?)',(title,cat,url,details,order))
        flash('जरूरी अपडेट जोड़ दिया गया।','success')
    else: flash('शीर्षक और सही http/https लिंक जरूरी है।','error')
    return redirect(url_for('admin'))
@app.route('/admin/update/<int:uid>/delete',methods=['POST'])
@admin_required
def delete_update(uid):
    with db() as c: c.execute('DELETE FROM featured_updates WHERE id=?',(uid,))
    return redirect(url_for('admin'))
@app.route('/admin/update/<int:uid>/toggle',methods=['POST'])
@admin_required
def toggle_update(uid):
    with db() as c: c.execute('UPDATE featured_updates SET active=1-active WHERE id=?',(uid,))
    return redirect(url_for('admin'))

# JSON backup includes website content only; never exports admin credentials or OAuth secrets.
def make_backup():
    with db() as c:
        data={'format':'sandeep-digital-seva-backup-v1','created_at':datetime.now(timezone.utc).isoformat(),'services':[dict(x) for x in c.execute('SELECT * FROM services')],'settings':[dict(x) for x in c.execute("SELECT key,value FROM settings WHERE key NOT IN ('google_refresh_token','backup_status')")],'headlines':[dict(x) for x in c.execute('SELECT * FROM headlines')],'featured_updates':[dict(x) for x in c.execute('SELECT * FROM featured_updates')]}
    return json.dumps(data,ensure_ascii=False,indent=2).encode('utf-8')
@app.route('/admin/backup/download')
@admin_required
def backup_download():
    b=make_backup(); return send_file(io.BytesIO(b),mimetype='application/json',as_attachment=True,download_name='sandeep-digital-seva-backup-'+datetime.now().strftime('%Y%m%d-%H%M')+'.json')
@app.route('/admin/backup/restore',methods=['POST'])
@admin_required
def backup_restore():
    f=request.files.get('backup_file')
    if not f: flash('पहले बैकअप फाइल चुनें।','error'); return redirect(url_for('admin'))
    try:
        data=json.loads(f.read().decode('utf-8'))
        if data.get('format')!='sandeep-digital-seva-backup-v1': raise ValueError('गलत बैकअप फाइल')
        # Validate links and required columns before changing data.
        for s in data.get('services',[]):
            if not s.get('title') or not s.get('url','').startswith(('https://','http://')): raise ValueError('सेवा डेटा सही नहीं है')
        with db() as c:
            c.execute('DELETE FROM services'); c.execute('DELETE FROM headlines'); c.execute('DELETE FROM featured_updates')
            for s in data.get('services',[]): c.execute('INSERT INTO services(id,title,category,url,description,keywords,popular,visible,sort_order) VALUES(?,?,?,?,?,?,?,?,?)',(s.get('id'),s['title'],s.get('category','अन्य'),s['url'],s.get('description',''),s.get('keywords',''),s.get('popular',0),s.get('visible',1),s.get('sort_order',100)))
            for h in data.get('headlines',[]): c.execute('INSERT INTO headlines(id,text,active,sort_order) VALUES(?,?,?,?)',(h.get('id'),h['text'],h.get('active',1),h.get('sort_order',100)))
            for u in data.get('featured_updates',[]): c.execute('INSERT INTO featured_updates(id,title,category,url,details,active,sort_order,created_at) VALUES(?,?,?,?,?,?,?,?)',(u.get('id'),u['title'],u.get('category','जरूरी अपडेट'),u['url'],u.get('details',''),u.get('active',1),u.get('sort_order',100),u.get('created_at')))
            for x in data.get('settings',[]):
                if x.get('key') not in ('google_refresh_token','backup_status'): c.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(x['key'],x['value']))
        flash('बैकअप सफलतापूर्वक वापस आ गया।','success')
    except Exception as e: flash('बैकअप वापस नहीं हो सका: '+str(e),'error')
    return redirect(url_for('admin'))

def drive_credentials():
    cid=os.environ.get('GOOGLE_CLIENT_ID'); secret=os.environ.get('GOOGLE_CLIENT_SECRET'); refresh=setting('google_refresh_token')
    if not (cid and secret and refresh): return None
    return Credentials(None,refresh_token=refresh,token_uri='https://oauth2.googleapis.com/token',client_id=cid,client_secret=secret,scopes=DRIVE_SCOPES)
def drive_service():
    creds=drive_credentials()
    if not creds: raise RuntimeError('Google Drive अभी कनेक्ट नहीं है। Admin में Drive कनेक्शन सेट करें।')
    return build('drive','v3',credentials=creds,cache_discovery=False)
@app.route('/admin/google/connect')
@admin_required
def google_connect():
    cid=os.environ.get('GOOGLE_CLIENT_ID'); secret=os.environ.get('GOOGLE_CLIENT_SECRET')
    if not cid or not secret: flash('पहले Render Environment में GOOGLE_CLIENT_ID और GOOGLE_CLIENT_SECRET जोड़ने होंगे।','error'); return redirect(url_for('admin'))
    redirect_uri=os.environ.get('GOOGLE_REDIRECT_URI',request.url_root.rstrip('/')+'/admin/google/callback')
    flow=Flow.from_client_config({'web':{'client_id':cid,'client_secret':secret,'auth_uri':'https://accounts.google.com/o/oauth2/auth','token_uri':'https://oauth2.googleapis.com/token','redirect_uris':[redirect_uri]}},scopes=DRIVE_SCOPES,redirect_uri=redirect_uri)
    url,state=flow.authorization_url(access_type='offline',include_granted_scopes='true',prompt='consent'); session['google_oauth_state']=state
    return redirect(url)
@app.route('/admin/google/callback')
@admin_required
def google_callback():
    cid=os.environ.get('GOOGLE_CLIENT_ID'); secret=os.environ.get('GOOGLE_CLIENT_SECRET'); redirect_uri=os.environ.get('GOOGLE_REDIRECT_URI',request.url_root.rstrip('/')+'/admin/google/callback')
    flow=Flow.from_client_config({'web':{'client_id':cid,'client_secret':secret,'auth_uri':'https://accounts.google.com/o/oauth2/auth','token_uri':'https://oauth2.googleapis.com/token','redirect_uris':[redirect_uri]}},scopes=DRIVE_SCOPES,redirect_uri=redirect_uri,state=session.get('google_oauth_state'))
    try:
        flow.fetch_token(authorization_response=request.url); creds=flow.credentials
        if creds.refresh_token: set_setting('google_refresh_token',creds.refresh_token)
        flash('Google Drive कनेक्ट हो गया। अब मैनुअल और तय समय का बैकअप भेजा जा सकता है।','success')
    except Exception: flash('Google Drive कनेक्शन पूरा नहीं हुआ। सेटिंग और Redirect URL जाँचें।','error')
    return redirect(url_for('admin'))
def upload_drive_backup():
    service=drive_service(); content=make_backup(); name='Sandeep-Digital-Seva-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'.json'
    media=MediaIoBaseUpload(io.BytesIO(content),mimetype='application/json',resumable=False)
    service.files().create(body={'name':name,'mimeType':'application/json'},media_body=media,fields='id,name').execute()
    set_setting('backup_status','अंतिम Google Drive बैकअप: '+datetime.now().strftime('%d-%m-%Y %I:%M %p'))
    return name
@app.route('/admin/backup/google',methods=['POST'])
@admin_required
def google_backup():
    try: name=upload_drive_backup(); flash('Google Drive पर बैकअप सेव हो गया: '+name,'success')
    except Exception as e: flash('Google Drive बैकअप नहीं हो सका: '+str(e),'error')
    return redirect(url_for('admin'))
@app.route('/scheduled-backup')
def scheduled_backup():
    token=os.environ.get('BACKUP_JOB_TOKEN',''); supplied=request.headers.get('X-Backup-Token','')
    if not token or not hmac.compare_digest(token,supplied): return ('Unauthorized',401)
    try: name=upload_drive_backup(); return jsonify({'status':'ok','file':name})
    except Exception as e: return jsonify({'status':'error','message':str(e)}),500
@app.route('/health')
def health(): return {'status':'ok'}
init_db()
if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.environ.get('PORT',5000)),debug=False)
