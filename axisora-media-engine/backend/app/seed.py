"""Idempotent database seed for Axisora Forge Autonomous AI Media Engine."""
import logging

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.content import (
    Background,
    Character,
    ContentCategory,
    PronunciationEntry,
    ResearchSource,
    Series,
    VoiceProfile,
)
from app.models.operations import BudgetLimit, SystemSetting
from app.models.user import Role, User

logger = logging.getLogger(__name__)


def seed_database(db: Session) -> None:
    # 1. Roles
    roles_data = [
        ("admin", "Full platform administrator", ["*"]),
        ("editor", "Manage research, scripts, characters, and video approvals", ["research", "content", "videos", "analytics"]),
        ("viewer", "Read-only dashboard and analytics access", ["read"]),
    ]
    roles: dict[str, Role] = {}
    for name, desc, perms in roles_data:
        r = db.query(Role).filter(Role.name == name).first()
        if not r:
            r = Role(name=name, description=desc, permissions=perms)
            db.add(r)
            db.flush()
        roles[name] = r

    # 2. Initial Admin User
    if db.query(User).count() == 0:
        admin = User(
            email=settings.SEED_ADMIN_EMAIL.lower(),
            full_name=settings.SEED_ADMIN_NAME,
            password_hash=hash_password(settings.SEED_ADMIN_PASSWORD),
            role_id=roles["admin"].id,
            is_active=True,
        )
        db.add(admin)
        db.flush()

    # 3. Voice Profiles (Indian English & Telugu neural + offline fallback)
    voices_data = [
        ("in-en-prabhat", "Prabhat — Indian English (Narrator / Senior)", "edge_tts", "en-IN-PrabhatNeural", "en-IN", "male", "+4%", "+0Hz", "Calm, warm, crisp Indian English mentor voice."),
        ("in-en-neerja", "Neerja — Indian English (Energetic / Explainer)", "edge_tts", "en-IN-NeerjaNeural", "en-IN", "female", "+6%", "+2Hz", "Bright, curious explainer and comedy timing."),
        ("in-te-mohan", "Mohan — Telugu / Teluglish Male", "edge_tts", "te-IN-MohanNeural", "te-IN", "male", "+3%", "-2Hz", "Natural conversational Telugu voice."),
        ("in-te-shruti", "Shruti — Telugu / Teluglish Female", "edge_tts", "te-IN-ShrutiNeural", "te-IN", "female", "+4%", "+0Hz", "Clear friendly Telugu voice for reels."),
        ("in-en-compiler", "Compiler Bot — Stern Comic", "edge_tts", "en-IN-PrabhatNeural", "en-IN", "male", "+8%", "-12Hz", "Deep dramatic voice for Angry Compiler & Production Server."),
        ("offline-espeak-in", "Offline Indian English (espeak-ng)", "espeak_ng", "en-in", "en-IN", "neutral", "+0%", "+0Hz", "Zero-network offline fallback synthesizer."),
    ]
    voices: dict[str, VoiceProfile] = {}
    for slug, name, prov, vid, lang, gender, rate, pitch, notes in voices_data:
        vp = db.query(VoiceProfile).filter(VoiceProfile.slug == slug).first()
        if not vp:
            vp = VoiceProfile(
                slug=slug, name=name, provider=prov, voice_id=vid,
                language=lang, gender=gender, speaking_rate=rate, pitch=pitch,
                style_notes=notes, consent_verified=True, is_active=True,
            )
            db.add(vp)
            db.flush()
        voices[slug] = vp

    # 4. Reusable Characters (consistent identity across episodes)
    chars_data = [
        ("junior-java-dev", "Junior Java Dev", "Optimistic fresher who believes 'It works on my machine!' is a deployment strategy.", "eager, funny, slightly panicked", {"theme": "teal", "prop": "coffee"}, "in-en-prabhat"),
        ("senior-dev", "Senior Developer", "Battle-hardened architect armed with logs, unit tests, and strong filter coffee.", "calm, witty, mentor", {"theme": "navy", "prop": "laptop"}, "in-en-prabhat"),
        ("angry-compiler", "Angry Compiler", "Personified red terminal monster who spots every missing semicolon and NullPointerException.", "dramatic, blunt, comedic anger", {"theme": "red", "label": "javac!"}, "in-en-compiler"),
        ("dba-hero", "DBA Guardian", "Protects production tables from duplicate rows, missing WHERE clauses, and midnight restores.", "protective, sarcastic, sharp", {"theme": "purple", "prop": "db"}, "in-en-prabhat"),
        ("git-conflict", "Git Merge Conflict", "Mischievous orange/cyan bot who appears right before Friday demos with <<<< HEAD.", "chaotic, cheeky", {"theme": "orange", "label": "<<<>>>"}, "in-en-compiler"),
        ("spring-boot-app", "Spring Boot Bot", "Friendly green mascot that refuses to start when one application.properties typo hides.", "quirky, literal", {"theme": "green", "label": "BOOT"}, "in-en-neerja"),
        ("production-server", "Production Server", "Tired rack tower sweating through traffic spikes and Friday 6 PM deployments.", "anxious, overworked, hilarious", {"theme": "slate", "label": "PROD"}, "in-en-compiler"),
        ("eng-student", "Engineering Student", "Final-year B.Tech student navigating exams, tutorials, resumes, and IT interviews.", "curious, relatable, determined", {"theme": "saffron", "prop": "notebook"}, "in-te-mohan"),
        ("interviewer", "Tech Interviewer", "Sharp, fair engineering interviewer who quickly spots memorized definitions.", "calm, observant, witty", {"theme": "charcoal", "prop": "notebook"}, "in-en-prabhat"),
        ("cloud-engineer", "Cloud Engineer", "Tracks Kubernetes pods, AWS bills, and mysterious latency spikes across regions.", "practical, alert, humorous", {"theme": "sky", "prop": "laptop"}, "in-en-neerja"),
    ]
    for slug, name, desc, personality, appearance, vslug in chars_data:
        if not db.query(Character).filter(Character.slug == slug).first():
            db.add(Character(
                slug=slug, name=name, description=desc, personality=personality,
                appearance=appearance,
                expressions=["neutral", "happy", "shocked", "angry", "thinking", "confused", "proud", "panic"],
                animation_presets=["zoom_in", "slide_up", "slide_left", "bounce_in", "shake", "fade_in"],
                voice_profile_id=voices[vslug].id,
            ))

    # 5. Reusable Backgrounds
    bgs_data = [
        ("dev-office", "Software Development Office", "Modern Indian IT office backdrop with glass reflections and dusk sky.", {"top": "#0F172A", "accent": "#FF6B2B"}),
        ("college-classroom", "College Classroom", "Engineering lecture room with slate chalkboard aesthetic.", {"top": "#12263A", "accent": "#F59E0B"}),
        ("developer-workstation", "Developer Workstation", "Dark multi-monitor coding setup with subtle cyan ambient glow.", {"top": "#0B0F1A", "accent": "#22D3EE"}),
        ("server-room", "Server Room", "High-stakes production rack aisle with blinking green/red status LEDs.", {"top": "#090D16", "accent": "#EF4444"}),
        ("interview-room", "Interview Room", "Clean HR/technical panel setting for career & placement stories.", {"top": "#111827", "accent": "#10B981"}),
        ("digital-tech", "Digital Tech Arena", "Abstract geometric grid with Axisora Forge orange & electric cyan energy.", {"top": "#0A0F1F", "accent": "#FF6B2B"}),
        ("prod-monitoring", "Production Monitoring Room", "High-tension alert wall with red/amber status dashboards and rack silhouettes.", {"top": "#0B0D18", "accent": "#EF4444"}),
        ("database-world", "Database Environment", "Glowing relational cylinder arena for SQL, locks, and DBA comedy.", {"top": "#0B1024", "accent": "#8B5CF6"}),
        ("cloud-env", "Cloud Environment", "Sky-blue distributed cluster backdrop for microservices & cloud explainers.", {"top": "#081C32", "accent": "#38BDF8"}),
    ]
    for slug, name, desc, pal in bgs_data:
        if not db.query(Background).filter(Background.slug == slug).first():
            db.add(Background(slug=slug, name=name, description=desc, theme_palette=pal, svg_style=slug))

    # 5b. Pronunciation dictionary defaults
    pron_data = [
        ("NullPointerException", "Null Pointer Exception", "నల్ పాయింటర్ ఎక్సెప్షన్", "Java runtime error"),
        ("Spring Boot", "Spring Boot", "స్ప్రింగ్ బూట్", "Java backend framework"),
        ("JSON", "Jay-son", "జేసన్", "Data interchange format"),
        ("JWT", "J W T", "జె డబ్ల్యు టి", "JSON Web Token"),
        ("SQL", "S Q L", "ఎస్ క్యూ ఎల్", "Structured Query Language"),
        ("UPI", "U P I", "యూ పి ఐ", "Unified Payments Interface"),
        ("Axisora", "Axe-ee-sora", "యాక్సిసోరా", "Brand pronunciation"),
    ]
    for term, pen, pte, notes in pron_data:
        if not db.query(PronunciationEntry).filter(PronunciationEntry.term == term).first():
            db.add(PronunciationEntry(term=term, phonetic_en=pen, phonetic_te=pte, notes=notes, is_active=True))

    # 6. Four Content Categories
    categories_data = [
        ("developer-comedy", "Developer Comedy", "Relatable IT office & coding comedy featuring original recurring characters.", "#FF6B2B", "laugh", 50, "telugu-english"),
        ("how-tech-works", "How Technology Works", "Visual engineering explainers with everyday Indian analogies.", "#22D3EE", "cpu", 60, "telugu-english"),
        ("technology-trends", "Technology Trends", "Current, source-backed AI, cloud, framework, and developer-tool updates.", "#8B5CF6", "trending-up", 55, "english"),
        ("career-placement", "Career & Placement", "Practical guidance for Indian engineering students, freshers, and junior devs.", "#10B981", "briefcase", 60, "telugu-english"),
    ]
    cats: dict[str, ContentCategory] = {}
    for slug, name, desc, color, icon, dur, lang in categories_data:
        c = db.query(ContentCategory).filter(ContentCategory.slug == slug).first()
        if not c:
            c = ContentCategory(slug=slug, name=name, description=desc, color_hex=color, icon=icon, default_duration_sec=dur, default_language=lang)
            db.add(c)
            db.flush()
        cats[slug] = c

    # 7. Series with tailored prompt templates
    series_data = [
        ("developer-comedy", "git-comedy", "Git Comedy", "Merge conflicts, force pushes, and Friday repo disasters.", "Write a snappy setup-escalation-punchline comedy skit featuring Junior Dev vs Git Merge Conflict.", "dev-office", ["junior-java-dev", "git-conflict", "senior-dev"], ["Developer vs Git merge conflict", "git push --force on main"]),
        ("developer-comedy", "java-comedy", "Java Comedy", "NullPointerException, boilerplate, and Angry Compiler battles.", "Turn a classic Java runtime or compile error into an expressive character argument with a real fix.", "developer-workstation", ["junior-java-dev", "angry-compiler"], ["NullPointerException as an angry character", "Checked exceptions panic"]),
        ("developer-comedy", "spring-boot-comedy", "Spring Boot Comedy", "Bean creation failures, port 8080 conflicts, and annotation magic.", "Dramatize Spring Boot refusing to start with a funny reveal of the tiny config mistake.", "server-room", ["spring-boot-app", "junior-java-dev", "senior-dev"], ["Spring Boot refusing to start", "Circular dependency drama"]),
        ("developer-comedy", "database-comedy", "Database Comedy", "Duplicate records, missing WHERE clauses, and angry DBAs.", "Write a tense-yet-funny dialogue between DBA Guardian and a Junior Dev touching production SQL.", "server-room", ["dba-hero", "junior-java-dev"], ["DELETE without WHERE", "Duplicate records battle"]),
        ("developer-comedy", "angular-comedy", "Angular Comedy", "RxJS unsubscribes, node_modules size, and CSS centering.", "Lighthearted frontend comedy relatable to Indian full-stack learners.", "developer-workstation", ["junior-java-dev", "senior-dev"], ["node_modules eating disk", "It works on my machine"]),
        ("developer-comedy", "dev-office-life", "IT Office Situations", "Standups, Friday 6 PM deployments, and junior vs senior moments.", "Authentic Indian IT office banter ending with a relatable laugh and practical takeaway.", "dev-office", ["junior-java-dev", "senior-dev", "production-server"], ["Production deployment on Friday evening", "Standup meeting drama"]),
        ("how-tech-works", "upi-payments", "Payment & UPI Architecture", "How instant payments, gateways, and settlement flows work.", "Break down the architecture with a kirana store / chai shop analogy and accurate flow steps.", "digital-tech", ["senior-dev", "eng-student"], ["UPI payment architecture", "Payment gateways"]),
        ("how-tech-works", "db-internals", "Database & Concurrency Internals", "Row locking, transactions, and preventing double booking.", "Use an IRCTC / movie seat booking analogy to explain locking and ACID cleanly.", "digital-tech", ["dba-hero", "senior-dev"], ["How seat booking prevents double booking", "Database row locking"]),
        ("how-tech-works", "web-backend-internals", "APIs, Auth & JVM Internals", "REST APIs, JWT/OAuth, microservices, JVM, and Git internals.", "Teach one core backend concept clearly with zero unnecessary jargon.", "developer-workstation", ["senior-dev", "junior-java-dev"], ["REST APIs", "Authentication vs authorization", "Java JVM"]),
        ("technology-trends", "verified-tech-news", "Verified Tech Trends", "Fact-checked AI, dev tools, cloud, and cybersecurity news.", "Present ONLY verified facts from the provided sources with clear engineering implications. Never hype rumours.", "digital-tech", ["senior-dev"], ["AI coding agents", "Cloud & cybersecurity developments"]),
        ("career-placement", "fresher-reality", "Fresher IT Job Reality", "Why graduates struggle & how real projects unlock interviews.", "Empathetic, honest, energizing advice for Indian B.Tech students.", "college-classroom", ["eng-student", "senior-dev"], ["Why engineering students struggle to get IT jobs", "Resume improvement"]),
        ("career-placement", "interview-prep", "Interview Mistakes & Prep", "Common Java, SQL, and system-design interview pitfalls.", "Contrast a common weak answer against a strong real-world engineering answer.", "interview-room", ["eng-student", "senior-dev"], ["Common Java interview mistakes", "Real-world project expectations"]),
    ]
    for cat_slug, slug, name, desc, tmpl, bg, chars, examples in series_data:
        if not db.query(Series).filter(Series.slug == slug).first():
            db.add(Series(
                category_id=cats[cat_slug].id,
                slug=slug, name=name, description=desc, prompt_template=tmpl,
                default_background_slug=bg, default_characters=chars, example_concepts=examples,
                default_duration_sec=cats[cat_slug].default_duration_sec,
                default_language=cats[cat_slug].default_language,
            ))

    # 8. Permitted, Free Public Research Sources (RSS/Atom/Public JSON APIs)
    sources_data = [
        ("Hacker News Top Stories", "hn_api", "https://hacker-news.firebaseio.com/v0/topstories.json", 0.85, "technology-trends"),
        ("Dev.to Top Tech Articles", "devto_api", "https://dev.to/api/articles?top=3&per_page=15", 0.72, "how-tech-works"),
        ("GitHub Trending (Java/TS/Python)", "github_api", "https://api.github.com/search/repositories?q=stars:>500+pushed:>2026-01-01&sort=stars&order=desc&per_page=10", 0.90, "technology-trends"),
        ("Spring Official Blog", "rss", "https://spring.io/blog.atom", 0.95, "how-tech-works"),
        ("InfoQ Software Architecture", "rss", "https://feed.infoq.com/", 0.88, "technology-trends"),
        ("Python Insider Blog", "rss", "https://feeds.feedburner.com/PythonInsider", 0.95, "technology-trends"),
        ("AWS News Blog", "rss", "https://aws.amazon.com/blogs/aws/feed/", 0.94, "technology-trends"),
        ("The GitHub Blog", "rss", "https://github.blog/feed/", 0.92, "developer-comedy"),
    ]
    for name, stype, url, cred, cat_slug in sources_data:
        if not db.query(ResearchSource).filter(ResearchSource.url == url).first():
            db.add(ResearchSource(name=name, source_type=stype, url=url, credibility_score=cred, category_slug=cat_slug, is_active=True))

    # 9. Budget Limits (₹1,000/month hard cap)
    limits_data = [
        ("global", settings.MONTHLY_BUDGET_INR, settings.DAILY_BUDGET_INR, settings.BUDGET_ALERT_THRESHOLD_PERCENT, True),
        ("openai", 400.0, 25.0, 80.0, True),
        ("azure", 300.0, 20.0, 80.0, True),
        ("elevenlabs", 300.0, 20.0, 80.0, True),
    ]
    for scope, mlim, dlim, alert, hard in limits_data:
        if not db.query(BudgetLimit).filter(BudgetLimit.scope == scope).first():
            db.add(BudgetLimit(scope=scope, monthly_limit_inr=mlim, daily_limit_inr=dlim, alert_threshold_pct=alert, hard_stop=hard))

    # 10. Default System Settings (Brand + Automation Schedule)
    defaults = [
        ("brand", {
            "name": "Axisora Forge",
            "tagline": "Learn. Build. Laugh. Grow.",
            "website": "https://axisoraforge.in",
            "social_handle": "@axisoraforge",
            "primary_color": "#FF6B2B",
            "secondary_color": "#22D3EE",
            "dark_bg": "#0A0F1F",
            "default_language": "telugu-english",
        }, "Axisora Forge visual & editorial brand identity"),
        ("automation_schedule", {
            "enabled": False,
            "videos_per_day": 1,
            "research_time_ist": "07:00",
            "generation_time_ist": "08:30",
            "render_time_ist": "10:00",
            "publish_time_ist": "18:30",
            "analytics_time_ist": "22:00",
            "active_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            "enabled_platforms": ["youtube", "instagram"],
            "default_format_preset": "reels_9x16",
            "auto_approve_qa_min_score": 85,
            "require_human_approval": True,
        }, "Daily autonomous media pipeline schedule (IST)"),
    ]
    for key, val, desc in defaults:
        if not db.query(SystemSetting).filter(SystemSetting.key == key).first():
            db.add(SystemSetting(key=key, value_json=val, is_secret=False, description=desc))

    db.commit()
    logger.info("Axisora Forge database seed completed.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    session = SessionLocal()
    try:
        seed_database(session)
    finally:
        session.close()
