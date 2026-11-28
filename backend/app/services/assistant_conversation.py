"""Small offline conversation and explanation layer for Slotify.

This is a bounded, hand-written FAQ and dialogue-state layer, not a generative
language model. It adds no model files, network calls, or inference runtime.
"""
from __future__ import annotations

import re


def _has(text: str, phrases: tuple[str, ...]) -> bool:
    for phrase in phrases:
        # Match Latin words as words: substring matching made "how" match
        # inside "show", so requests such as "Show free rooms" were treated
        # as explanation prompts instead of data queries.
        if any("\u0600" <= char <= "\u06ff" for char in phrase):
            if phrase in text:
                return True
        elif re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text):
            return True
    return False


ANSWERS = {
    "capabilities": {
        "ar": "أستطيع عرض بيانات القاعات والبرامج والأفواج والأساتذة والمقاييس، والإجابة عن أسئلة الجدولة. أستطيع أيضًا اقتراح إنشاء قاعة أو برنامج أو أستاذ أو قسم، وتعديل القاعات أو نقل حصة. أعرض التغيير أولًا، ولا أنفّذه حتى تؤكده. جرّب: «اعرض القاعات»، «اشرح قواعد الجدول»، أو «أضف قاعة B204». ما الذي تريد أن نبدأ به؟",
        "fr": "Je peux afficher les salles, programmes, groupes, enseignants et modules, expliquer la planification et répondre aux questions ciblées. Je peux aussi proposer la création d'une salle, d'un programme, d'un enseignant ou d'une section, modifier une salle ou déplacer une séance. Je montre toujours l'action avant de l'exécuter. Par quoi voulez-vous commencer ?",
        "en": "I can show rooms, programs, groups, teachers and modules, explain timetable planning, and answer focused questions. I can also propose creating a room, program, teacher or section, changing a room, or moving a session. I always show a change for confirmation first. What would you like to start with?",
    },
    "offline": {
        "ar": "نعم، يعمل هذا المساعد محليًا: يفهم الأوامر بقواعد وكلمات مفتاحية، ويقرأ بيانات Slotify من قاعدة البيانات المحلية. لا يرسل المحادثة إلى الإنترنت ولا يحتاج إلى نموذج لغوي أو بطاقة رسومية. لذلك يستطيع شرح وظائف Slotify والجدولة وتنفيذ الأوامر المحددة، لكنه لا يملك معرفة عامة مفتوحة مثل روبوت محادثة كبير.",
        "fr": "Oui. L'assistant traite les demandes localement avec des règles et des expressions, puis lit les données dans la base Slotify. Il n'envoie rien sur Internet et ne charge aucun modèle de langage ni GPU. Il peut expliquer Slotify et la planification et exécuter les commandes prises en charge, mais il n'a pas les connaissances générales d'un grand chatbot.",
        "en": "Yes. The assistant handles requests locally with rules and phrases, then reads Slotify's local database. It sends nothing online and loads no language model or GPU runtime. It can explain Slotify and scheduling and carry out supported commands, but it does not have the broad knowledge of a large chatbot.",
    },
    "constraints": {
        "ar": "قبل حفظ جدول، يتحقق Slotify من القيود الإلزامية: عدم تزامن أستاذ أو فوج أو قاعة في حصتين، ملاءمة نوع القاعة وسعتها وتجهيزاتها، واحترام أوقات العمل والعطلة. ثم يحاول تحسين التفضيلات مثل تقليل الفراغات والتنقل بين القاعات. إذا طلبت نقل حصة، أفحص الموعد وأقترح بدائل خالية من التعارض.",
        "fr": "Avant d'enregistrer un emploi du temps, Slotify vérifie les contraintes obligatoires : pas de double affectation d'un enseignant, d'un groupe ou d'une salle, capacité et équipement adaptés, horaires autorisés et jour férié. Il améliore ensuite les préférences, comme la réduction des trous et des changements de salle. Pour déplacer une séance, il vérifie le créneau et propose des options sans conflit.",
        "en": "Before saving a timetable, Slotify checks hard constraints: no teacher, group or room can be assigned twice at once; room capacity and equipment must fit; working hours and holidays must be respected. It then improves preferences such as gaps and room changes. When you ask to move a session, it checks the slot and offers conflict-free alternatives.",
    },
    "optimization": {
        "ar": "يستخدم مولّد الجدول OR-Tools CP-SAT، وهو محلّل قيود محلي. يبحث عن توزيع يحقق القيود الإلزامية، ثم يقلّل كلفة التفضيلات. هذا مختلف عن نموذج لغوي: لا يولّد نصًا تخمينيًا ولا يحتاج اتصالًا. يمكنك طلب «اعرض التعارضات» لمعرفة نتيجة التحقق من الجدول الحالي.",
        "fr": "Le générateur utilise OR-Tools CP-SAT, un solveur de contraintes local. Il cherche une affectation qui respecte les règles obligatoires, puis réduit le coût des préférences. Ce n'est pas un modèle de langage : il ne génère pas de faits et ne nécessite pas Internet. Demandez « affiche les conflits » pour contrôler l'emploi du temps actif.",
        "en": "The timetable generator uses OR-Tools CP-SAT, a local constraint solver. It searches for an assignment that satisfies hard rules, then reduces the cost of preferences. This is not a language model: it does not invent facts and needs no Internet. Ask “show conflicts” to inspect the active timetable.",
    },
    "groups": {
        "ar": "الفوج يجمع الطلبة ضمن مستوى وبرنامج، والقسم يقسم الفوج إلى مجموعات أصغر عند الحاجة. يمكنك عرض الأفواج، إضافة قسم إلى فوج، أو توزيع الطلبة وفق السعة. بعد تغيير الأقسام أو التوزيع، راجع الجدول وأعد توليده إذا لزم الأمر.",
        "fr": "Un groupe rassemble les étudiants d'un niveau et d'un programme. Une section divise ce groupe en sous-groupes. Vous pouvez afficher les groupes, ajouter une section ou répartir les étudiants selon une capacité. Après une modification, vérifiez l'emploi du temps et régénérez-le si nécessaire.",
        "en": "A group contains students from a program and level. A section splits that group into smaller units. You can display groups, add a section, or distribute students according to capacity. After changing sections or distribution, review and regenerate the timetable if needed.",
    },
    "rooms": {
        "ar": "تُستخدم بيانات القاعة مثل النوع والسعة والتجهيزات لاختيار مكان مناسب للحصة. يمكنني عرض القاعات وإنشاء قاعة أو تعديل نوعها وسعتها أو حذفها إذا لم تكن مستخدمة في الجدول النشط. التعديل الذي قد يؤثر في الجدول يحتاج مراجعة قبل التأكيد.",
        "fr": "Le type, la capacité et l'équipement d'une salle servent à choisir un lieu adapté. Je peux afficher les salles, en créer une, modifier son type ou sa capacité, ou la supprimer si elle n'est pas utilisée dans l'emploi du temps actif. Toute modification est présentée avant confirmation.",
        "en": "A room's type, capacity and equipment help select a suitable location. I can display rooms, create one, change its type or capacity, or delete it if it is not used by the active timetable. Every change is shown before confirmation.",
    },
    "teachers": {
        "ar": "تعتمد إسنادات الأساتذة على التخصص والمستويات المصرّح بها والتوفر والعبء. أستطيع عرض قائمة الأساتذة أو اقتراح إضافة أستاذ. تعديل بيانات الأستاذ يتم حاليًا من صفحة «الأساتذة» حتى تبقى كل المؤهلات والقيود واضحة.",
        "fr": "L'affectation des enseignants dépend de leurs qualifications, niveaux autorisés, disponibilités et charges. Je peux afficher la liste ou proposer l'ajout d'un enseignant. La modification de sa fiche se fait pour l'instant dans la page « Enseignants », où ses qualifications et contraintes restent visibles.",
        "en": "Teacher assignments depend on qualifications, allowed levels, availability and workload. I can show the teacher list or propose adding a teacher. Editing a teacher's record is currently done on the Teachers page, where qualifications and constraints are visible.",
    },
}

