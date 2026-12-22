========================================================
संदीप डिजिटल सेवा केंद्र (Sandeep Digital Seva) — Final Build
स्थान: ढ़ाढ़वा पंचायत, नवलपुर, योगापट्टी, पश्चिमी चंपारण, बिहार
========================================================

1. डिफ़ॉल्ट Admin लॉगिन विवरण:
   - गुप्त लॉगिन रास्ता: अपनी वेबसाइट के आगे /admin-login खोलें (या ऊपर SD लोगो पर लगातार 5 बार टैप करें)
   - Admin ID / Username: admin
   - Admin Password: sandeep123
   (लॉगिन करने के बाद Admin Dashboard से आप अपना नया Username और Password सेट कर सकते हैं)

2. मुख्य शामिल किए गए फीचर्स:
   - पब्लिक वेबसाइट से Admin Login बटन पूरी तरह छिपा हुआ।
   - किसी भी सेवा पर 'Free' टैग नहीं; केवल Paid/Membership सेवा पर शुल्क दिखेगा।
   - Smart Hybrid Most Popular: असली Open Count × Boost Multiplier (1x से 100x+ तक खुला नंबर)।
   - Most Popular के नीचे 1-लाइन Paid/Membership स्लाइडर (डिफ़ॉल्ट बंद/OFF, Admin से जब चाहें चालू करें)।
   - All-in-One Monthly ID: डिफ़ॉल्ट बंद (अभी Free चलाने के लिए); चालू करने पर Admin द्वारा Approve करते ही 30 दिनों का काउंटडाउन शुरू और समय पूरा होते ही Auto-Lock।
   - हर सेवा के लिए Home / Category / Search के अलग-अलग Show/Hide विकल्प + Smart Fuzzy Search।
   - WhatsApp बटन सभी कार्ड्स से डिफ़ॉल्ट बंद (Admin से पूरी वेबसाइट या किसी एक सेवा पर चालू करने का विकल्प)।
   - About & Contact में 3 अलग बॉक्स (नई सेवा अनुरोध, विज्ञापन संपर्क, सुझाव) + सब पर Hide/Show नियंत्रण।
   - बैनर, प्रोफाइल फोटो और QR कोड डेटाबेस में स्थायी रूप से सेव होते हैं ताकि रीस्टार्ट पर न हटें।

3. GitHub व Render पर अपलोड करने का तरीका:
   - इस ZIP को Extract करें।
   - अंदर की सभी फाइलें (app.py, requirements.txt, .gitignore, templates/, static/) अपने GitHub रिपॉज़िटरी (sdpliveagency/sandeep-digital-seva) में अपलोड करें।
   - Render पर Start Command: gunicorn app:app
