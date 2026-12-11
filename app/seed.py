"""Database seeding for EduMate demo presentation (departments, SLAs, KB, sample users & tickets)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.ai_triage import CATEGORY_TO_DEPARTMENT, sync_benchmark_to_db
from app.auth import hash_password
from app.models import (
    AIClassificationRecord,
    Assignment,
    CampusLocation,
    CampusPath,
    Complaint,
    ComplaintCategory,
    ComplaintStatusHistory,
    Department,
    EscalationRecord,
    Feedback,
    KnowledgeBaseArticle,
    Notification,
    ServiceLevelAgreement,
    StaffProfile,
    StudentProfile,
    SystemSetting,
    User,
)


def seed_database(db: Session) -> None:
    """Populate initial schema reference data and clearly marked demo presentation records."""
    sync_benchmark_to_db(db)

    if db.query(Department).count() == 0:
        departments = [
            Department(name="Examination Cell", code="EXAM", assignment_group="SN-Exam-Cell", email="examcell@edumate.edu", description="Examinations, hall tickets, results, revaluation, and exam fees.", default_sla_hours=24),
            Department(name="Academic Department", code="ACAD", assignment_group="SN-Academic-Ops", email="academics@edumate.edu", description="Attendance updates, course registration, faculty advisors, and timetable.", default_sla_hours=36),
            Department(name="Accounts & Finance", code="FIN", assignment_group="SN-Accounts-Finance", email="accounts@edumate.edu", description="Tuition fees, scholarships, refunds, and financial receipts.", default_sla_hours=24),
            Department(name="Hostel & Mess Administration", code="HOSTEL", assignment_group="SN-Hostel-Facilities", email="hostel@edumate.edu", description="Hostel rooms, water, electricity, maintenance, and dining mess.", default_sla_hours=24),
            Department(name="Transport Office", code="TRANS", assignment_group="SN-Campus-Transport", email="transport@edumate.edu", description="College bus routes, shuttle passes, and schedules.", default_sla_hours=24),
            Department(name="IT Helpdesk", code="IT", assignment_group="SN-IT-ServiceDesk", email="ithelpdesk@edumate.edu", description="Campus Wi-Fi, LMS/ERP portals, passwords, and computer labs.", default_sla_hours=18),
            Department(name="Central Library", code="LIB", assignment_group="SN-Library-Services", email="library@edumate.edu", description="Book issues, renewals, digital journals, and study rooms.", default_sla_hours=48),
            Department(name="Student Welfare Office", code="SWO", assignment_group="SN-Student-Welfare", email="welfare@edumate.edu", description="ID cards, campus amenities, counseling, and confidential concerns.", default_sla_hours=24),
        ]
        db.add_all(departments)
        db.flush()

    dept_map = {d.name: d for d in db.query(Department).all()}

    if db.query(ComplaintCategory).count() == 0:
        for cat_name, dept_name in CATEGORY_TO_DEPARTMENT.items():
            dept = dept_map.get(dept_name)
            slug = cat_name.lower().replace(" & ", "-").replace(" ", "-")
            db.add(
                ComplaintCategory(
                    name=cat_name,
                    slug=slug,
                    default_department_id=dept.id if dept else None,
                    default_priority="High" if cat_name in ("Examination and Results", "Fees and Scholarships") else "Medium",
                    sla_hours=dept.default_sla_hours if dept else 48,
                    description=f"Smart routing category for {cat_name}.",
                )
            )

    if db.query(ServiceLevelAgreement).count() == 0:
        db.add_all([
            ServiceLevelAgreement(name="Priority 1 - High SLA", priority="High", response_hours=2, resolution_hours=12, escalation_after_hours=12),
            ServiceLevelAgreement(name="Priority 2 - Medium SLA", priority="Medium", response_hours=6, resolution_hours=48, escalation_after_hours=48),
            ServiceLevelAgreement(name="Priority 3 - Low SLA", priority="Low", response_hours=12, resolution_hours=72, escalation_after_hours=72),
        ])

    if db.query(SystemSetting).count() == 0:
        db.add_all([
            SystemSetting(key="auto_escalation_enabled", value="true", description="Automatically escalate tickets exceeding SLA deadlines."),
            SystemSetting(key="ai_auto_routing_enabled", value="true", description="Automatically route incoming tickets to predicted department assignment groups."),
            SystemSetting(key="anonymous_reporting_enabled", value="true", description="Allow confidential anonymous submissions for sensitive concerns."),
            SystemSetting(key="default_language", value="en", description="Default platform UI language (en, te, hi)."),
        ])

    KB_TRANSLATION_MAP = {
        "attendance-correction-process": {
            "category": "Attendance",
            "title_en": "How to Report Missing or Incorrect Attendance",
            "title_te": "తప్పుగా ఉన్న లేదా అప్డేట్ కాని అటెండెన్స్ ను ఎలా సరిదిద్దాలి",
            "title_hi": "गलत या अपडेट न हुई उपस्थिति की रिपोर्ट कैसे करें",
            "title_ta": "தவறான அல்லது புதுப்பிக்கப்படாத வருகைப்பதிவைப் புகாரளிப்பது எப்படி",
            "title_kn": "ತಪ್ಪಾದ ಅಥವಾ ನವೀಕರಿಸದ ಹಾಜರಾತಿಯನ್ನು ವರದಿ ಮಾಡುವುದು ಹೇಗೆ",
            "title_ml": "തെറ്റായ അല്ലെങ്കിൽ അപ്‌ഡേറ്റ് ചെയ്യാത്ത ഹാജർ എങ്ങനെ റിപ്പോർട്ട് ചെയ്യാം",
            "title_mr": "चुकीची किंवा अद्यतनित न झालेली उपस्थिती कशी नोंदवावी",
            "content_en": "If your attendance is not updated within 48 hours of a class or medical/OD leave, submit a complaint under 'Attendance' with the subject code, date, and faculty name. The Academic Department verifies biometric/register logs and updates the ERP.",
            "content_te": "మీ తరగతి లేదా మెడికల్ సెలవు తర్వాత 48 గంటల్లో అటెండెన్స్ అప్డేట్ కాకపోతే, సబ్జెక్ట్ కోడ్ మరియు తేదీతో 'Attendance' విభాగంలో ఫిర్యాదు చేయండి. అకాడమిక్ విభాగం దీనిని పరిశీలించి అప్డేట్ చేస్తుంది.",
            "content_hi": "यदि आपकी कक्षा या चिकित्सा अवकाश के 48 घंटों के भीतर उपस्थिति अपडेट नहीं होती है, तो विषय कोड और तारीख के साथ 'Attendance' श्रेणी में शिकायत दर्ज करें। शैक्षणिक विभाग लॉग सत्यापित कर ERP अपडेट करता है।",
            "content_ta": "வகுப்பு அல்லது மருத்துவ விடுப்புக்குப் பிறகு 48 மணி நேரத்தில் வருகைப்பதிவு புதுப்பிக்கப்படாவிட்டால், பாடக் குறியீடு மற்றும் தேதியுடன் 'Attendance' பிரிவில் புகார் அளிக்கவும்.",
            "content_kn": "ತರಗತಿ ಅಥವಾ ವೈದ್ಯಕೀಯ ರಜೆಯ 48 ಗಂಟೆಗಳ ಒಳಗೆ ಹಾಜರಾತಿ ನವೀಕರಿಸದಿದ್ದರೆ, ವಿಷಯ ಕೋಡ್ ಮತ್ತು ದಿನಾಂಕದೊಂದಿಗೆ 'Attendance' ವಿಭಾಗದಲ್ಲಿ ದೂರು ಸಲ್ಲಿಸಿ.",
            "content_ml": "ക്ലാസ്സ് അല്ലെങ്കിൽ മെഡിക്കൽ ലീവിന് ശേഷം 48 മണിക്കൂറിനുള്ളിൽ ഹാജർ അപ്ഡേറ്റ് ആയില്ലെങ്കിൽ, വിഷയ കോഡും തീയതിയും സഹിതം 'Attendance' വിഭാഗത്തിൽ പരാതി നൽകുക.",
            "content_mr": "वर्ग किंवा वैद्यकीय रजेनंतर ४८ तासांत उपस्थिती अद्यतनित न झाल्यास, विषय कोड आणि तारखेसह 'Attendance' मध्ये तक्रार नोंदवा.",
            "department_name": "Academic Department",
            "tags": "attendance,biometric,od,medical leave",
            "views_count": 142,
            "helpful_count": 38,
        },
        "exam-fee-payment-not-reflecting": {
            "category": "Examination and Results",
            "title_en": "Examination Fee Deducted But Not Showing on Portal",
            "title_te": "పరీక్ష ఫీజు చెల్లించినా పోర్టల్ లో చూపించకపోతే ఏమి చేయాలి",
            "title_hi": "परीक्षा शुल्क कट गया लेकिन पोर्टल पर नहीं दिख रहा",
            "title_ta": "தேர்வு கட்டணம் கழிக்கப்பட்டு போர்ட்டலில் காண்பிக்கவில்லையா",
            "title_kn": "ಪರೀಕ್ಷಾ ಶುಲ್ಕ ಕಡಿತಗೊಂಡಿದ್ದು ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ತೋರಿಸುತ್ತಿಲ್ಲವೇ",
            "title_ml": "പരീക്ഷാ ഫീസ് അക്കൗണ്ടിൽ നിന്ന് പോയിട്ടും പോർട്ടലിൽ കാണുന്നില്ല",
            "title_mr": "परीक्षा शुल्क कापले गेले पण पोर्टलवर दिसत नाही",
            "content_en": "Wait 30 minutes for bank gateway reconciliation. If the payment status remains unpaid, submit a High-priority ticket with your transaction reference number and receipt screenshot. Examination Cell resolves gateway mismatches before hall ticket release.",
            "content_te": "బ్యాంక్ గేట్‌వే కోసం 30 నిమిషాలు వేచి ఉండండి. అప్పటికీ చూపించకపోతే ట్రాన్సాక్షన్ ఐడి మరియు రసీదు స్క్రీన్‌షాట్‌తో ఫిర్యాదు చేయండి. ఎగ్జామినేషన్ సెల్ దీనిని తక్షణమే పరిష్కరిస్తుంది.",
            "content_hi": "बैंक गेटवे के लिए 30 मिनट प्रतीक्षा करें। यदि भुगतान अभी भी नहीं दिखता है, तो ट्रांजैक्शन आईडी और रसीद के साथ शिकायत दर्ज करें। परीक्षा सेल इसे प्राथमिकता पर हल करता है।",
            "content_ta": "வங்கி பரிவர்த்தனை ஒத்திசைவுக்கு 30 நிமிடங்கள் காத்திருக்கவும். இன்னும் காண்பிக்கவில்லை என்றால் பரிவர்த்தனை எண்ணுடன் உயர் முன்னுரிமை புகார் அளிக்கவும்.",
            "content_kn": "ಬ್ಯಾಂಕ್ ಗೇಟ್‌ವೇ ಹೊಂದಾಣಿಕೆಗಾಗಿ 30 ನಿಮಿಷ ಕಾಯಿರಿ. ಪಾವತಿ ತೋರಿಸದಿದ್ದರೆ ಟ್ರಾನ್ಸಾಕ್ಷನ್ ಐಡಿಯೊಂದಿಗೆ ದೂರು ಸಲ್ಲಿಸಿ.",
            "content_ml": "ബാങ്ക് ഗേറ്റ്‌വേ സ്ഥിരീകരണത്തിനായി 30 മിനിറ്റ് കാത്തിരിക്കുക. എന്നിട്ടും കണ്ടില്ലെങ്കിൽ ട്രാൻസാക്ഷൻ ഐഡിയോടെ പരാതി നൽകുക.",
            "content_mr": "बँक गेटवे जुळणीसाठी ३० मिनिटे प्रतीक्षा करा. तरीही न दिसल्यास व्यवहार क्रमांक आणि पावतीसह उच्च प्राधान्याची तक्रार नोंदवा.",
            "department_name": "Examination Cell",
            "tags": "exam fee,payment,hall ticket,revaluation,results",
            "views_count": 215,
            "helpful_count": 64,
        },
        "scholarship-and-tuition-receipts": {
            "category": "Fees and Scholarships",
            "title_en": "Scholarship Verification and Fee Receipt Downloads",
            "title_te": "స్కాలర్‌షిప్ ధృవీకరణ మరియు ఫీజు రసీదులు",
            "title_hi": "छात्रवृत्ति सत्यापन और शुल्क रसीद डाउनलोड",
            "title_ta": "உதவித்தொகை சரிபார்ப்பு மற்றும் கட்டண ரசீதுகள்",
            "title_kn": "ವಿದ್ಯಾರ್ಥಿವೇತನ ಪರಿಶೀಲನೆ ಮತ್ತು ಶುಲ್ಕ ರಸೀದಿಗಳು",
            "title_ml": "സ്കോളർഷിപ്പ് പരിശോധനയും ഫീസ് രസീതുകളും",
            "title_mr": "शिष्यवृत्ती पडताळणी आणि शुल्क पावती डाउनलोड",
            "content_en": "For NSP or state scholarship verification and tuition fee receipts, attach your application ID and submit under 'Fees and Scholarships'. Accounts & Finance processes verifications within 24 working hours.",
            "content_te": "స్కాలర్‌షిప్ ధృవీకరణ మరియు ఫీజు రసీదుల కోసం మీ అప్లికేషన్ ఐడితో 'Fees and Scholarships' కింద ఫిర్యాదు చేయండి.",
            "content_hi": "छात्रवृत्ति सत्यापन और शुल्क रसीद के लिए अपनी आवेदन आईडी संलग्न कर 'Fees and Scholarships' में अनुरोध दर्ज करें।",
            "content_ta": "உதவித்தொகை சரிபார்ப்பு மற்றும் கட்டண ரசீதுகளுக்கு உங்கள் விண்ணப்ப எண்ணை இணைத்து புகார் அளிக்கவும்.",
            "content_kn": "ವಿದ್ಯಾರ್ಥಿವೇತನ ಪರಿಶೀಲನೆ ಮತ್ತು ರಸೀದಿಗಳಿಗಾಗಿ ನಿಮ್ಮ ಅರ್ಜಿ ಸಂಖ್ಯೆಯೊಂದಿಗೆ ದೂರು ಸಲ್ಲಿಸಿ.",
            "content_ml": "സ്കോളർഷിപ്പ് വെരിഫിക്കേഷനും ഫീസ് രസീതിനുമായി അപേക്ഷാ ഐഡി സഹിതം സമർപ്പിക്കുക.",
            "content_mr": "शिष्यवृत्ती पडताळणी आणि पावतीसाठी तुमचा अर्ज क्रमांक जोडून तक्रार नोंदवा.",
            "department_name": "Accounts & Finance",
            "tags": "scholarship,tuition,refund,receipt,accounts",
            "views_count": 118,
            "helpful_count": 29,
        },
        "hostel-maintenance-and-mess": {
            "category": "Hostel",
            "title_en": "Reporting Hostel Maintenance, Water, or Mess Issues",
            "title_te": "హాస్టల్ నీరు, విద్యుత్ మరియు మెస్ సమస్యల నివేదన",
            "title_hi": "हॉस्टल रखरखाव, पानी या मेस समस्याओं की रिपोर्टिंग",
            "title_ta": "விடுதி பராமரிப்பு, தண்ணீர் மற்றும் உணவுப் புகார்கள்",
            "title_kn": "ಹಾಸ್ಟೆಲ್ ನಿರ್ವಹಣೆ, ನೀರು ಮತ್ತು ಮೆಸ್ ಸಮಸ್ಯೆಗಳ ವರದಿ",
            "title_ml": "ഹോസ്റ്റൽ അറ്റകുറ്റപ്പണി, വെള്ളം, മെസ് പ്രശ്നങ്ങൾ",
            "title_mr": "वसतिगृह देखभाल, पाणी आणि मेस समस्या नोंदवणे",
            "content_en": "Specify your Hostel Block, Room Number, and issue type (water, electrical, Wi-Fi, or mess hygiene). Urgent electrical or water failures are flagged High priority for immediate warden dispatch.",
            "content_te": "మీ హాస్టల్ బ్లాక్, గది సంఖ్య మరియు సమస్య వివరాలను పేర్కొనండి. అత్యవసర నీరు లేదా విద్యుత్ సమస్యలకు తక్షణ ప్రాధాన్యత ఇవ్వబడుతుంది.",
            "content_hi": "कृपया अपना हॉस्टल ब्लॉक, कमरा नंबर और समस्या का विवरण दें। पानी या बिजली की आपात समस्याओं को उच्च प्राथमिकता दी जाती है।",
            "content_ta": "உங்கள் விடுதி தொகுதி, அறை எண் மற்றும் பிரச்சனையைக் குறிப்பிடவும். அவசர மின்சாரம் அல்லது தண்ணீர் புகார்களுக்கு உடனடி முன்னுரிமை அளிக்கப்படும்.",
            "content_kn": "ನಿಮ್ಮ ಹಾಸ್ಟೆಲ್ ಬ್ಲಾಕ್, ಕೋಣೆ ಸಂಖ್ಯೆ ಮತ್ತು ಸಮಸ್ಯೆಯನ್ನು ನಮೂದಿಸಿ. ತುರ್ತು ನೀರು ಅಥವಾ ವಿದ್ಯುತ್ ಸಮಸ್ಯೆಗಳಿಗೆ ಹೆಚ್ಚಿನ ಆದ್ಯತೆ ನೀಡಲಾಗುತ್ತದೆ.",
            "content_ml": "നിങ്ങളുടെ ഹോസ്റ്റൽ ബ്ലോക്ക്, റൂം നമ്പർ, പ്രശ്നം എന്നിവ രേഖപ്പെടുത്തുക. അടിയന്തര വെള്ളം, വൈദ്യുതി പ്രശ്നങ്ങൾക്ക് മുൻഗണന നൽകും.",
            "content_mr": "तुमचा वसतिगृह ब्लॉक, खोली क्रमांक आणि समस्या नमूद करा. तातडीच्या पाणी किंवा वीज तक्रारींना उच्च प्राधान्य दिले जाते.",
            "department_name": "Hostel & Mess Administration",
            "tags": "hostel,mess,water,electricity,room",
            "views_count": 96,
            "helpful_count": 25,
        },
        "campus-transport-bus-routes": {
            "category": "Transportation",
            "title_en": "College Bus Routes, Delays, and Pass Renewals",
            "title_te": "కాలేజీ బస్సు రూట్లు మరియు బస్ పాస్ పునరుద్ధరణ",
            "title_hi": "कॉलेज बस रूट, देरी और पास नवीनीकरण",
            "title_ta": "கல்லூரி பேருந்து வழித்தடங்கள், தாமதம் மற்றும் பாஸ் புதுப்பித்தல்",
            "title_kn": "ಕಾಲೇಜು ಬಸ್ ಮಾರ್ಗಗಳು, ವಿಳಂಬ ಮತ್ತು ಪಾಸ್ ನವೀಕರಣ",
            "title_ml": "കോളേജ് ബസ് റൂട്ടുകൾ, വൈകൽ, പാസ് പുതുക്കൽ",
            "title_mr": "कॉलेज बस मार्ग, विलंब आणि पास नूतनीकरण",
            "content_en": "Report missed stops, route delays, or QR bus pass scan errors with your Bus Route Number and boarding point. The Transport Office coordinates directly with route supervisors.",
            "content_te": "బస్సు రూట్ నంబర్ మరియు స్టాప్ వివరాలతో రవాణా సమస్యలను నివేదించండి.",
            "content_hi": "बस रूट नंबर और स्टॉप विवरण के साथ देरी या पास त्रुटि की रिपोर्ट करें।",
            "content_ta": "பேருந்து வழி எண் மற்றும் நிறுத்த விவரங்களுடன் போக்குவரத்துப் புகார்களைப் பதிவு செய்யவும்.",
            "content_kn": "ಬಸ್ ಮಾರ್ಗ ಸಂಖ್ಯೆ ಮತ್ತು ನಿಲ್ದಾಣದ ವಿವರಗಳೊಂದಿಗೆ ಸಾರಿಗೆ ಸಮಸ್ಯೆಗಳನ್ನು ವರದಿ ಮಾಡಿ.",
            "content_ml": "ബസ് റൂട്ട് നമ്പറും സ്റ്റോപ്പ് വിവരങ്ങളും സഹിതം യാത്രാ പ്രശ്നങ്ങൾ റിപ്പോർട്ട് ചെയ്യുക.",
            "content_mr": "बस मार्ग क्रमांक आणि थांब्याच्या तपशीलासह वाहतूक तक्रार नोंदवा.",
            "department_name": "Transport Office",
            "tags": "bus,transport,shuttle,pass,route",
            "views_count": 74,
            "helpful_count": 19,
        },
        "it-portal-wifi-password-reset": {
            "category": "Technical Support",
            "title_en": "Campus Wi-Fi, ERP Login, and Password Recovery",
            "title_te": "క్యాంపస్ వై-ఫై, పోర్టల్ లాగిన్ మరియు పాస్‌వర్డ్ సహాయం",
            "title_hi": "कैंपस वाई-फाई, पोर्टल लॉगिन और पासवर्ड सहायता",
            "title_ta": "வளாக வைஃபை, ERP உள்நுழைவு மற்றும் கடவுச்சொல் மீட்டெடுப்பு",
            "title_kn": "ಕ್ಯಾಂಪಸ್ ವೈ-ಫೈ, ERP ಲಾಗಿನ್ ಮತ್ತು ಪಾಸ್‌ವರ್ಡ್ ಮರುಪಡೆಯುವಿಕೆ",
            "title_ml": "ക്യാമ്പസ് വൈഫൈ, ERP ലോഗിൻ, പാസ്‌വേഡ് സഹായം",
            "title_mr": "कॅम्पस वाय-फाय, ERP लॉगिन आणि पासवर्ड पुनर्प्राप्ती",
            "content_en": "Locked out of ERP/LMS or facing Eduroam Wi-Fi drops? Include your student roll number, device OS, and location block to route directly to the IT Helpdesk.",
            "content_te": "ERP/LMS లాగిన్ లేదా వై-ఫై సమస్యల కోసం మీ రోల్ నంబర్ మరియు బ్లాక్ వివరాలను సమర్పించండి.",
            "content_hi": "ERP/LMS लॉगिन या वाई-फाई समस्या के लिए अपना रोल नंबर और ब्लॉक विवरण दें।",
            "content_ta": "ERP/LMS உள்நுழைவு அல்லது வைஃபை சிக்கல்களுக்கு உங்கள் பதிவு எண் மற்றும் கட்டிட விவரங்களை அனுப்பவும்.",
            "content_kn": "ERP/LMS ಲಾಗಿನ್ ಅಥವಾ ವೈ-ಫೈ ಸಮಸ್ಯೆಗಳಿಗಾಗಿ ನಿಮ್ಮ ನೋಂದಣಿ ಸಂಖ್ಯೆ ಮತ್ತು ಬ್ಲಾಕ್ ವಿವರಗಳನ್ನು ಸಲ್ಲಿಸಿ.",
            "content_ml": "ERP/LMS ലോഗിൻ അല്ലെങ്കിൽ വൈഫൈ പ്രശ്നങ്ങൾക്കായി നിങ്ങളുടെ റോൾ നമ്പറും ബ്ലോക്കും നൽകുക.",
            "content_mr": "ERP/LMS लॉगिन किंवा वाय-फाय समस्येसाठी तुमचा रोल नंबर आणि ब्लॉक तपशील द्या.",
            "department_name": "IT Helpdesk",
            "tags": "wifi,login,password,portal,erp,lms",
            "views_count": 163,
            "helpful_count": 47,
        },
        "general-student-support-and-tracking": {
            "category": "General Issues",
            "title_en": "How to Track Complaints and Submit Confidential Reports",
            "title_te": "ఫిర్యాదులను ట్రాక్ చేయడం మరియు గోప్య నివేదికలు సమర్పించడం",
            "title_hi": "शिकायतों को ट्रैक करना और गोपनीय रिपोर्ट दर्ज करना",
            "title_ta": "புகார்களைக் கண்காணிப்பது மற்றும் ரகசியப் புகார்களைச் சமர்ப்பிப்பது",
            "title_kn": "ದೂರುಗಳನ್ನು ಟ್ರ್ಯಾಕ್ ಮಾಡುವುದು ಮತ್ತು ಗೌಪ್ಯ ವರದಿಗಳನ್ನು ಸಲ್ಲಿಸುವುದು",
            "title_ml": "പരാതികൾ ട്രാക്ക് ചെയ്യുന്നതും രഹസ്യ റിപ്പോർട്ടുകൾ നൽകുന്നതും",
            "title_mr": "तक्रारी ट्रॅक करणे आणि गोपनीय अहवाल सादर करणे",
            "content_en": "Every complaint receives a unique Ticket ID (EDU-YYYY-XXXX). Track live progress under 'My Requests'. For sensitive welfare concerns, toggle 'Submit Anonymously' to restrict identity visibility.",
            "content_te": "ప్రతి ఫిర్యాదుకు ప్రత్యేక టికెట్ ఐడి ఇవ్వబడుతుంది. సున్నితమైన సమస్యల కోసం అజ్ఞాత ఎంపికను ఉపయోగించండి.",
            "content_hi": "प्रत्येक शिकायत को एक विशिष्ट टिकट आईडी मिलती है। संवेदनशील मुद्दों के लिए गुमनाम विकल्प चुनें।",
            "content_ta": "ஒவ்வொரு புகாருக்கும் தனித்துவமான டிக்கெட் ஐடி வழங்கப்படும். ரகசியப் புகார்களுக்கு அடையாளமற்ற முறையைத் தேர்வு செய்யவும்.",
            "content_kn": "ಪ್ರತಿ ದೂರಿಗೂ ಪ್ರತ್ಯೇಕ ಟಿಕೆಟ್ ಐಡಿ ನೀಡಲಾಗುತ್ತದೆ. ಸೂಕ್ಷ್ಮ ವಿಷಯಗಳಿಗೆ ಅನಾಮಧೇಯ ಆಯ್ಕೆಯನ್ನು ಬಳಸಿ.",
            "content_ml": "ഓരോ പരാതിക്കും പ്രത്യേക ടിക്കറ്റ് ഐഡി ലഭിക്കും. രഹസ്യ വിഷയങ്ങൾക്ക് അജ്ഞാത ഓപ്ഷൻ ഉപയോഗിക്കുക.",
            "content_mr": "प्रत्येक तक्रारीला एक अद्वितीय तिकीट आयडी मिळतो. संवेदनशील विषयांसाठी निनावी पर्याय वापरा.",
            "department_name": "Student Welfare Office",
            "tags": "track,ticket,anonymous,id card,welfare",
            "views_count": 130,
            "helpful_count": 41,
        },
    }

    existing_kb = {a.slug: a for a in db.query(KnowledgeBaseArticle).all()}
    for slug, fields in KB_TRANSLATION_MAP.items():
        if slug in existing_kb:
            art = existing_kb[slug]
            for k in ("title_ta", "title_kn", "title_ml", "title_mr", "content_ta", "content_kn", "content_ml", "content_mr"):
                if not getattr(art, k, None):
                    setattr(art, k, fields[k])
        else:
            db.add(KnowledgeBaseArticle(slug=slug, **fields))
    db.flush()

    # Campus Map settings (idempotent)
    campus_settings = [
        ("campus_map_mode", "sample", "Campus map mode: 'sample' or 'verified'."),
        ("campus_map_title", "Sample Campus Layout (Demo Data — Configure Real Map in Admin)", "Display title for campus navigation map."),
        ("campus_map_image", "", "Optional custom campus map image filename stored in uploads."),
        ("external_map_provider", "", "External map service: '', 'openstreetmap', or 'google_maps'."),
    ]
    for skey, sval, sdesc in campus_settings:
        if not db.query(SystemSetting).filter(SystemSetting.key == skey).first():
            db.add(SystemSetting(key=skey, value=sval, description=sdesc))
    db.flush()

    # Seed clearly labelled sample campus locations & paths if none exist yet
    if db.query(CampusLocation).count() == 0:
        sample_locs = [
            CampusLocation(name="Main Gate & Student Parking (Sample)", code="PARK-1", category="Parking", building_floor="Ground Level", x_pct=12, y_pct=84, is_accessible=True, has_ramp=True, description="Sample entry gate and two-wheeler/four-wheeler student parking bay.", is_sample=True),
            CampusLocation(name="Administrative Office (Sample)", code="ADMIN-G", category="Administrative Office", building_floor="Admin Wing - Ground Floor", x_pct=30, y_pct=68, is_accessible=True, has_elevator=True, has_ramp=True, description="Sample admissions, fee counter, and student records desk.", contact_info="admin.desk@edumate.edu", is_sample=True),
            CampusLocation(name="Principal Office (Sample)", code="PRIN-1", category="Principal Office", building_floor="Admin Wing - 1st Floor", x_pct=32, y_pct=52, is_accessible=True, has_elevator=True, has_ramp=True, description="Sample Principal & Dean chamber accessible via Admin elevator.", is_sample=True),
            CampusLocation(name="Academic Block A (Sample)", code="ACAD-A", category="Academic Block", building_floor="Block A - Ground to 3rd Floor", x_pct=52, y_pct=58, is_accessible=True, has_elevator=True, has_ramp=True, description="Sample main engineering & sciences lecture complex.", is_sample=True),
            CampusLocation(name="Smart Classroom A-204 (Sample)", code="CLS-204", category="Classroom", building_floor="Block A - 2nd Floor", x_pct=58, y_pct=42, is_accessible=True, has_elevator=True, has_ramp=True, description="Sample lecture hall with smart projector and ramp/lift access.", is_sample=True),
            CampusLocation(name="Computing & AI Laboratory (Sample)", code="LAB-CS1", category="Laboratory", building_floor="Block A - 1st Floor", x_pct=68, y_pct=56, is_accessible=True, has_elevator=True, has_ramp=True, description="Sample computing systems and networking lab.", is_sample=True),
            CampusLocation(name="Central Library (Sample)", code="LIB-1", category="Library", building_floor="Knowledge Center - Ground & 1st", x_pct=48, y_pct=26, is_accessible=True, has_elevator=True, has_ramp=True, description="Sample reading halls, book lending desk, and digital archive.", is_sample=True),
            CampusLocation(name="Examination Cell & Dept Offices (Sample)", code="DEPT-EX", category="Department", building_floor="Academic Annex - 1st Floor", x_pct=70, y_pct=32, is_accessible=True, has_elevator=True, has_ramp=True, description="Sample Examination Cell, Academic Dept, and IT Helpdesk offices.", is_sample=True),
            CampusLocation(name="Campus Canteen (Sample)", code="CANT-1", category="Canteen", building_floor="Student Plaza", x_pct=24, y_pct=34, is_accessible=True, has_ramp=True, description="Sample student dining hall and refreshment court.", is_sample=True),
            CampusLocation(name="Main Auditorium (Sample)", code="AUD-1", category="Auditorium", building_floor="East Wing", x_pct=82, y_pct=46, is_accessible=True, has_ramp=True, description="Sample seminar and convocation auditorium.", is_sample=True),
            CampusLocation(name="Student Hostel Complex (Sample)", code="HOST-1", category="Hostel", building_floor="North Campus", x_pct=80, y_pct=18, is_accessible=True, has_ramp=True, description="Sample residential blocks and hostel warden office.", is_sample=True),
            CampusLocation(name="Medical Aid & Emergency Center (Sample)", code="MED-1", category="Emergency Facility", building_floor="Near Main Gate", x_pct=18, y_pct=56, is_accessible=True, has_ramp=True, description="Sample first-aid clinic, ambulance bay, and campus security desk.", contact_info="Ext: 108", is_sample=True),
        ]
        db.add_all(sample_locs)
        db.flush()
        loc_by_code = {l.code: l for l in sample_locs}

        sample_paths = [
            ("PARK-1", "ADMIN-G", 85, True, "Step-free main boulevard walkway"),
            ("PARK-1", "MED-1", 65, True, "Direct emergency access lane with ramp"),
            ("MED-1", "ADMIN-G", 55, True, "Paved ramp path"),
            ("MED-1", "CANT-1", 90, True, "Shaded accessible footpath"),
            ("ADMIN-G", "PRIN-1", 35, True, "Admin wing elevator & accessible corridor"),
            ("ADMIN-G", "ACAD-A", 95, True, "Covered accessible ramp bridge"),
            ("ADMIN-G", "CANT-1", 105, True, "Central plaza paved walkway"),
            ("ACAD-A", "CLS-204", 45, True, "Block A elevator to 2nd floor"),
            ("ACAD-A", "LAB-CS1", 50, True, "Block A accessible corridor"),
            ("ACAD-A", "LIB-1", 90, True, "Library garden accessible ramp"),
            ("LAB-CS1", "AUD-1", 75, True, "East courtyard step-free path"),
            ("LAB-CS1", "DEPT-EX", 80, False, "Staircase shortcut (not wheelchair accessible)"),
            ("CLS-204", "LIB-1", 70, True, "Upper skywalk with lift access"),
            ("CLS-204", "DEPT-EX", 60, False, "Annex steps shortcut (stairs only)"),
            ("LIB-1", "CANT-1", 95, True, "North plaza accessible lane"),
            ("LIB-1", "DEPT-EX", 95, True, "Covered accessible corridor via Annex lift"),
            ("DEPT-EX", "AUD-1", 85, True, "East wing ramp walkway"),
            ("DEPT-EX", "HOST-1", 115, True, "North hostel paved path"),
            ("LIB-1", "HOST-1", 125, True, "North campus main accessible road"),
        ]
        for c1, c2, dist_m, acc, note in sample_paths:
            db.add(
                CampusPath(
                    from_location_id=loc_by_code[c1].id,
                    to_location_id=loc_by_code[c2].id,
                    distance_meters=dist_m,
                    is_accessible=acc,
                    path_note=note,
                    is_sample=True,
                )
            )
        db.flush()

    if db.query(User).count() > 0:
        db.commit()
        return

    # Demo accounts (clearly identified for presentation)
    student1 = User(
        full_name="Aarav Sharma",
        email="student@edumate.edu",
        password_hash=hash_password("Student@123"),
        role="student",
        preferred_language="en",
    )
    student2 = User(
        full_name="Divya Reddy",
        email="divya@edumate.edu",
        password_hash=hash_password("Student@123"),
        role="student",
        preferred_language="te",
    )
    staff_exam = User(
        full_name="Dr. Meera Nair",
        email="staff.exam@edumate.edu",
        password_hash=hash_password("Staff@123"),
        role="staff",
        preferred_language="en",
    )
    staff_acad = User(
        full_name="Prof. Rajesh Kumar",
        email="staff.academics@edumate.edu",
        password_hash=hash_password("Staff@123"),
        role="staff",
        preferred_language="en",
    )
    staff_it = User(
        full_name="Vikram Patel",
        email="staff.it@edumate.edu",
        password_hash=hash_password("Staff@123"),
        role="staff",
        preferred_language="en",
    )
    admin_user = User(
        full_name="Ananya Verma",
        email="admin@edumate.edu",
        password_hash=hash_password("Admin@123"),
        role="admin",
        preferred_language="en",
    )
    db.add_all([student1, student2, staff_exam, staff_acad, staff_it, admin_user])
    db.flush()

    db.add_all([
        StudentProfile(user_id=student1.id, roll_number="23CS1042", program="B.Tech CSE", semester=6, hostel_resident=True, phone="+91-9876501001"),
        StudentProfile(user_id=student2.id, roll_number="23EC1018", program="B.Tech ECE", semester=6, hostel_resident=False, phone="+91-9876501002"),
        StaffProfile(user_id=staff_exam.id, employee_id="EMP-EXAM-01", department_id=dept_map["Examination Cell"].id, designation="Controller Assistant", specialization="Exam Fees & Hall Tickets"),
        StaffProfile(user_id=staff_acad.id, employee_id="EMP-ACAD-02", department_id=dept_map["Academic Department"].id, designation="Academic Coordinator", specialization="Attendance & Timetables"),
        StaffProfile(user_id=staff_it.id, employee_id="EMP-IT-03", department_id=dept_map["IT Helpdesk"].id, designation="Systems Administrator", specialization="ERP & Campus Wi-Fi"),
    ])
    db.flush()

    now = datetime.now(timezone.utc)
    demo_tickets = [
        {
            "ticket_id": "EDU-2026-0001",
            "student": student1,
            "title": "Examination fee paid but status not updated",
            "description": "I paid my examination fee via UPI yesterday, but the payment is not showing on the exam portal.",
            "lang": "en",
            "category": "Examination and Results",
            "priority": "High",
            "status": "Assigned",
            "dept": dept_map["Examination Cell"],
            "staff": staff_exam,
            "sentiment": "Concerned",
            "urgency": 0.84,
            "created_at": now - timedelta(hours=5),
            "sla_at": now + timedelta(hours=7),
            "resolved_at": None,
            "channel": "web",
        },
        {
            "ticket_id": "EDU-2026-0002",
            "student": student1,
            "title": "Lab attendance not updated in ERP",
            "description": "My attendance is not updated for Computer Networks lab held on Monday.",
            "lang": "en",
            "category": "Attendance",
            "priority": "Medium",
            "status": "In Progress",
            "dept": dept_map["Academic Department"],
            "staff": staff_acad,
            "sentiment": "Neutral",
            "urgency": 0.52,
            "created_at": now - timedelta(hours=20),
            "sla_at": now + timedelta(hours=16),
            "resolved_at": None,
            "channel": "voice",
        },
        {
            "ticket_id": "EDU-2026-0003",
            "student": student1,
            "title": "Campus Wi-Fi disconnecting in Block C",
            "description": "Campus Wi-Fi disconnects every five minutes in Block C study hall and LMS portal times out.",
            "lang": "en",
            "category": "Technical Support",
            "priority": "Medium",
            "status": "Resolved",
            "dept": dept_map["IT Helpdesk"],
            "staff": staff_it,
            "sentiment": "Neutral",
            "urgency": 0.48,
            "created_at": now - timedelta(days=3),
            "sla_at": now - timedelta(days=2),
            "resolved_at": now - timedelta(days=2, hours=4),
            "channel": "web",
        },
        {
            "ticket_id": "EDU-2026-0004",
            "student": student2,
            "title": "నా అటెండెన్స్ అప్డేట్ కాలేదు",
            "description": "నా అటెండెన్స్ అప్డేట్ కాలేదు.",
            "lang": "te",
            "desc_en": "My attendance is not updated.",
            "category": "Attendance",
            "priority": "Medium",
            "status": "Assigned",
            "dept": dept_map["Academic Department"],
            "staff": staff_acad,
            "sentiment": "Neutral",
            "urgency": 0.51,
            "created_at": now - timedelta(hours=10),
            "sla_at": now + timedelta(hours=26),
            "resolved_at": None,
            "channel": "voice",
        },
        {
            "ticket_id": "EDU-2026-0005",
            "student": student2,
            "title": "Revaluation marks pending past deadline",
            "description": "My supplementary revaluation marks are still not published and placement verification is tomorrow!",
            "lang": "en",
            "category": "Examination and Results",
            "priority": "High",
            "status": "Escalated",
            "dept": dept_map["Examination Cell"],
            "staff": staff_exam,
            "sentiment": "Frustrated",
            "urgency": 0.89,
            "created_at": now - timedelta(days=2),
            "sla_at": now - timedelta(hours=18),
            "resolved_at": None,
            "channel": "web",
        },
        {
            "ticket_id": "EDU-2026-0006",
            "student": student1,
            "title": "ERP password reset link resolved",
            "description": "Unable to receive password reset email on college portal.",
            "lang": "en",
            "category": "Technical Support",
            "priority": "Low",
            "status": "Resolved",
            "dept": dept_map["IT Helpdesk"],
            "staff": staff_it,
            "sentiment": "Neutral",
            "urgency": 0.35,
            "created_at": now - timedelta(days=5),
            "sla_at": now - timedelta(days=3),
            "resolved_at": now - timedelta(days=4),
            "channel": "web",
        },
    ]

    for item in demo_tickets:
        c = Complaint(
            ticket_id=item["ticket_id"],
            student_id=item["student"].id,
            title=item["title"],
            description=item["description"],
            original_language=item["lang"],
            translated_description_en=item.get("desc_en", item["description"]),
            category=item["category"],
            priority=item["priority"],
            status=item["status"],
            department_id=item["dept"].id,
            submission_channel=item["channel"],
            sentiment=item["sentiment"],
            urgency_score=item["urgency"],
            is_flagged_human_review=(item["sentiment"] in ("Frustrated", "Distressed")),
            expected_resolution_at=item["sla_at"],
            sla_deadline_at=item["sla_at"],
            resolved_at=item["resolved_at"],
            created_at=item["created_at"],
            updated_at=item["created_at"],
        )
        db.add(c)
        db.flush()

        db.add(
            Assignment(
                complaint_id=c.id,
                department_id=item["dept"].id,
                staff_id=item["staff"].id,
                assignment_group=item["dept"].assignment_group,
                assigned_by="AI_TRIAGE",
                accepted_by_staff=(item["status"] in ("In Progress", "Resolved")),
                notes=f"Auto-routed to {item['dept'].name}.",
                assigned_at=item["created_at"],
            )
        )
        db.add(
            AIClassificationRecord(
                complaint_id=c.id,
                model_used="EduMate-TFIDF-LogReg-v1",
                predicted_category=item["category"],
                predicted_priority=item["priority"],
                predicted_department=item["dept"].name,
                confidence_score=0.93,
                sentiment=item["sentiment"],
                urgency_level="High" if item["priority"] == "High" else item["priority"],
                urgency_score=item["urgency"],
                classification_time_ms=4.2,
                explanation=f"Classified as {item['category']} and routed to {item['dept'].name}.",
                verified_accurate=True,
                created_at=item["created_at"],
            )
        )
        db.add(
            ComplaintStatusHistory(
                complaint_id=c.id,
                old_status=None,
                new_status="Submitted",
                changed_by_user_id=item["student"].id,
                note="Submitted via EduMate portal.",
                created_at=item["created_at"],
            )
        )
        db.add(
            ComplaintStatusHistory(
                complaint_id=c.id,
                old_status="Submitted",
                new_status=item["status"],
                changed_by_user_id=item["staff"].id,
                note=f"Current workflow stage: {item['status']}.",
                created_at=item["created_at"] + timedelta(minutes=15),
            )
        )

        if item["status"] == "Escalated":
            db.add(
                EscalationRecord(
                    complaint_id=c.id,
                    from_department_id=item["dept"].id,
                    escalated_by="AUTO_SLA_MONITOR",
                    reason="SLA resolution window exceeded (18 hours overdue).",
                    escalation_level=1,
                    is_auto_escalated=True,
                    escalated_at=now - timedelta(hours=12),
                )
            )
        if item["ticket_id"] == "EDU-2026-0003":
            db.add(
                Feedback(
                    complaint_id=c.id,
                    student_id=item["student"].id,
                    department_id=item["dept"].id,
                    rating=5,
                    department_rating=5,
                    resolution_satisfied=True,
                    comment="IT Helpdesk fixed the Block C access point quickly.",
                    created_at=now - timedelta(days=2),
                )
            )

    db.add_all([
        Notification(
            user_id=student1.id,
            title="Complaint Assigned: EDU-2026-0001",
            message="Your examination fee issue has been routed with High priority to Examination Cell.",
            notification_type="success",
        ),
        Notification(
            user_id=student1.id,
            title="Complaint Resolved: EDU-2026-0003",
            message="IT Helpdesk resolved your Block C Wi-Fi ticket. Share your feedback!",
            notification_type="info",
        ),
        Notification(
            user_id=staff_exam.id,
            title="HIGH PRIORITY Ticket Assigned: EDU-2026-0001",
            message="Student reported exam fee payment not showing on portal.",
            notification_type="urgent",
        ),
    ])
    db.commit()
