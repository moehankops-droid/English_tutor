import aiosqlite
import os

DB_PATH = "data/bot.db"

async def init_db():
    os.makedirs("data", exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                streak INTEGER DEFAULT 0,
                total_messages INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS vocabulary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                word TEXT,
                meaning_mm TEXT,
                example TEXT,
                next_review DATE,
                interval_days INTEGER DEFAULT 1,
                correct_count INTEGER DEFAULT 0,
                wrong_count INTEGER DEFAULT 0
            );
        """)
        await db.commit()

async def get_or_create_user(user_id, username, full_name):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row:
            await db.execute(
                "INSERT INTO users (user_id, username, full_name) VALUES (?,?,?)",
                (user_id, username, full_name)
            )
            await db.commit()
            return {"user_id": user_id, "streak": 0, "total_messages": 0, "full_name": full_name}
        return dict(row)

async def increment_message_count(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET total_messages = total_messages + 1 WHERE user_id=?", (user_id,))
        await db.commit()

async def add_vocab(user_id, word, meaning_mm, example):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO vocabulary (user_id, word, meaning_mm, example, next_review) VALUES (?,?,?,?, date('now'))",
            (user_id, word, meaning_mm, example)
        )
        await db.commit()

async def get_due_vocab(user_id, limit=5):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM vocabulary WHERE user_id=? AND next_review <= date('now') LIMIT ?",
            (user_id, limit)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]

async def update_vocab_review(vocab_id, correct):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT interval_days FROM vocabulary WHERE id=?", (vocab_id,)) as cur:
            row = await cur.fetchone()
        interval = row[0] if row else 1
        if correct:
            interval = min(interval * 2, 30)
            await db.execute(
                "UPDATE vocabulary SET interval_days=?, next_review=date('now', '+'||?||' days'), correct_count=correct_count+1 WHERE id=?",
                (interval, interval, vocab_id)
            )
        else:
            await db.execute(
                "UPDATE vocabulary SET interval_days=1, next_review=date('now'), wrong_count=wrong_count+1 WHERE id=?",
                (vocab_id,)
            )
        await db.commit()

async def get_all_users():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users") as cur:
            return [dict(r) for r in await cur.fetchall()]

async def get_user_stats(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT COUNT(*) as total, SUM(correct_count) as correct FROM vocabulary WHERE user_id=?",
            (user_id,)
        ) as cur:
            row = await cur.fetchone()
        async with db.execute("SELECT total_messages FROM users WHERE user_id=?", (user_id,)) as cur:
            user = await cur.fetchone()
        return {
            "vocab_count": row["total"] or 0,
            "correct": row["correct"] or 0,
            "messages": user["total_messages"] if user else 0
        }
