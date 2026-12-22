SANDEEP DIGITAL SEVA & CSC CENTRE — UPDATED PACKAGE

यह पैकेज पिछली Final Config ZIP को सुधारकर बनाया गया है।

इस पैकेज में मौजूद सुविधाएँ:
1. मोबाइल के अनुकूल हिंदी वेबसाइट, सेवा खोज और लोकप्रिय सेवाएँ।
2. जरूरी अपडेट, एडमिट कार्ड/रिजल्ट लिंक और कई चलती हेडलाइन।
3. Admin Dashboard से सेवा लिंक जोड़ना, बदलना, छिपाना और हटाना।
4. ग्राहक ID पंजीकरण, ग्राहक लॉगिन और सेवाओं से पहले लॉगिन अनिवार्य करने के अलग-अलग स्विच।
5. Admin द्वारा ग्राहक सक्रिय/ब्लॉक करना और पासवर्ड रीसेट करना।
6. लोगो, वेबसाइट बैनर, प्रोफाइल फोटो और सूचना की फोटो अपलोड/हटाना।
7. जरूरी अपडेट के साथ फोटो जोड़ना, बदलना और हटाना।
8. वेबसाइट की सामग्री का JSON बैकअप डाउनलोड/Restore और Google Drive OAuth कनेक्शन का आधार।
9. GitHub Actions की दैनिक बैकअप workflow; scheduled endpoint को POST के अनुरूप किया गया है।
10. सेवा लिंक पर ग्राहक लॉगिन की जाँच सर्वर पर भी होती है, केवल बटन छिपाकर नहीं।

बहुत जरूरी सीमाएँ — कृपया पढ़ें:
- OTP/SMS/Gmail verification अभी किसी SMS या Email provider से जुड़ा नहीं है। इसलिए OTP सत्यापन चालू होने का दावा नहीं है।
- Razorpay का असली Checkout, Dynamic QR, payment webhook और automatic payment verification अभी लागू नहीं हैं। Dashboard के Razorpay/payment switches केवल तैयारी/सेटिंग हैं; इन्हें ON करके वास्तविक भुगतान शुरू न मानें।
- Google Drive बैकअप के लिए Google OAuth Client ID/Secret, Redirect URI और GitHub Actions के APP_URL तथा BACKUP_JOB_TOKEN secrets सेट करने होंगे। Google खाता पासवर्ड कभी वेबसाइट में न डालें।
- Render Free की स्थानीय फाइलें और SQLite डेटा पुनः deploy/restart या instance बदलने पर मिट सकते हैं। फोटो और डेटाबेस को स्थायी रखने के लिए Render Persistent Disk या बाहरी storage/database लगाना आवश्यक है। केवल इस ZIP से स्थायी storage अपने-आप नहीं जुड़ता।
- Restore वर्तमान सेवाओं/हेडलाइन/अपडेट/सेटिंग को बैकअप से बदलता है। Restore से पहले अलग बैकअप डाउनलोड कर लें।
- यह पैकेज Python syntax और Jinja template syntax जाँच से गुजारा गया है। इस वातावरण में Flask dependency उपलब्ध न होने के कारण पूरा Flask server/test-client runtime test नहीं हो सका। Render पर deploy से पहले staging/backup रखें।

DEPLOYMENT:
- ZIP में sandeep_digital_seva_website नाम का project folder है। उसी folder की सामग्री GitHub repository के root में रखें (templates और static folder सहित)।
- Render का मौजूदा service और URL बनाए रखें।
- Render Environment Variables (SECRET_KEY, ADMIN_USERNAME, ADMIN_PASSWORD_HASH) को न बदलें। Existing admin credentials सुरक्षित रखें।
- requirements.txt में दी गई dependencies Render build के समय install होंगी।
