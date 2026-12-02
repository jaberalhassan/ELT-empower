"""Rule-based taxonomy used by the auto-tagger.

IMPORTANT: this is a TRIAL framework drafted by the project team to make the
prototype work. The official professional-competency framework was not
available; replace COMPETENCIES with the approved one before any pilot.
"""

# strategy key -> (Arabic label, regex over English guide text, competency key)
STRATEGIES = {
    'warmup':   ('التمهيد والإحماء', r'warm[- ]?up|getting started|initial assessment', 'planning'),
    'chant':    ('الأناشيد والإيقاع', r'\bchant|\bsong\b|\bjingle|rhythm', 'engagement'),
    'phonics':  ('الصوتيات', r'phonic|\bsounds?\b|letter[s]? [a-z]\b|b\s*&\s*p', 'language'),
    'pairwork': ('العمل الثنائي', r'pair work|in pairs|with a partner', 'engagement'),
    'groupwork':('العمل الجماعي', r'group work|in groups|groups of', 'engagement'),
    'roleplay': ('لعب الأدوار', r'role[- ]?play|act (it )?out', 'engagement'),
    'game':     ('الألعاب التعليمية', r'\bgame\b|\bgames\b|play a', 'engagement'),
    'feedback': ('التصحيح والتغذية الراجعة', r'correct(ion|ing)?\b|mistake|error|feedback', 'assessment'),
    'mixed':    ('تنويع التعليم والفروق الفردية', r'mixed[- ]abilit|fast finisher|early finisher|weaker|stronger students|extension', 'differentiation'),
    'assess':   ('التقويم', r'assess|quiz|\btest\b|check (your )?progress|review', 'assessment'),
    'reflect':  ('التأمل الذاتي', r'self[- ]?reflect|reflect', 'reflection'),
    'project':  ('التعلم القائم على المشروع', r'\bproject\b', 'engagement'),
    'listen':   ('الاستماع', r'\blisten', 'language'),
    'read':     ('القراءة', r'\breading\b|read aloud|\bread\b', 'language'),
    'write':    ('الكتابة', r'\bwriting\b|\bwrite\b', 'language'),
    'vocab':    ('المفردات', r'vocabular|\bwords?\b|flashcard', 'language'),
    'sel':      ('التعلم الاجتماعي العاطفي', r'\bSEL\b|social and emotional|feelings', 'climate'),
}

# TRIAL competency framework (replace with the official one)
COMPETENCIES = {
    'planning':        'التخطيط للدرس وتنظيمه',
    'engagement':      'إشراك الطلبة وتنشيط التعلم',
    'language':        'تنمية المهارات اللغوية',
    'assessment':      'التقويم والتغذية الراجعة',
    'differentiation': 'مراعاة الفروق الفردية',
    'reflection':      'التأمل في الممارسة',
    'climate':         'البيئة الصفية الداعمة',
}

# Arabic query words -> English guide vocabulary (bridges AR questions to EN guides)
GLOSSARY = {
    'مفردات': 'vocabulary words flashcard', 'كلمات': 'words vocabulary',
    'صوتيات': 'phonics sounds', 'اصوات': 'phonics sounds', 'أصوات': 'phonics sounds', 'نطق': 'sounds pronunciation phonics',
    'نشيد': 'chant song', 'اناشيد': 'chant song', 'أناشيد': 'chant song', 'اغنية': 'song chant', 'ايقاع': 'rhythm chant',
    'تصحيح': 'correct mistakes feedback', 'اخطاء': 'mistakes error correct', 'أخطاء': 'mistakes error correct', 'خطأ': 'mistake error correct',
    'تغذية': 'feedback', 'راجعة': 'feedback',
    'ثنائي': 'pair work partner', 'ثنائية': 'pair work partner', 'زميل': 'partner pairs',
    'مجموعات': 'group work groups', 'جماعي': 'group work groups', 'تعاوني': 'group work groups',
    'ادوار': 'role play act', 'أدوار': 'role play act', 'تمثيل': 'role play act',
    'لعبة': 'game play', 'العاب': 'game games', 'ألعاب': 'game games',
    'تمهيد': 'warm up getting started', 'احماء': 'warm up', 'إحماء': 'warm up', 'بداية': 'warm up getting started',
    'تقويم': 'assessment quiz test review', 'اختبار': 'test quiz assessment', 'تقييم': 'assessment quiz',
    'فروق': 'mixed ability weaker stronger extension', 'متفاوتة': 'mixed ability weaker stronger', 'ضعاف': 'weaker students mixed ability', 'متفوقين': 'fast finisher stronger extension',
    'تأمل': 'reflection reflect', 'تامل': 'reflection reflect',
    'مشروع': 'project', 'مشاريع': 'project',
    'استماع': 'listening listen audio', 'قراءة': 'reading read', 'كتابة': 'writing write', 'محادثة': 'speaking conversation',
    'حروف': 'letters alphabet phonics', 'حرف': 'letter alphabet phonics', 'ابجدية': 'alphabet letters', 'أبجدية': 'alphabet letters',
    'مشاعر': 'feelings emotions', 'عاطفي': 'social emotional feelings',
    'تحفيز': 'motivate encourage praise', 'تشجيع': 'encourage praise motivate',
    'بطاقات': 'flashcards', 'قواعد': 'grammar', 'نحو': 'grammar',
    'تدريس': 'teach teaching students', 'طلاب': 'students', 'طلبة': 'students', 'معلم': 'teacher',
    'اصحح': 'correct mistakes feedback', 'نصحح': 'correct mistakes feedback', 'صحح': 'correct mistakes feedback',
    'اقيم': 'assessment quiz test', 'نقيم': 'assessment quiz test', 'قياس': 'assessment test', 'تقييم': 'assessment quiz',
    'الوان': 'colors colours flashcards', 'ألوان': 'colors colours flashcards', 'لون': 'colors flashcards',
    'تنويع': 'mixed ability extension', 'متباينة': 'mixed ability', 'مستويات': 'mixed ability weaker stronger',
    'نشاط': 'activity', 'انشطة': 'activity activities', 'أنشطة': 'activity activities', 'شفهي': 'speaking oral', 'تحدث': 'speaking conversation',
    'صف': 'class classroom', 'فصل': 'class classroom', 'كبير': 'big class large', 'هادئ': 'quiet class', 'صغير': 'small class',
    'واجب': 'homework', 'منزلي': 'homework', 'مراجعة': 'review revision',
}