DETAILS = {
    "capabilities": {
        "ar": "مثال عملي: اكتب «اعرض الأساتذة» للقراءة، أو «أضف قاعة B204 بسعة 40» لإنشاء معاينة. بعد ظهور المعاينة، اكتب «نعم» أو اضغط تأكيد. يمكنك إلغاء العملية بكتابة «لا».",
        "fr": "Exemple : « affiche les enseignants » pour consulter les données, ou « ajoute une salle B204 de capacité 40 » pour obtenir un aperçu. Ensuite, répondez « oui » ou cliquez sur Confirmer. « Non » annule l'action.",
        "en": "For example, ask “show teachers” to read the data, or “add room B204 capacity 40” to preview a change. Then reply “yes” or click Confirm. “No” cancels it.",
    },
    "offline": {
        "ar": "هذا الاختيار يقلل استهلاك الموارد ويجعل العمل متاحًا دون شبكة، لكنه يحد المعرفة إلى قواعد Slotify وبياناته. أرقام الذاكرة المنشورة تقيس المشروع كاملًا على بيانات تجريبية؛ ليست حدًا تقنيًا مفروضًا على كل جهاز.",
        "fr": "Ce choix réduit les ressources nécessaires et permet de travailler sans réseau, mais limite les réponses aux règles de Slotify et à ses données. Les chiffres mémoire publiés mesurent l'application complète sur un jeu synthétique ; ce n'est pas une limite imposée sur chaque machine.",
        "en": "This keeps resource use low and works without a network, while limiting answers to Slotify's rules and data. The published memory figures measure the full app on synthetic data; they are not a hard cap enforced on every device.",
    },
    "constraints": {
        "ar": "القيود الإلزامية لا تُضحّى بها لتحسين التفضيلات: إذا لم يوجد حل يحققها، يعرض النظام سببًا أو تشخيصًا بدل حفظ جدول مخالف. أما التفضيلات فتحسّن جودة الجدول متى أمكن، مثل تقليل الفجوات أو اختيار قاعة أقرب سعةً لعدد الطلبة.",
        "fr": "Les contraintes obligatoires ne sont pas sacrifiées pour améliorer les préférences : si aucune solution ne les respecte, le système explique le blocage au lieu d'enregistrer un planning invalide. Les préférences améliorent le résultat lorsque c'est possible, par exemple en réduisant les trous ou en rapprochant la capacité de la salle de l'effectif.",
        "en": "Hard constraints are never traded away to improve preferences. If no valid solution exists, the system explains the blockage instead of saving an invalid timetable. Soft preferences improve quality when possible, such as reducing gaps or matching room capacity to enrolment.",
    },
    "optimization": {
        "ar": "يعرض المشروع أيضًا تكلفة التفضيلات ونتيجة فاحص مستقل؛ تكلفة أقل تعني إزعاجات أقل وفق الأوزان المحددة. هذا لا يعني أن الجدول فريد أو الأفضل رياضيًا دائمًا، لأن مدة البحث محدودة وتتغير النتائج مع البيانات والمهلة.",
        "fr": "Le projet affiche aussi le coût des préférences et le résultat d'un vérificateur indépendant ; un coût plus faible signifie moins de gênes selon les poids configurés. Le planning n'est pas nécessairement unique ni toujours l'optimum mathématique : la recherche est limitée dans le temps et dépend des données.",
        "en": "The app also reports the preference cost and an independent validation result; a lower cost means fewer inconveniences under the configured weights. A timetable is not necessarily unique or always mathematically optimal because search time is limited and results depend on the data.",
    },
    "groups": {
        "ar": "تُبقي المحاضرات المشتركة على مستوى الفوج، بينما يمكن تخصيص الأعمال الموجهة أو التطبيقية للقسم بحسب إعدادات البرنامج. راجع سعة كل قسم وتوزيع الطلبة قبل توليد الجدول.",
        "fr": "Les cours magistraux communs restent au niveau du groupe, tandis que les TD/TP peuvent être propres à une section selon la configuration. Vérifiez la capacité et la répartition des étudiants avant de générer le planning.",
        "en": "Shared lectures stay at group level, while tutorials and labs can be specific to a section according to the program setup. Check section capacity and student distribution before generating the timetable.",
    },
    "rooms": {
        "ar": "إذا أردت تغيير قاعة، اذكر رمزها والقيمة الجديدة مثل «غيّر سعة القاعة B204 إلى 50». تظهر معاينة قبل التنفيذ. لا أستطيع حاليًا تعديل ملفات البرامج أو الأساتذة من المحادثة؛ استخدم صفحات الإدارة لذلك.",
        "fr": "Pour modifier une salle, donnez son code et la nouvelle valeur, par exemple « change la capacité de B204 à 50 ». Un aperçu précède l'exécution. La modification des fiches de programme et d'enseignant reste dans les pages de gestion.",
        "en": "To change a room, give its code and the new value, for example “change B204 capacity to 50”. You will see a preview first. Editing program and teacher records is still done on their management pages.",
    },
    "teachers": {
        "ar": "تساعد قائمة المؤهلات والمستويات المسموح بها في منع إسناد مادة لأستاذ غير مؤهل. يمكن للمساعد إظهار البيانات واقتراح الإضافة، لكنه لا يعدل تفاصيل الأستاذ بعد الإنشاء حاليًا.",
        "fr": "Les qualifications et niveaux autorisés évitent d'affecter un module à un enseignant non qualifié. L'assistant peut afficher les données et proposer un ajout, mais ne modifie pas encore une fiche après sa création.",
        "en": "Qualifications and allowed levels help prevent assigning a module to an unqualified teacher. The assistant can display data and propose an addition, but it cannot yet edit a teacher record after creation.",
    },
}


