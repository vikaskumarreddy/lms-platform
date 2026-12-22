"""Idempotent seed script for Axisora Forge's 5 configurable daily content tracks
and 70 structured Day 1–14 episodes (matching CONTENT_CALENDAR_5_TRACKS.md).

Run locally or on AWS EC2 inside backend container:
    python -m scripts.seed_5_tracks
"""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.content import ContentCategory, Series, Topic
from app.models.operations import SystemSetting

TRACKS = [
    {
        "slug": "docker-visual",
        "category_slug": "how-tech-works",
        "name": "Docker Visual Mastery",
        "schedule_ist": "08:00",
        "visual_mode": "diagram_only",
        "language": "telugu-english",
        "duration_sec": 55,
        "background_slug": "cloud-env",
        "tone": "calm, visual, crystal-clear mentor narration",
        "characters": ["senior-dev"],
        "description": "Zero persons on screen — full-center animated container/layer/network diagrams with calm narration.",
        "prompt_template": (
            "[VISUAL_MODE:diagram_only] Explain ONE Docker concept per episode with ZERO persons on screen. "
            "Use clean arrow flow diagrams (A -> B -> C), layer stacks, and - wrong / + right comparisons. "
            "Single calm narrator (senior-dev). Keep every code/diagram line <= 34 chars. Never mix unrelated technologies."
        ),
        "episodes": [
            ("D01", "Why Docker? 'It Works on My Machine' Solved", "Laptop A (Java 17) vs Laptop B (Java 21) -> Container Box", "Package app + runtime + dependencies into one portable container."),
            ("D02", "Containers vs Virtual Machines (Visual Comparison)", "VM (App + Guest OS + Hypervisor) vs Container (App + Shared Kernel)", "Containers share the host OS kernel, booting in seconds with tiny RAM."),
            ("D03", "Docker Image vs Container (Class vs Object!)", "Blueprint Image -> 3 running Container boxes", "One immutable Image blueprint launches N isolated running Containers."),
            ("D04", "How a Dockerfile Actually Builds (Step by Step)", "FROM -> WORKDIR -> COPY -> RUN -> CMD", "Each Dockerfile instruction creates a cached read-only layer."),
            ("D05", "Docker Layer Caching (Why Builds Become 10x Faster)", "COPY pom.xml / package.json -> RUN install -> COPY src", "Copy dependency manifests before source code to reuse cached layers."),
            ("D06", "Port Mapping (-p 8080:8080) Explained Visually", "Host :8080 -> Port Bridge -> Container :8080", "Left number is host machine port; right number is container internal port."),
            ("D07", "Docker Volumes (Why Your DB Data Vanished!)", "Container Deleted -> Named Volume Disk Persists", "Containers are ephemeral; always mount database data to a Volume."),
            ("D08", "Bind Mounts vs Named Volumes", "Dev Live-Reload Folder vs Prod Managed Volume", "Use Bind Mounts for local hot-reload; use Named Volumes for databases."),
            ("D09", "Docker Bridge Network (Container-to-Container Talk)", "backend -> DNS mysql:3306 (not localhost!)", "Containers inside a Compose network resolve each other by service name."),
            ("D10", "Docker Compose: Run Frontend + Backend + DB Together", "docker-compose.yml -> Frontend + Backend + MySQL", "One YAML file starts, networks, and configures your entire stack."),
            ("D11", ".dockerignore (Stop Copying 500 MB node_modules)", "Context 600 MB -> .dockerignore -> Context 4 MB", "Exclude node_modules, .git, and secrets for faster safer builds."),
            ("D12", "Multi-Stage Builds (Shrink Image 1.2 GB to 180 MB)", "Stage 1 JDK Build -> Copy JAR -> Stage 2 JRE Run", "Ship only the compiled runtime artifact, never build compilers."),
            ("D13", "ENV Vars & Secrets in Docker (Never Bake Passwords)", "- Hardcoded key in image vs + --env-file .env", "Keep the same image across Dev, QA, and Prod using runtime env vars."),
            ("D14", "Debugging Containers (ps, logs, exec, inspect)", "Problem -> docker ps -> docker logs -> docker exec -it", "Always inspect container logs before deleting or restarting."),
        ],
    },
    {
        "slug": "java-basics",
        "category_slug": "how-tech-works",
        "name": "Java From Zero",
        "schedule_ist": "11:00",
        "visual_mode": "code_focus",
        "language": "telugu-english",
        "duration_sec": 55,
        "background_slug": "developer-workstation",
        "tone": "calm, clear, code-first Java mentor",
        "characters": ["senior-dev"],
        "description": "Zero persons on screen — large full-center syntax-highlighted Java code & memory flow visuals.",
        "prompt_template": (
            "[VISUAL_MODE:code_focus] Teach ONE Java basic concept per episode with ZERO persons on screen. "
            "Show crisp minimal compilable Java code lines, expected output, and memory flow diagrams. "
            "Single calm narrator (senior-dev). Keep every line <= 34 chars. Never mix unrelated frameworks."
        ),
        "episodes": [
            ("D01", "How Java Runs: Code to Bytecode to JVM", ".java -> javac -> .class -> JVM (Win/Mac/Linux)", "Java compiles to platform-independent bytecode executed by the JVM."),
            ("D02", "Your First Java Program (main Method Breakdown)", "public static void main(String[] args)", "JVM calls static main() directly without creating an object first."),
            ("D03", "Variables & Primitive Data Types (Box Visuals)", "int (4B), long (8B), double, boolean, char", "Pick the right primitive type to prevent overflow and wasted memory."),
            ("D04", "Stack vs Heap Memory in Java (Must-Know!)", "Stack (x=10, ref ptr) -> Heap (new User())", "Primitives and references live on Stack; objects live on the Heap."),
            ("D05", "if, else if & Modern switch Expressions", "Decision branch + Java 17 arrow switch", "Use arrow switch expressions to eliminate fall-through bugs."),
            ("D06", "Loops: for, while & Enhanced for-each", "Counter i=0..4 -> Condition -> Body", "Use for-each when reading elements; always guard loop exit conditions."),
            ("D07", "Arrays in Memory (Contiguous Index Boxes)", "[0][1][2][3] fixed slots + bounds check", "Java arrays are zero-indexed and fixed-length in contiguous memory."),
            ("D08", "Methods & The Call Stack (Step-by-Step)", "main() pushes add() -> returns -> pops", "Keep methods focused on one clear job to stay readable and testable."),
            ("D09", "Classes vs Objects (Blueprint vs House)", "class Car -> car1, car2 on Heap", "A class defines fields and behavior; new creates live heap objects."),
            ("D10", "Constructors & The this Keyword", "this.name = name resolves shadowing", "Constructors guarantee every object starts in a valid state."),
            ("D11", "Encapsulation (private Fields + Getters/Setters)", "Shield balance field from negative values", "Keep fields private and validate mutations inside methods."),
            ("D12", "Inheritance (extends & super)", "Animal -> Dog / Cat hierarchy", "Use inheritance strictly for genuine is-a relationships."),
            ("D13", "Polymorphism (Compile-Time vs Runtime)", "Payment p = new UpiPayment() dispatch", "Code to interfaces so implementations can swap cleanly."),
            ("D14", "String Pool vs StringBuilder (Performance Trap!)", "Immutable String copies vs mutable StringBuilder", "Always use StringBuilder instead of + concatenation inside loops."),
        ],
    },
    {
        "slug": "spring-boot-basics",
        "category_slug": "how-tech-works",
        "name": "Spring Boot Internals",
        "schedule_ist": "14:00",
        "visual_mode": "code_focus",
        "language": "telugu-english",
        "duration_sec": 55,
        "background_slug": "digital-tech",
        "tone": "calm, architectural, practical Spring Boot guide",
        "characters": ["senior-dev"],
        "description": "Zero persons on screen — crisp annotations, request lifecycle flows, and Spring Boot code visuals.",
        "prompt_template": (
            "[VISUAL_MODE:code_focus] Teach ONE Spring Boot concept per episode with ZERO persons on screen. "
            "Use clean @Annotation code snippets, HTTP request flows, and - wrong / + right patterns. "
            "Single calm narrator (senior-dev). Keep every line <= 34 chars. Stay strictly on Spring Boot."
        ),
        "episodes": [
            ("D01", "Why Spring Boot? Plain Java vs Spring Boot", "Manual server XML vs @SpringBootApplication", "Auto-configuration plus embedded Tomcat removes boilerplate setup."),
            ("D02", "Inside @SpringBootApplication (3 Annotations in 1)", "@Configuration + @EnableAutoConfiguration + @ComponentScan", "One annotation enables bean scanning and smart default wiring."),
            ("D03", "Spring Boot Request Lifecycle (Controller to DB)", "Client -> DispatcherServlet -> Controller -> Service -> Repo", "Separate web routing, business rules, and database queries cleanly."),
            ("D04", "@RestController vs @Controller", "HTML View name vs JSON via Jackson", "@RestController combines @Controller and @ResponseBody for APIs."),
            ("D05", "@PathVariable vs @RequestParam Explained", "/users/42?role=dev highlighted parts", "Use @PathVariable for resource identity and @RequestParam for filters."),
            ("D06", "IoC & Dependency Injection (Constructor vs Field)", "Spring container injects UserService", "Prefer constructor injection for immutability and easy unit tests."),
            ("D07", "Spring Beans & Scopes (singleton vs prototype)", "One shared bean across concurrent threads", "Never store per-user mutable state inside a singleton bean."),
            ("D08", "DTO vs Entity (Stop Returning Entities Directly!)", "DB Entity (passwordHash) -> Safe Response DTO", "Always return DTOs to prevent leaking internal columns and passwords."),
            ("D09", "Spring Data JPA: How findByEmail() Writes SQL", "findByEmail(e) -> SELECT * FROM users WHERE email=?", "Method-name derivation builds parameterized queries automatically."),
            ("D10", "application.yml & Spring Profiles (dev vs prod)", "application-dev.yml vs application-prod.yml", "Isolate local and production DB credentials using Spring profiles."),
            ("D11", "Global Exception Handling (@RestControllerAdvice)", "Thrown error -> clean JSON {status, error}", "Return structured JSON errors instead of raw stack traces."),
            ("D12", "Request Validation (@Valid, @NotBlank, @Email)", "Bad JSON blocked -> 400 Bad Request", "Validate payloads at the controller boundary before hitting services."),
            ("D13", "HTTP Status Codes Every Backend Dev Must Know", "200, 201, 400, 401, 403, 404, 409, 500", "Match each API outcome to the exact standard HTTP status code."),
            ("D14", "How Spring Security Filter Chain Protects APIs", "Request -> CORS -> JWT Filter -> Controller", "Security filters inspect and reject requests before your controller runs."),
        ],
    },
    {
        "slug": "mysql-basics",
        "category_slug": "how-tech-works",
        "name": "Database & MySQL Mastery",
        "schedule_ist": "17:00",
        "visual_mode": "diagram_only",
        "language": "telugu-english",
        "duration_sec": 55,
        "background_slug": "database-world",
        "tone": "calm, visual, SQL & internals mentor",
        "characters": ["senior-dev"],
        "description": "Zero persons on screen — table grids, Venn JOIN diagrams, B-Tree index visuals, and clean SQL.",
        "prompt_template": (
            "[VISUAL_MODE:diagram_only] Teach ONE Database/MySQL concept per episode with ZERO persons on screen. "
            "Use clean SQL queries, table relationships (PK -> FK), flow diagrams, and - wrong / + right patterns. "
            "Single calm narrator (senior-dev). Keep every line <= 34 chars. Never mix unrelated frameworks."
        ),
        "episodes": [
            ("D01", "What Is a Relational Database? (Excel vs MySQL)", "Messy spreadsheet vs linked normalized tables", "Relational DBs give ACID safety, concurrency, and fast lookups."),
            ("D02", "Tables, Rows, Columns & MySQL Data Types", "INT, VARCHAR, DECIMAL(10,2), TIMESTAMP", "Always use DECIMAL (never FLOAT) when storing money values."),
            ("D03", "Primary Key vs Foreign Key (Visual Relationship)", "users.id -> orders.user_id referential link", "Foreign keys prevent orphan child records and enforce integrity."),
            ("D04", "CREATE TABLE & INSERT INTO (First Real Table)", "Schema definition + NOT NULL, UNIQUE, DEFAULT", "Enforce data constraints at the database level as well as in code."),
            ("D05", "SELECT, WHERE, ORDER BY & LIMIT", "1M rows -> WHERE filter -> ORDER -> LIMIT 10", "Select only needed columns instead of SELECT * on large tables."),
            ("D06", "UPDATE & DELETE Safety (Never Forget WHERE!)", "Missing WHERE wipes table vs safe SELECT check", "Always preview affected rows with SELECT before running DELETE."),
            ("D07", "GROUP BY, COUNT, SUM, AVG & HAVING", "Rows collapse -> GROUP BY -> HAVING filter", "WHERE filters individual rows; HAVING filters aggregated groups."),
            ("D08", "INNER JOIN Explained Visually", "users JOIN orders ON matching id rows", "INNER JOIN returns only rows that match in both tables."),
            ("D09", "LEFT JOIN vs RIGHT JOIN (Users With 0 Orders)", "All users + NULL orders highlighted", "LEFT JOIN is ideal for finding missing relationships like zero orders."),
            ("D10", "Normalization (1NF to 2NF to 3NF) Visually", "Duplicate-heavy table -> 3 clean tables", "Normalization removes update, insert, and delete anomalies."),
            ("D11", "How MySQL Indexes Work (Full Scan vs B-Tree)", "1M row scan -> 4-hop B-Tree index lookup", "Index columns filtered in WHERE and JOIN for instant queries."),
            ("D12", "Transactions & ACID Properties (UPI Transfer!)", "BEGIN -> Debit A -> Credit B -> COMMIT", "Transactions guarantee all steps succeed or all roll back safely."),
            ("D13", "Row Locking: How Seat Booking Stops Double Booking", "TX1 SELECT ... FOR UPDATE locks Seat A1", "Row-level locking prevents two users from buying the same seat."),
            ("D14", "Reading MySQL EXPLAIN (Spot Slow Queries Fast)", "type: ALL (red scan) vs type: ref/range (green)", "Always run EXPLAIN before optimizing or scaling slow queries."),
        ],
    },
    {
        "slug": "office-memes",
        "category_slug": "developer-comedy",
        "name": "IT Office Colleague Comedy",
        "schedule_ist": "20:00",
        "visual_mode": "sitcom_cast",
        "language": "telugu-english",
        "duration_sec": 50,
        "background_slug": "dev-office",
        "tone": "hilarious, relatable Indian IT office sitcom banter with real tech takeaway",
        "characters": ["junior-java-dev", "senior-dev"],
        "description": "Animated colleagues with natural Telugu-English dialogue, real-world IT jokes, and one sharp tech lesson.",
        "prompt_template": (
            "[VISUAL_MODE:sitcom_cast] Write a hilarious, ultra-relatable Indian IT office sitcom skit with "
            "rapid-fire multi-character dialogue (Junior panicked + Senior calm deadpan coffee mentor). "
            "Include native Telugu Unicode + English tech terms. End with ONE complete practical fix and a funny punchline."
        ),
        "episodes": [
            ("D01", "git push --force Deleted Teammate's 3 Days", "Junior panics -> Senior recovers with git reflog", "Use git reflog, inspect commit with git show, create recovery-branch, verify, then push."),
            ("D02", "Friday 5:59 PM 'Tiny Config Change'", "Junior deploys Friday -> Prod 500 alert -> Senior fix", "Always check env diff, keep rollback ready, and avoid blind Friday evening deploys."),
            ("D03", "'It Works on My Machine!' Showdown", "Junior Java 17 vs Senior Java 21 server", "Containerize with Docker so dev, QA, and prod share identical runtimes."),
            ("D04", "Forgot WHERE in Production DELETE", "Junior deletes all users -> DBA saves with backup", "Always run inside a transaction and test with SELECT before DELETE."),
            ("D05", "Java NullPointerException at Live Client Demo", "Demo crashes on null user -> Angry Compiler roars", "Guard null references with validation or Optional before dereferencing."),
            ("D06", "Junior vs Senior PR Review (47 Comments!)", "Junior pushes 1200-line PR -> Senior reviews calmly", "Ship small focused PRs with clear names and self-review before asking."),
            ("D07", "Daily Standup: 'Still Working On It' (Day 4!)", "Junior repeats same update -> Senior asks exact blocker", "Flag blockers early in standup instead of hiding silently for days."),
            ("D08", "Hardcoded API Key Pushed to Public GitHub", "Bot alerts key leak -> Senior forces immediate rotate", "Step 1 is ALWAYS revoke/rotate the leaked key, then move to .env + .gitignore."),
            ("D09", "Client Says: 'Just One Small UI Change'", "Small tweak breaks 4 backend APIs", "Estimate hidden ripple effects and keep UI/backend contracts clean."),
            ("D10", "Merge Conflict Standoff on UserService.java", "Both edited same line -> Senior guides clean rebase", "Pull frequently and use small short-lived feature branches."),
            ("D11", "Running Locally Against Prod Database URL!", "Junior tests deleteLocally -> Prod server screams", "Separate dev/qa/prod configs strictly with Spring Profiles & env vars."),
            ("D12", "'Don't Touch This Legacy File — Nobody Knows Why'", "Junior cleans 'unused' line -> Billing stops", "Always write characterization tests before refactoring legacy code."),
            ("D13", "Senior Asks: 'Did You Check the Logs?'", "Junior Googles blindly -> Log says exact line 42", "Read the full stack trace from the first Caused by line before guessing."),
            ("D14", "Interview Trap: == vs .equals() in Java", "Student mixes reference vs value equality", "== compares memory references; .equals() compares string content."),
        ],
    },
]


