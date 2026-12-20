/* =========================================================
   Multilingual Translations: English, Urdu (اردو), Roman Urdu
   ========================================================= */
"use strict";

window.I18N = {
  en: {
    dir: "ltr",
    brand_sub: "AI Report Matcher",
    nav_dashboard: "Dashboard",
    nav_submit: "Submit Report",
    nav_my_reports: "My Complaints",
    nav_matches: "Find Matches",
    nav_reports: "All Reports",
    nav_notifications: "Notifications",
    nav_review: "Review Cases",
    nav_performance: "AI Performance",
    nav_model: "LR Model Lab",
    nav_areas: "Area Search",
    nav_settings: "Settings",
    model_title: "Logistic Regression Model Lab",
    model_lede: "Inspect, simulate, and retrain our permitted Logistic Regression ML model. Every weight, logit, probability, and test metric is fully transparent.",
    areas_title: "Area Search Explorer (A* & BFS)",
    areas_lede: "Explore the Islamabad / Rawalpindi area graph with permitted search algorithms: A* Search (shortest km) and Breadth-First Search (fewest hops & expanding rings).",
    safety_badge: "Leads Only · Human Verified",
    safety_foot: "No facial recognition or biometrics. Synthetic demonstration dataset.",
    topbar_badge: "AI LEADS ONLY · NOT IDENTITY CONFIRMATION",
    safety_banner: "AI-generated matches are strictly potential leads for authorized human verification — never confirmation of a missing person's identity. Contact details remain masked until approved by an authorized reviewer.",

    hero_title: "AI Lost Person & Missing Item Matcher",
    hero_desc: "Describe a lost person or item in plain English, Urdu, or Roman Urdu. Our hybrid AI ranks potential matches with clear explanations and conflict warnings for authorized human verification.",
    hero_quick_label: "Quick AI Lead Search (Try any description)",
    hero_quick_placeholder: "e.g. Dark blue hoodie and kala bag lost near F-7...",
    hero_quick_btn: "Find AI Leads",
    hero_submit_btn: "Submit a Report",
    hero_match_btn: "Open AI Matcher",

    stat_missing_persons: "Missing Persons",
    stat_found_persons: "Found Persons",
    stat_lost_items: "Lost Items",
    stat_found_items: "Found Items",
    stat_potential_matches: "Potential Matches",
    stat_resolved_cases: "Resolved Cases",

    submit_title: "Submit a Report",
    submit_lede: "Choose one of the four simple forms below. No technical knowledge needed — write in English, Urdu, or Roman Urdu.",
    type_missing_person: "Missing Person",
    type_missing_person_sub: "Report someone who is missing",
    type_found_person: "Found Person",
    type_found_person_sub: "Report someone found safe",
    type_lost_item: "Lost Item",
    type_lost_item_sub: "Report a misplaced item",
    type_found_item: "Found Item",
    type_found_item_sub: "Report an item you found",

    matches_title: "Find Matches — AI Lead Ranking",
    matches_lede: "Central AI matching workspace. Inspect similarity scores, matching details, conflicting information, and location distance. Every match is a lead only.",

    reports_title: "All Reports & Status Tracking",
    reports_lede: "Search across all reports by keyword, location, colour, type, or case status. Personal contact details stay masked.",

    notif_title: "Notifications & Match Alerts",
    notif_lede: "Real-time alerts when potential AI matches are detected or when a reviewer updates a case.",

    review_title: "Authorized Reviewer Dashboard",
    review_lede: "Verify AI-generated leads responsibly. Approve a lead to unlock contact info, reject false positives, or request additional information.",

    perf_title: "AI Performance & Evaluation",
    perf_lede: "Benchmark comparison of raw text baselines versus our 4-signal hybrid AI system across Precision, Recall, F1-score, Hit@k, and MRR.",

    settings_title: "Settings, Privacy & Access Roles",
    settings_lede: "Manage your account role, privacy protection controls, language defaults, and AI matching preferences.",
  },

  ur: {
    dir: "rtl",
    brand_sub: "AI رپورٹ میچر",
    nav_dashboard: "ڈیش بورڈ",
    nav_submit: "رپورٹ درج کریں",
    nav_my_reports: "میری شکایات",
    nav_matches: "مماثلت تلاش کریں",
    nav_reports: "تمام رپورٹس",
    nav_notifications: "اطلاعات",
    nav_review: "کیسز کا جائزہ",
    nav_performance: "AI کارکردگی",
    nav_model: "لاجسٹک ماڈل لیب",
    nav_areas: "علاقہ تلاش (A*/BFS)",
    nav_settings: "ترتیبات",
    model_title: "لاجسٹک ریگریشن ماڈل لیب",
    model_lede: "لاجسٹک ریگریشن ML ماڈل کے اوزان، ممکنہ میچ امکان (probability)، ROC منحنی اور دوبارہ تربیت کی جانچ کریں۔",
    areas_title: "علاقائی گراف تلاش (A* اور BFS)",
    areas_lede: "اسلام آباد اور راولپنڈی کے علاقوں کے درمیان کم ترین فاصلہ (A*) اور قریب ترین دائرے (BFS) تلاش کریں۔",
    safety_badge: "صرف ممکنہ اشارے · انسانی تصدیق لازمی",
    safety_foot: "چہرے کی شناخت یا بائیومیٹرکس شامل نہیں۔ صرف تعلیمی و مظاہراتی ڈیٹا۔",
    topbar_badge: "صرف AI اشارے · شناخت کی حتمی تصدیق نہیں",
    safety_banner: "AI سے حاصل شدہ نتائج صرف مجاز انسانی تصدیق کے لیے ممکنہ اشارے ہیں، گمشدہ فرد کی شناخت کی حتمی تصدیق نہیں۔ رابطے کی معلومات صرف مجاز ریویوئر کی منظوری کے بعد ظاہر ہوتی ہیں۔",

    hero_title: "AI گمشدہ افراد اور اشیاء رپورٹ میچر",
    hero_desc: "انگریزی، اردو یا رومن اردو میں تفصیل لکھیں۔ ہمارا ہائبرڈ AI واضح وجوہات اور تضادات کی نشاندہی کے ساتھ ممکنہ مماثلت پیش کرتا ہے۔",
    hero_quick_label: "فوری AI تلاش (کسی بھی زبان میں تفصیل لکھیں)",
    hero_quick_placeholder: "مثال: ایف-7 کے قریب نیلی جیکٹ اور کالا بیگ گم ہو گیا...",
    hero_quick_btn: "ممکنہ میچ دیکھیں",
    hero_submit_btn: "نئی رپورٹ جمع کریں",
    hero_match_btn: "AI میچر کھولیں",

    stat_missing_persons: "گمشدہ افراد",
    stat_found_persons: "ملنے والے افراد",
    stat_lost_items: "گمشدہ اشیاء",
    stat_found_items: "ملنے والی اشیاء",
    stat_potential_matches: "ممکنہ مماثلت",
    stat_resolved_cases: "حل شدہ کیسز",

    submit_title: "نئی رپورٹ درج کریں",
    submit_lede: "نیچے دیے گئے چار آسان فارمز میں سے انتخاب کریں۔ عام صارفین کے لیے سادہ اور آسان عمل۔",
    type_missing_person: "گمشدہ فرد",
    type_missing_person_sub: "کسی لاپتہ شخص کی اطلاع دیں",
    type_found_person: "ملنے والا فرد",
    type_found_person_sub: "ملنے والے شخص کی اطلاع دیں",
    type_lost_item: "گمشدہ چیز",
    type_lost_item_sub: "اپنی کھوئی ہوئی چیز کی اطلاع دیں",
    type_found_item: "ملنے والی چیز",
    type_found_item_sub: "ملنے والی چیز کی اطلاع دیں",

    matches_title: "مماثلت تلاش کریں — AI لیڈ رینکنگ",
    matches_lede: "مرکزی AI میچنگ صفحہ۔ مماثلت کا اسکور، ملتی جلتی تفصیلات، متضاد معلومات اور فاصلے کا جائزہ لیں۔",

    reports_title: "تمام رپورٹس اور اسٹیٹس ٹریکنگ",
    reports_lede: "تمام رپورٹس کو لفظ، علاقے، رنگ، قسم یا کیس کی صورتحال کے مطابق تلاش کریں۔ ذاتی رابطہ نمبر محفوظ رہتے ہیں۔",

    notif_title: "اطلاعات اور میچ الرٹس",
    notif_lede: "جب بھی AI کو ممکنہ مماثلت ملے یا ریویوئر کوئی فیصلہ کرے تو فوری اطلاع حاصل کریں۔",

    review_title: "مجاز ریویوئر ڈیش بورڈ",
    review_lede: "AI کی تجویز کردہ لیڈز کی انسانی تصدیق کریں: منظور کریں، مسترد کریں، یا مزید معلومات طلب کریں۔",

    perf_title: "AI کارکردگی اور جانچ",
    perf_lede: "پریسیژن، ریکال، F1 اسکور، Hit@k اور MRR چارٹس کے ذریعے AI ماڈل کی کارکردگی کا موازنہ۔",

    settings_title: "ترتیبات، رازداری اور صارف کے کردار",
    settings_lede: "اکاؤنٹ لاگ ان، پرائیویسی کنٹرولز، زبان اور AI میچنگ کی ترجیحات منظم کریں۔",
  },

  roman_ur: {
    dir: "ltr",
    brand_sub: "AI Report Matcher",
    nav_dashboard: "Dashboard",
    nav_submit: "Report Darj Karein",
    nav_my_reports: "Meri Shikayat",
    nav_matches: "Matches Talash Karein",
    nav_reports: "Tamam Reports",
    nav_notifications: "Notifications",
    nav_review: "Review Cases",
    nav_performance: "AI Karkardagi",
    nav_model: "LR Model Lab",
    nav_areas: "Area Search",
    nav_settings: "Settings",
    model_title: "Logistic Regression Model Lab",
    model_lede: "Logistic Regression ML model ke weights, probability simulator, ROC curve aur retraining controls dekhein.",
    areas_title: "Area Search Explorer (A* & BFS)",
    areas_lede: "Islamabad / Rawalpindi ke ilaqon mein A* Search (shortest km) aur BFS (fewest hops aur search rings) dekhein.",
    safety_badge: "Sirf Mumkina Leads · Insani Tasdeeq Zaroori",
    safety_foot: "Face recognition ya biometrics nahi. Sirf synthetic demo data.",
    topbar_badge: "SIRF AI LEADS · SHANAKHT KI TASDEEQ NAHI",
    safety_banner: "AI se milne wale matches sirf authorized human verification ke liye mumkina leads hain — kisi gumshuda shakhs ki shanakht ki tasdeeq nahi. Contact details sirf reviewer ki manzoori ke baad dikhayi jati hain.",

    hero_title: "AI Gumshuda Afrad aur Cheezon ka Report Matcher",
    hero_desc: "English, Urdu ya Roman Urdu mein tafseel likhein. Hamara hybrid AI similarity score, milte julte points aur farq (conflicts) wazeh tor par dikhata hai.",
    hero_quick_label: "Fauri AI Match Search (Kisi bhi zaban mein likhein)",
    hero_quick_placeholder: "Maslan: F-7 ke paas neeli hoodie aur kala bag kho gaya...",
    hero_quick_btn: "AI Leads Dekhein",
    hero_submit_btn: "Nayi Report Bhejein",
    hero_match_btn: "AI Matcher Kholein",

    stat_missing_persons: "Gumshuda Afrad",
    stat_found_persons: "Milne Wale Afrad",
    stat_lost_items: "Khoyi Hui Cheezein",
    stat_found_items: "Mili Hui Cheezein",
    stat_potential_matches: "Mumkina Matches",
    stat_resolved_cases: "Hal Shuda Cases",

    submit_title: "Nayi Report Darj Karein",
    submit_lede: "Neeche diye gaye 4 asaan forms mein se aik muntakhab karein. Aam sarifeen ke liye bilkul asaan.",
    type_missing_person: "Gumshuda Shakhs",
    type_missing_person_sub: "Laapata shakhs ki report darj karein",
    type_found_person: "Mila Hua Shakhs",
    type_found_person_sub: "Jo shakhs mila ho uski report karein",
    type_lost_item: "Khoyi Hui Cheez",
    type_lost_item_sub: "Apni gumshuda cheez ki report karein",
    type_found_item: "Mili Hui Cheez",
    type_found_item_sub: "Jo cheez mili ho uski report karein",

    matches_title: "Matches Talash Karein — AI Lead Ranking",
    matches_lede: "Markazi AI matching page. Similarity score, matching details, conflicting info aur faasla dekhein.",

    reports_title: "Tamam Reports aur Status Tracking",
    reports_lede: "Keyword, area, colour, type ya status ke mutabiq reports talash aur filter karein.",

    notif_title: "Notifications aur Match Alerts",
    notif_lede: "Jab naya AI match mile ya reviewer koi faisla kare to yahan alert dekhein.",

    review_title: "Authorized Reviewer Dashboard",
    review_lede: "AI leads ko verify karein: Approve, Reject ya mazeed maloomat talab karein aur review history dekhein.",

    perf_title: "AI Karkardagi aur Evaluation",
    perf_lede: "Precision, Recall, F1-score, Hit@k aur MRR charts ke zariye AI model ki performance dekhein.",

    settings_title: "Settings, Privacy aur User Roles",
    settings_lede: "Login role, privacy controls, zaban aur AI matching weights set karein.",
  },
};

window.t = function (key) {
  const lang = localStorage.getItem("lq-lang") || "en";
  return (window.I18N[lang] && window.I18N[lang][key]) || window.I18N.en[key] || key;
};
