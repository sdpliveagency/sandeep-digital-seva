SANDEEP DIGITAL SEVA & CSC CENTRE — शुरुआती वेबसाइट प्रोजेक्ट

यह एक काम करने वाला शुरुआती वेब ऐप है। इसमें:
- जनता के लिए खुला होमपेज
- हिंदी में सेवा खोज और श्रेणी फ़िल्टर
- लोकप्रिय सेवाएँ सबसे ऊपर
- Admin login
- Admin से लिंक जोड़ना, बदलना, हटाना, दिखाना/छिपाना और क्रम बदलना
- वेबसाइट परिचय, नोटिस, संपर्क और AI परिचय संपादित करना

महत्वपूर्ण:
1) यह अभी आपके कंप्यूटर पर चलाने और आगे होस्टिंग पर लगाने के लिए प्रोजेक्ट है; इंटरनेट पर लाइव वेबसाइट अभी प्रकाशित नहीं हुई है।
2) लाइव करने के लिए सुरक्षित hosting/server, domain, HTTPS, नियमित backup और environment variables सेट करना जरूरी है।
3) कोई admin password इस फाइल में रखा नहीं गया है। नया और अलग पासवर्ड बनाएं।
4) उदाहरण के रूप में कुछ सरकारी लिंक जोड़े हैं। लाइव करने से पहले हर लिंक को जांचें; Admin से लिंक बदले जा सकते हैं।
5) इस शुरुआती संस्करण में असली AI API, फोटो/PDF processing tools, appointment booking, जनता के सुझावों का inbox और analytics अभी नहीं जोड़े गए हैं। इन्हें अगले चरण में जोड़ना होगा।
6) अभी फोटो के स्थान पर SD लोगो है। आपकी अनुमति से असली फोटो बाद में लगाई जाएगी।

स्थानीय रूप से चलाने के लिए:
- Python 3.10+ इंस्टॉल करें।
- इस फ़ोल्डर में terminal खोलें।
- चलाएँ: pip install -r requirements.txt
- एक सुरक्षित पासवर्ड hash बनाने के लिए Python में:
  from werkzeug.security import generate_password_hash
  print(generate_password_hash("अपना-नया-मजबूत-पासवर्ड"))
- फिर environment variables सेट करें:
  ADMIN_USERNAME=अपना-यूजरनेम
  ADMIN_PASSWORD_HASH=ऊपर बना hash
  SECRET_KEY=लंबी-यादृच्छिक-गुप्त-कुंजी
- चलाएँ: python app.py
- ब्राउज़र में http://127.0.0.1:5000 खोलें।
- Admin के लिए /login खोलें।

लाइव होस्टिंग के लिए production WSGI server और hosting-specific setup आवश्यक है।
