========================================================
संदीप डिजिटल सेवा केंद्र (SDP) — फाइनल वेबसाइट पैकेज (v4)
========================================================

1. Default Admin Login Details:
   - गुप्त लॉगिन तरीका: ऊपर कोने वाले SDP लोगो / बैज पर लगातार 5 बार टैप करें।
   - Admin ID / Mobile: 9798609313
   - Default Password : Sandeep@123

2. इस फाइनल अपडेट (v4) में शामिल सभी नए फ़ीचर्स:
   - Maintenance Mode Toggle (ON/OFF): एडमिन पैनल से चालू करने पर केवल Admin और Approved/लॉग-इन सदस्य ही वेबसाइट देख पाएंगे, बाकी विज़िटर्स को आकर्षक मेंटेनेंस संदेश व WhatsApp संपर्क दिखेगा।
   - Portal Share Button: ऊपर हेडर में 1-क्लिक शेयर बटन (मोबाइल Share Sheet या WhatsApp शेयर)।
   - Banner Slide & Equal Views Rotation: हर रिफ्रेश और नए विज़िटर के लिए बैनर रोटेट होगा ताकि सभी बैनर को बराबर व्यूज़ मिलें, साथ ही एडमिन पैनल में स्लाइड ON/OFF टॉगल है।
   - Notice Display (1 से 6 लाइन): नोटिस पट्टी में एक साथ 1 से 6 लाइनें/नोटिस दिखाने का विकल्प।
   - Admin Approval + बिना OTP लॉगिन: नया सदस्य रजिस्ट्रेशन एडमिन अप्रूवल के बाद ही सक्रिय होगा।

3. GitHub और Render पर अपलोड करने का तरीका:
   - इस ZIP फ़ाइल को Extract करें।
   - मुख्य पेज (Root) पर: app.py, requirements.txt, render.yaml, README_HI.txt
   - static/ फ़ोल्डर में: style.css
   - templates/ फ़ोल्डर में: base.html, home.html, login.html, admin.html, maintenance.html
   - Render पर 'Manual Deploy -> Deploy latest commit' दबाएं।
