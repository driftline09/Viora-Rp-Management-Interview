import os
import time
import random
import asyncio
import sqlite3
import discord
from discord.ext import commands
from discord import app_commands

# ==========================================
# إعداد قاعدة البيانات المدمجة (SQLite)
# ==========================================
DB_PATH = "hr_system.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS config (
            guild_id INTEGER PRIMARY KEY,
            candidate_role_id INTEGER,
            staff_role_id INTEGER,
            log_channel_id INTEGER,
            interview_channel_id INTEGER,
            appeal_channel_id INTEGER,
            waiting_vc_id INTEGER,
            pass_score INTEGER DEFAULT 80,
            cooldown_days INTEGER DEFAULT 1,
            num_questions INTEGER DEFAULT 6,
            is_open INTEGER DEFAULT 1
        )
    """)

    c.execute("PRAGMA table_info(config)")
    columns = [row[1] for row in c.fetchall()]
    if "appeal_channel_id" not in columns:
        c.execute("ALTER TABLE config ADD COLUMN appeal_channel_id INTEGER")

    c.execute("""
        CREATE TABLE IF NOT EXISTS blocked_roles (
            guild_id INTEGER,
            role_id INTEGER,
            PRIMARY KEY (guild_id, role_id)
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS blacklist (
            guild_id INTEGER,
            user_id INTEGER,
            reason TEXT,
            timestamp INTEGER,
            PRIMARY KEY (guild_id, user_id)
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS pending_appeals (
            message_id INTEGER PRIMARY KEY,
            guild_id INTEGER,
            user_id INTEGER,
            name TEXT,
            age TEXT,
            exp TEXT,
            hours TEXT,
            reason TEXT,
            created_at INTEGER
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS cooldowns (
            guild_id INTEGER,
            user_id INTEGER,
            expires_at INTEGER,
            PRIMARY KEY (guild_id, user_id)
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            question TEXT,
            opt_a TEXT,
            opt_b TEXT,
            opt_c TEXT,
            opt_d TEXT,
            correct TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS active_applications (
            guild_id INTEGER,
            user_id INTEGER,
            name TEXT,
            age TEXT,
            exp TEXT,
            hours TEXT,
            in_interview INTEGER DEFAULT 0,
            PRIMARY KEY (guild_id, user_id)
        )
    """)

    c.execute("SELECT COUNT(*) FROM questions WHERE guild_id = 0")
    if c.fetchone()[0] == 0:
        default_questions = [
            (0, "دخل عضو شات عام وبدأ يسب ويثير الفتنة بين الأعضاء، ما هو التصرف الإداري الصحيح؟",
             "أسبه وأطرده فوراً بدون دليل", "أحذف الرسائل، أعطيه ميوت حسب القوانين، وأوثق الدليل", "أتجاهله لين يهدأ من نفسه", "أقفل السيرفر بالكامل", "B"),
            (0, "صديقك المقرب في السيرفر خالف قانوناً واضحاً وطلب منك تمشي له الموضوع، ماذا تفعل؟",
             "أمشي له الموضوع هالمرة بس", "أطبق عليه القانون مثل أي عضو آخر بكل حيادية", "أعطيه رتبة إدارة عشان ما يتعاقب", "أحذف الشات عشان محد ينتبه", "B"),
            (0, "واجهتك مشكلة تقنية أو تكت معقد وما عرفت تحله، وش التصرف السليم؟",
             "أقفل التكت بوجه العضو", "أفتي من راسي بأي جواب", "أرفع التكت للإدارة الأعلى مني وأطلب مساندتهم", "أطلع من السيرفر", "C"),
            (0, "متى يحق للإداري استخدام صلاحياته (مثل السحب أو الباند)؟",
             "في أي وقت للمزح مع الشباب", "فقط عند وجود مخالفة مثبتة أو حاجة رسمية للعمل الإداري", "إذا زعل من عضو في لعبة", "عشان يستعرض قدام الأعضاء", "B"),
            (0, "عضو فتح تكت وهو معصب ويتكلم بأسلوب حاد، كيف تتعامل معه؟",
             "أرد عليه بنفس عصبيته", "أمتص غضبه بهدوء واحترام وأسمع مشكلته للنهاية", "أعطيه باند نهائي فوراً", "أترك التكت مفتوح بدون رد أيام", "B"),
            (0, "اكتشفت ثغرة أو خطأ في صلاحيات الرتب بالسيرفر، ما هو واجبك؟",
             "أستغلها وأعطي نفسي رتب", "أعلم أصحابي يجربونها", "أبلغ الإدارة العليا فوراً في الخاص بشكل سري", "أنشرها في الشات العام", "C"),
            (0, "ما هي أهم صفة يجب أن يتحلى بها الإداري الناجح؟",
             "التكبر على الأعضاء", "العدل، الصبر، وحفظ أسرار الإدارة", "التواجد ساعة بالشهر", "الفزعة للأصدقاء على حساب القوانين", "B"),
            (0, "إذا تم قبولك في الإدارة، هل يحق لك نشر نقاشات رومات الإدارة للعامة؟",
             "نعم، عادي كلنا واحد", "لا، تعتبر خيانة للأمانة وتعرضني للفصل والبلاك ليست", "فقط لأقرب صديق لي", "نعم إذا كانت أخبار حلوة", "B")
        ]
        c.executemany(
            "INSERT INTO questions (guild_id, question, opt_a, opt_b, opt_c, opt_d, correct) VALUES (?, ?, ?, ?, ?, ?, ?)",
        raise RuntimeError("❌ متغير TOKEN غير موجود في إعدادات Variables على Railway!")
    bot.run(token)
