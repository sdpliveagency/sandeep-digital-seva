Sandeep Digital Seva — अपडेटेड वेबसाइट पैकेज

नए फीचर:
- Admin से जरूरी अपडेट/एडमिट कार्ड/रिजल्ट/मार्कशीट/भर्ती के लिंक जोड़ना, छिपाना और हटाना।
- कई चलती हेडलाइन जोड़ना/छिपाना/हटाना।
- JSON बैकअप डाउनलोड और Restore।
- Google Drive पर मैनुअल बैकअप और GitHub Actions के जरिए रोजाना स्वचालित बैकअप का विकल्प।

महत्वपूर्ण: आपका मौजूदा ADMIN_USERNAME, ADMIN_PASSWORD_HASH और SECRET_KEY Render पर जैसे हैं वैसे ही रहने दें। उन्हें बदलना/हटाना नहीं है।

Google Drive सेटअप (एक बार):
1. Google Cloud Console में project बनाकर Google Drive API चालू करें।
2. OAuth Client ID (Web application) बनाएं। Authorized redirect URI में https://आपका-render-लिंक/admin/google/callback जोड़ें।
3. Render Environment में GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI और BACKUP_JOB_TOKEN जोड़ें। BACKUP_JOB_TOKEN कोई लंबा random secret हो; इसे वेबसाइट पर सार्वजनिक न करें।
4. वेबसाइट Admin में Google Drive जोड़ें दबाकर अपने Google खाते से अनुमति दें। Google पासवर्ड वेबसाइट में कभी न डालें।
5. GitHub repository Settings > Secrets and variables > Actions में APP_URL (https://आपका-render-link) और BACKUP_JOB_TOKEN जोड़ें। workflow रोजाना 01:30 UTC पर चलेगा; Actions tab से manual run भी किया जा सकता है।

Deploy: Build command pip install -r requirements.txt ; Start command gunicorn app:app

डेटाबेस: Render की अस्थायी filesystem पर SQLite स्थायी नहीं है। लगातार भरोसेमंद live उपयोग के लिए persistent disk या managed PostgreSQL की जरूरत होगी। Google Drive backup इस समस्या का अतिरिक्त बचाव है, इसका विकल्प नहीं। पहले से मौजूद database का अलग backup रखें।