def respond(text: str, lang: str, state: dict) -> dict | None:
    """Answer supported discussion prompts and short follow-ups, or defer."""
    lang = lang if lang in ("ar", "fr", "en") else "fr"

    if _has(text, ("اشرح اكثر", "وضح اكثر", "المزيد", "تابع", "continue", "tell me more", "explain more",
                   "explique davantage", "plus de details", "en savoir plus")):
        topic = state.get("conversation_topic")
        if topic in ANSWERS:
            depth = state.get("conversation_depth", 0)
            state["conversation_depth"] = depth + 1
            return {
                "intent": "explain", "status": "answer", "topic": topic,
                "message": DETAILS[topic][lang] if depth == 0 else {
                    "ar": "ما الجانب الذي تريد مناقشته بالتحديد؟ يمكنني شرح القيود أو طريقة الاستخدام أو البيانات الحالية.",
                    "fr": "Quel aspect voulez-vous examiner ? Je peux expliquer les contraintes, l'utilisation ou les données actuelles.",
                    "en": "Which part would you like to discuss: constraints, usage, or current data?",
                }[lang],
            }

    topic = None
    explanation_prompt = _has(text, ("اشرح", "اشرحلي", "وضح", "كيف", "لماذا", "ما هو", "ما هي", "ما معنى", "ما دور",
                                    "ما المقصود", "حدثني", "ناقش", "نتحدث",
                                    "explain", "why", "how", "what is", "tell me about", "describe", "discuss",
                                    "talk about", "comment", "pourquoi", "explique", "parle-moi"))
    count_question = _has(text, ("كم عدد", "كم من", "how many", "combien de", "combien d"))
    if _has(text, ("ماذا تستطيع", "ماذا يمكنك", "ما الذي تستطيع", "كيف استعمل", "كيف استخدم", "what can you",
                   "what do you do", "help me", "que peux-tu", "que pouvez-vous", "comment utiliser", "aide-moi")):
        topic = "capabilities"
    elif _has(text, ("بدون انترنت", "دون انترنت", "اوفلاين", "offline", "internet", "انترنت", "الذكاء الاصطناعي",
                     "نموذج لغوي", "model", "hors ligne")):
        topic = "offline"
    elif (_has(text, ("قيود", "قواعد", "contraintes", "regles", "rules", "constraints"))
          or explanation_prompt and _has(text, ("تعارض", "conflit", "conflict", "collision"))):
        topic = "constraints"
    elif _has(text, ("كيف يعمل", "الخوارزمية", "التحسين", "cp-sat", "ortools", "optimizer", "optimisation", "optimization")):
        topic = "optimization"
    elif explanation_prompt and not count_question and _has(text, ("فوج", "افواج", "قسم", "اقسام", "section", "sections", "group", "groups", "groupe", "groupes")):
        topic = "groups"
    elif explanation_prompt and not count_question and _has(text, ("استاذ", "اساتذه", "enseignant", "professeur", "teacher", "teachers")):
        topic = "teachers"
    elif explanation_prompt and not count_question and _has(text, ("قاعه", "قاعات", "سعه", "salle", "salles", "room", "rooms", "capacity")):
        topic = "rooms"

    if topic:
        state["conversation_topic"] = topic
        state["conversation_depth"] = 0
        return {"intent": "explain", "status": "answer", "topic": topic, "message": ANSWERS[topic][lang]}

    return None