def _fp(slug: str, day_code: str, title: str) -> str:
    return hashlib.sha256(f"axisora:5track:{slug}:{day_code}:{title}".encode("utf-8")).hexdigest()


def seed_five_tracks(db: Session) -> dict:
    cats = {c.slug: c for c in db.query(ContentCategory).all()}
    if not cats:
        raise RuntimeError("No content_categories found. Run app.seed first.")

    series_created = 0
    series_updated = 0
    topics_created = 0
    schedule_cfg = []

    for tr in TRACKS:
        cat = cats.get(tr["category_slug"]) or next(iter(cats.values()))
        ser = db.query(Series).filter(Series.slug == tr["slug"]).first()
        if not ser:
            ser = Series(
                category_id=cat.id,
                slug=tr["slug"],
                name=tr["name"],
                description=tr["description"],
                prompt_template=tr["prompt_template"],
                tone=tr["tone"],
                default_duration_sec=tr["duration_sec"],
                default_language=tr["language"],
                default_background_slug=tr["background_slug"],
                default_characters=tr["characters"],
                example_concepts=[ep[1] for ep in tr["episodes"][:5]],
                is_active=True,
            )
            db.add(ser)
            db.flush()
            series_created += 1
        else:
            ser.name = tr["name"]
            ser.description = tr["description"]
            ser.prompt_template = tr["prompt_template"]
            ser.tone = tr["tone"]
            ser.default_duration_sec = tr["duration_sec"]
            ser.default_language = tr["language"]
            ser.default_background_slug = tr["background_slug"]
            ser.default_characters = tr["characters"]
            ser.is_active = True
            series_updated += 1

        schedule_cfg.append({
            "series_slug": tr["slug"],
            "name": tr["name"],
            "time_ist": tr["schedule_ist"],
            "visual_mode": tr["visual_mode"],
            "language": tr["language"],
            "duration_sec": tr["duration_sec"],
            "enabled": True,
        })

        for day_code, ep_title, visual_flow, takeaway in tr["episodes"]:
            full_title = f"{day_code} — {ep_title}"
            fp = _fp(tr["slug"], day_code, ep_title)
            exists = db.query(Topic).filter(Topic.fingerprint == fp).first()
            if exists:
                continue
            db.add(Topic(
                category_id=cat.id,
                series_id=ser.id,
                title=full_title[:300],
                summary=f"{ep_title}. Visual flow: {visual_flow}. Key takeaway: {takeaway}",
                key_facts=[
                    f"Visual flow: {visual_flow}",
                    f"Core takeaway: {takeaway}",
                    f"Track format: {tr['visual_mode']} ({'no persons on screen' if tr['visual_mode'] != 'sitcom_cast' else 'animated office cast'})",
                ],
                source_name=f"Axisora Forge Curriculum ({tr['name']})",
                source_url="https://studio.axisoraforge.in",
                verification_status="evergreen",
                fingerprint=fp,
                score_total=92.0,
                score_relevance=96.0,
                score_educational=95.0 if tr["visual_mode"] != "sitcom_cast" else 84.0,
                score_entertainment=96.0 if tr["visual_mode"] == "sitcom_cast" else 82.0,
                score_timeliness=85.0,
                score_shareability=92.0,
                score_credibility=98.0,
                duplicate_similarity=0.0,
                status="approved",
                created_by="curriculum_seed",
            ))
            topics_created += 1

    # Save configurable daily schedule in SystemSetting
    sched = db.query(SystemSetting).filter(SystemSetting.key == "daily_track_schedule").first()
    if not sched:
        db.add(SystemSetting(
            key="daily_track_schedule",
            value_json={"timezone": "Asia/Kolkata", "videos_per_day": 5, "tracks": schedule_cfg},
            description="Configurable daily 5-track content schedule (Docker, Java, Spring Boot, MySQL, Office Comedy).",
        ))
    else:
        sched.value_json = {"timezone": "Asia/Kolkata", "videos_per_day": 5, "tracks": schedule_cfg}

    db.commit()
    return {
        "series_created": series_created,
        "series_updated": series_updated,
        "topics_created": topics_created,
        "tracks_configured": len(schedule_cfg),
    }


if __name__ == "__main__":
    with SessionLocal() as session:
        res = seed_five_tracks(session)
        print("5-track curriculum seed complete:", res)
