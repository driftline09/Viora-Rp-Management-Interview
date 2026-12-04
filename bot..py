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
            cooldown_days INTEGER DEFAULT 7,
            num_questions INTEGER DEFAULT 6,
            is_open INTEGER DEFAULT 1
        )
    """)
    
    # ترقية الجدول تلقائياً إذا كانت قاعدة البيانات من نسخة سابقة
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
    
    # إضافة بنك أسئلة افتراضي احترافي يعمل مباشرة عند التشغيل الأول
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
            default_questions
        )
    
    conn.commit()
    conn.close()

def get_config(guild_id: int):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM config WHERE guild_id = ?", (guild_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def is_user_dismissed(guild: discord.Guild, member: discord.Member):
    """يفحص إذا كان العضو يحمل رتبة مفصول من الإدارة أو مسجل في القائمة السوداء"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # 1. فحص الرتب المحظورة الحالية أولاً (مثل رتبة مفصول من الإدارة)
    c.execute("SELECT role_id FROM blocked_roles WHERE guild_id = ?", (guild.id,))
    blocked_ids = {r[0] for r in c.fetchall()}
    
    for role in member.roles:
        if role.id in blocked_ids:
            reason = f"حامل رتبة ({role.name})"
            c.execute(
                "INSERT OR REPLACE INTO blacklist (guild_id, user_id, reason, timestamp) VALUES (?, ?, ?, ?)",
                (guild.id, member.id, reason, int(time.time()))
            )
            conn.commit()
            conn.close()
            return True, reason

    # 2. فحص القائمة السوداء الدائمة بالآيدي (في حال خرج ورجع السيرفر)
    c.execute("SELECT reason FROM blacklist WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
    bl_row = c.fetchone()
    if bl_row:
        conn.close()
        return True, bl_row[0]
            
    conn.close()
    return False, None

# ==========================================
# إعداد البوت والصلاحيات
# ==========================================
intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.voice_states = True

class HRBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        init_db()
        self.add_view(ApplyPanelView())
        self.add_view(AppealDecisionView())
        await self.tree.sync()
        print("✅ تم تحميل نظام التوظيف ومراجعة المفصولين ومزامنة الأوامر بنجاح!")

bot = HRBot()

# ==========================================
# أزرار قرار الإدارة العليا للمفصولين (Persistent)
# ==========================================
class AppealDecisionView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def process_decision(self, interaction: discord.Interaction, approved: bool):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(
                "❌ اتخاذ القرار في طلبات المفصولين مخصص للإدارة العليا (Administrator) فقط.",
                ephemeral=True
            )

        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT * FROM pending_appeals WHERE message_id = ?", (interaction.message.id,))
        appeal = c.fetchone()

        if not appeal:
            conn.close()
            return await interaction.response.send_message("⚠️ تم البت في هذا الطلب مسبقاً أو لم يعد موجوداً.", ephemeral=True)

        guild = interaction.guild
        user_id = appeal["user_id"]
        c.execute("DELETE FROM pending_appeals WHERE message_id = ?", (interaction.message.id,))

        cfg = get_config(guild.id)
        member = guild.get_member(user_id)

        old_embed = interaction.message.embeds[0] if interaction.message.embeds else discord.Embed(title="طلب استثناء إداري")

        if approved:
            # إزالة الحظر من قاعدة البيانات
            c.execute("DELETE FROM blacklist WHERE guild_id = ? AND user_id = ?", (guild.id, user_id))
            c.execute("DELETE FROM cooldowns WHERE guild_id = ? AND user_id = ?", (guild.id, user_id))

            if member:
                # إزالة رتب المفصولين عن العضو تلقائياً
                c.execute("SELECT role_id FROM blocked_roles WHERE guild_id = ?", (guild.id,))
                blocked_ids = {r[0] for r in c.fetchall()}
                roles_to_remove = [r for r in member.roles if r.id in blocked_ids]
                if roles_to_remove:
                    try:
                        await member.remove_roles(*roles_to_remove, reason=f"قبول استثناء التقديم بواسطة {interaction.user}")
                    except discord.HTTPException:
                        pass

                # تسجيل الطلب في قائمة التقديم النشط ومنحه رتبة المرشح
                c.execute(
                    "INSERT OR REPLACE INTO active_applications (guild_id, user_id, name, age, exp, hours, in_interview) VALUES (?, ?, ?, ?, ?, ?, 0)",
                    (guild.id, user_id, appeal["name"], appeal["age"], appeal["exp"], appeal["hours"])
                )
                conn.commit()
                conn.close()

                cand_role = guild.get_role(cfg["candidate_role_id"]) if cfg and cfg.get("candidate_role_id") else None
                if cand_role:
                    try:
                        await member.add_roles(cand_role, reason=f"قبول استثناء المفصولين بواسطة {interaction.user}")
                    except discord.HTTPException:
                        pass

                old_embed.color = discord.Color.green()
                old_embed.add_field(
                    name="⚖️ قرار الإدارة العليا",
                    value=f"✅ **تم القبول** ومنحه فرصة المقابلة بواسطة {interaction.user.mention}",
                    inline=False
                )
                await interaction.response.edit_message(embed=old_embed, view=None)

                waiting_vc_id = cfg.get("waiting_vc_id") if cfg else None
                waiting_vc = guild.get_channel(waiting_vc_id) if waiting_vc_id else None

                try:
                    if waiting_vc:
                        await member.send(
                            f"🎉 **تمت الموافقة على طلب استثنائك في سيرفر {guild.name}!**
"
                            f"تم إعطاؤك رتبة المرشح، توجه الآن إلى روم الانتظار الصوتي **{waiting_vc.name}** ليبدأ البوت معك المقابلة فوراً."
                        )
                    else:
                        await member.send(
                            f"🎉 **تمت الموافقة على طلب استثنائك في سيرفر {guild.name}!**
"
                            f"تم فتح غرفة المقابلة السرية لك الآن في السيرفر."
                        )
                except discord.HTTPException:
                    pass

                if waiting_vc_id:
                    if member.voice and member.voice.channel and member.voice.channel.id == waiting_vc_id:
                        asyncio.create_task(start_interview_session(guild, member))
                else:
                    asyncio.create_task(start_interview_session(guild, member))
            else:
                conn.commit()
                conn.close()
                old_embed.color = discord.Color.orange()
                old_embed.add_field(
                    name="⚖️ قرار الإدارة العليا",
                    value=f"✅ تمت الموافقة بواسطة {interaction.user.mention} (ملاحظة: العضو غادر السيرفر حالياً)",
                    inline=False
                )
                await interaction.response.edit_message(embed=old_embed, view=None)
        else:
            conn.commit()
            conn.close()

            old_embed.color = discord.Color.dark_red()
            old_embed.add_field(
                name="⚖️ قرار الإدارة العليا",
                value=f"❌ **تم الرفض** واستمرار المنع بواسطة {interaction.user.mention}",
                inline=False
            )
            await interaction.response.edit_message(embed=old_embed, view=None)

            if member:
                try:
                    await member.send(
                        f"❌ **نعتذر منك، تم رفض طلب استثنائك للتقديم على الإدارة في سيرفر {guild.name} من قبل الإدارة العليا.**"
                    )
                except discord.HTTPException:
                    pass

    @discord.ui.button(label="قبول", style=discord.ButtonStyle.success, emoji="✅", custom_id="hr_appeal_accept_v1")
    async def accept_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.process_decision(interaction, approved=True)

    @discord.ui.button(label="رفض", style=discord.ButtonStyle.danger, emoji="❌", custom_id="hr_appeal_reject_v1")
    async def reject_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.process_decision(interaction, approved=False)

# ==========================================
# واجهة أزرار الاختبار التفاعلية (Single HUD)
# ==========================================
class QuestionView(discord.ui.View):
    def __init__(self, user_id: int, timeout: float = 30.0):
        super().__init__(timeout=timeout)
        self.user_id = user_id
        self.selected = None

    async def handle_choice(self, interaction: discord.Interaction, choice: str):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("❌ هذه المقابلة خاصة بالمتقدم فقط.", ephemeral=True)
        self.selected = choice
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="أ", style=discord.ButtonStyle.primary, custom_id="ans_a")
    async def btn_a(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle_choice(interaction, "A")

    @discord.ui.button(label="ب", style=discord.ButtonStyle.primary, custom_id="ans_b")
    async def btn_b(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle_choice(interaction, "B")

    @discord.ui.button(label="ج", style=discord.ButtonStyle.primary, custom_id="ans_c")
    async def btn_c(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle_choice(interaction, "C")

    @discord.ui.button(label="د", style=discord.ButtonStyle.primary, custom_id="ans_d")
    async def btn_d(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle_choice(interaction, "D")

# ==========================================
# محرك المقابلة والاختبار الآلي
# ==========================================
async def start_interview_session(guild: discord.Guild, member: discord.Member):
    cfg = get_config(guild.id)
    if not cfg or not cfg.get("interview_channel_id"):
        return

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    c.execute("SELECT * FROM active_applications WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
    app_data = c.fetchone()
    if not app_data or app_data["in_interview"] == 1:
        conn.close()
        return

    c.execute("UPDATE active_applications SET in_interview = 1 WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
    
    num_q = cfg.get("num_questions") or 6
    c.execute("SELECT * FROM questions WHERE guild_id = ?", (guild.id,))
    guild_qs = [dict(r) for r in c.fetchall()]
    
    if len(guild_qs) >= num_q:
        selected_qs = random.sample(guild_qs, num_q)
    else:
        c.execute("SELECT * FROM questions WHERE guild_id = 0")
        default_qs = [dict(r) for r in c.fetchall()]
        pool = guild_qs + default_qs
        selected_qs = random.sample(pool, min(num_q, len(pool)))
    
    conn.close()

    interview_channel = guild.get_channel(cfg["interview_channel_id"])
    if not interview_channel or not isinstance(interview_channel, discord.TextChannel):
        return

    try:
        thread = await interview_channel.create_thread(
            name=f"مقابلة-{member.name}",
            type=discord.ChannelType.private_thread,
            invitable=False
        )
        await thread.add_user(member)
    except discord.HTTPException:
        return

    intro_embed = discord.Embed(
        title="🎙️ جلسة المقابلة والاختبار الإداري الآلي",
        description=(
            f"حياك الله {member.mention} في غرفة المقابلة السرية الخاصة بك.

"
            f"📌 **تعليمات الاختبار:**
"
            f"• عدد الأسئلة: **{len(selected_qs)} أسئلة** عشوائية.
"
            f"• مدة كل سؤال: **30 ثانية** فقط (إذا انتهى الوقت يُحتسب خطأ).
"
            f"• درجة النجاح المطلوبة: **{cfg['pass_score']}%**.

"
            f"⏳ **سيبدأ السؤال الأول تلقائياً خلال 8 ثوانٍ... استعد!**"
        ),
        color=discord.Color.blurple()
    )
    hud_msg = await thread.send(content=member.mention, embed=intro_embed)
    await asyncio.sleep(8)

    correct_count = 0
    details_log = []

    for idx, q in enumerate(selected_qs, start=1):
        end_time = int(time.time()) + 30
        q_embed = discord.Embed(
            title=f"📝 السؤال {idx} من {len(selected_qs)}",
            description=(
                f"**{q['question']}**

"
                f"**أ)** {q['opt_a']}
"
                f"**ب)** {q['opt_b']}
"
                f"**ج)** {q['opt_c']}
"
                f"**د)** {q['opt_d']}

"
                f"⏱️ ينتهي الوقت: <t:{end_time}:R>"
            ),
            color=discord.Color.gold()
        )
        q_embed.set_footer(text=f"المتقدم: {member.display_name} | نظام التوظيف الذكي")

        view = QuestionView(user_id=member.id, timeout=30.0)
        try:
            await hud_msg.edit(embed=q_embed, view=view)
        except discord.HTTPException:
            break

        await view.wait()
        user_ans = view.selected

        if user_ans == q["correct"]:
            correct_count += 1
            details_log.append(f"✅ س{idx}: إجابة صحيحة")
        elif user_ans is None:
            details_log.append(f"⏰ س{idx}: انتهى الوقت (لم يجب)")
        else:
            details_log.append(f"❌ س{idx}: إجابة خاطئة (اختار {user_ans} والصحيح {q['correct']})")

    total_q = len(selected_qs)
    score_pct = round((correct_count / total_q) * 100) if total_q > 0 else 0
    passed = score_pct >= cfg["pass_score"]

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM active_applications WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))

    cand_role = guild.get_role(cfg["candidate_role_id"]) if cfg.get("candidate_role_id") else None
    staff_role = guild.get_role(cfg["staff_role_id"]) if cfg.get("staff_role_id") else None
    log_channel = guild.get_channel(cfg["log_channel_id"]) if cfg.get("log_channel_id") else None

    if passed:
        try:
            if cand_role and cand_role in member.roles:
                await member.remove_roles(cand_role, reason="اجتياز المقابلة الإدارية")
            if staff_role:
                await member.add_roles(staff_role, reason="قبول في الإدارة عبر البوت")
        except discord.HTTPException:
            pass

        result_embed = discord.Embed(
            title="🎉 تهانينا! تم قبولك في طاقم الإدارة",
            description=(
                f"ألف مبروك {member.mention}، لقد اجتزت المقابلة الآلية بنجاح!

"
                f"📊 **درجتك النهائية:** `{score_pct}%` ({correct_count}/{total_q})
"
                f"🎖️ **الرتبة الممنوحة:** {staff_role.mention if staff_role else 'رتبة الإدارة'}

"
                f"🔒 سيتم إغلاق وأرشفة هذه الجلسة تلقائياً خلال 20 ثانية."
            ),
            color=discord.Color.green()
        )
    else:
        cd_days = cfg.get("cooldown_days") or 7
        expires_at = int(time.time()) + (cd_days * 86400)
        c.execute(
            "INSERT OR REPLACE INTO cooldowns (guild_id, user_id, expires_at) VALUES (?, ?, ?)",
            (guild.id, member.id, expires_at)
        )
        try:
            if cand_role and cand_role in member.roles:
                await member.remove_roles(cand_role, reason="عدم اجتياز المقابلة الإدارية")
        except discord.HTTPException:
            pass

        result_embed = discord.Embed(
            title="❌ نعتذر، لم تجتز المقابلة هذه المرة",
            description=(
                f"شكراً لمحاولتك {member.mention}، لم تحقق الدرجة المطلوبة للقبول.

"
                f"📊 **درجتك النهائية:** `{score_pct}%` ({correct_count}/{total_q})
"
                f"🎯 **الدرجة المطلوبة:** `{cfg['pass_score']}%`
"
                f"⏳ **يمكنك إعادة التقديم:** <t:{expires_at}:R>

"
                f"🔒 سيتم إغلاق وأرشفة هذه الجلسة تلقائياً خلال 20 ثانية."
            ),
            color=discord.Color.red()
        )

    conn.commit()
    conn.close()

    try:
        await hud_msg.edit(embed=result_embed, view=None)
    except discord.HTTPException:
        pass

    if log_channel:
        report_embed = discord.Embed(
            title=f"📋 تقرير مقابلة إدارية — {'مقبول ✅' if passed else 'مرفوض ❌'}",
            color=discord.Color.green() if passed else discord.Color.red()
        )
        report_embed.add_field(name="المتقدم", value=f"{member.mention} (`{member.id}`)", inline=True)
        report_embed.add_field(name="النتيجة", value=f"**{score_pct}%** ({correct_count}/{total_q})", inline=True)
        report_embed.add_field(
            name="بيانات النموذج",
            value=f"**الاسم:** {app_data['name']}
**العمر:** {app_data['age']}
**التواجد:** {app_data['hours']}
**الخبرات:** {app_data['exp']}",
            inline=False
        )
        report_embed.add_field(name="تفاصيل الإجابات", value="
".join(details_log), inline=False)
        await log_channel.send(embed=report_embed)

    await asyncio.sleep(20)
    try:
        await thread.edit(locked=True, archived=True)
    except discord.HTTPException:
        pass

# ==========================================
# نافذة التقديم المنبثقة (Modal)
# ==========================================
class ApplicationModal(discord.ui.Modal, title="نموذج التقديم على طاقم الإدارة"):
    def __init__(self, is_appeal: bool = False, appeal_reason: str = ""):
        super().__init__()
        self.is_appeal = is_appeal
        self.appeal_reason = appeal_reason

    q_name = discord.ui.TextInput(label="الاسم / اللقب", placeholder="مثال: سعد السبيعي", max_length=40, required=True)
    q_age = discord.ui.TextInput(label="العمر", placeholder="مثال: 18", max_length=5, required=True)
    q_hours = discord.ui.TextInput(label="ساعات تواجدك اليومية", placeholder="مثال: 4 إلى 6 ساعات يومياً", max_length=50, required=True)
    q_exp = discord.ui.TextInput(
        label="خبراتك الإدارية السابقة / سبب العودة",
        style=discord.TextStyle.paragraph,
        placeholder="اذكر خبراتك السابقة (وإذا كنت مفصولاً سابقاً اكتب سبب رغبتك في العودة)...",
        max_length=400,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        member = interaction.user
        cfg = get_config(guild.id)

        if not cfg:
            return await interaction.response.send_message("❌ نظام التوظيف غير مهيأ بعد من قبل الإدارة.", ephemeral=True)

        # إذا كان الشخص مفصول من الإدارة: يرسل طلب تصويت للإدارة العليا في الروم المحدد
        if self.is_appeal:
            target_channel_id = cfg.get("appeal_channel_id") or cfg.get("log_channel_id")
            appeal_channel = guild.get_channel(target_channel_id) if target_channel_id else None

            if not appeal_channel:
                return await interaction.response.send_message(
                    "⛔ حسابك مسجل عليه قيد (مفصول من الإدارة)، ولم يتم تحديد روم مراجعة الاستثناءات بعد.",
                    ephemeral=True
                )

            appeal_embed = discord.Embed(
                title="⚖️ طلب تقديم لشخص مفصول من الإدارة",
                description=(
                    f"**يا شباب ترى في شخص مقدم وعليه رتبة مفصول من الإدارة، هل يتم قبوله أو لا؟**

"
                    f"👤 **المتقدم:** {member.mention} (`{member.id}`)
"
                    f"🚫 **حالة القيد:** `{self.appeal_reason}`"
                ),
                color=discord.Color.orange()
            )
            appeal_embed.add_field(name="الاسم / اللقب", value=self.q_name.value, inline=True)
            appeal_embed.add_field(name="العمر", value=self.q_age.value, inline=True)
            appeal_embed.add_field(name="ساعات التواجد", value=self.q_hours.value, inline=True)
            appeal_embed.add_field(name="الخبرات / مبرر العودة", value=self.q_exp.value, inline=False)
            appeal_embed.set_thumbnail(url=member.display_avatar.url)
            appeal_embed.set_footer(text="اضغط على قبول لإزالة المنع وبدء مقابلته، أو رفض لاستمرار استبعاده")

            sent_msg = await appeal_channel.send(
                content=f"📢 **يا شباب ترى في شخص مقدم ({member.mention}) وكان مفصول من الإدارة، هل يتم قبوله أو لا؟**",
                embed=appeal_embed,
                view=AppealDecisionView()
            )

            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute(
                """INSERT OR REPLACE INTO pending_appeals 
                   (message_id, guild_id, user_id, name, age, exp, hours, reason, created_at) 
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (sent_msg.id, guild.id, member.id, self.q_name.value, self.q_age.value, self.q_exp.value, self.q_hours.value, self.appeal_reason, int(time.time()))
            )
            conn.commit()
            conn.close()

            return await interaction.response.send_message(
                "⏳ **تنبيه:** حسابك مسجل عليه قيد (**مفصول من الإدارة**)، لذلك تم رفع طلبك للإدارة العليا للمراجعة، وسيصلك إشعار فور القبول أو الرفض.",
                ephemeral=True
            )

        # المسار الطبيعي للمتقدمين غير المفصولين
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute(
            "INSERT OR REPLACE INTO active_applications (guild_id, user_id, name, age, exp, hours, in_interview) VALUES (?, ?, ?, ?, ?, ?, 0)",
            (guild.id, member.id, self.q_name.value, self.q_age.value, self.q_exp.value, self.q_hours.value)
        )
        conn.commit()
        conn.close()

        cand_role = guild.get_role(cfg["candidate_role_id"]) if cfg.get("candidate_role_id") else None
        if cand_role:
            try:
                await member.add_roles(cand_role, reason="قبول مبدئي في التقديم الإداري")
            except discord.HTTPException:
                pass

        waiting_vc_id = cfg.get("waiting_vc_id")
        if waiting_vc_id:
            waiting_vc = guild.get_channel(waiting_vc_id)
            await interaction.response.send_message(
                f"✅ **تم قبول طلبك المبدئي بنجاح وإعطاؤك رتبة المرشح!**
"
                f"🎙️ توجه الآن إلى روم الانتظار الصوتي {waiting_vc.mention if waiting_vc else ''}، وبمجرد دخولك سيفتح لك البوت غرفة المقابلة السرية ويبدأ الاختبار فوراً.",
                ephemeral=True
            )
            if member.voice and member.voice.channel and member.voice.channel.id == waiting_vc_id:
                asyncio.create_task(start_interview_session(guild, member))
        else:
            await interaction.response.send_message(
                "✅ **تم قبول طلبك المبدئي!** جاري فتح غرفة المقابلة السرية لك الآن...",
                ephemeral=True
            )
            asyncio.create_task(start_interview_session(guild, member))

# ==========================================
# لوحة التقديم الدائمة (Persistent View)
# ==========================================
class ApplyPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="التقديم على الإدارة", style=discord.ButtonStyle.success, emoji="📝", custom_id="hr_apply_button_v1")
    async def apply_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        member = interaction.user
        cfg = get_config(guild.id)

        if not cfg:
            return await interaction.response.send_message("❌ لم يتم ضبط إعدادات التوظيف بعد.", ephemeral=True)

        if cfg.get("is_open") == 0:
            return await interaction.response.send_message("🔒 التقديم على الإدارة مغلق حالياً، تابع رومات الإعلانات.", ephemeral=True)

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        # التحقق إذا كان لديه طلب استثناء معلق حالياً
        c.execute("SELECT message_id FROM pending_appeals WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
        if c.fetchone():
            conn.close()
            return await interaction.response.send_message(
                "⏳ طلب استثنائك مرفوع بالفعل للإدارة العليا وبانتظار قرارهم (قبول أو رفض).",
                ephemeral=True
            )

        # فحص إذا كان مفصول من الإدارة -> يفتح له النموذج ويرسله للتصويت في الروم المحدد
        dismissed, reason = is_user_dismissed(guild, member)
        if dismissed:
            conn.close()
            return await interaction.response.send_modal(ApplicationModal(is_appeal=True, appeal_reason=reason))

        # فحص فترة التهدئة (Cooldown) للراسبين سابقاً
        c.execute("SELECT expires_at FROM cooldowns WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
        cd_row = c.fetchone()
        if cd_row and cd_row[0] > int(time.time()):
            conn.close()
            return await interaction.response.send_message(
                f"⏳ لقد تقدمت مسبقاً ولم تجتز الاختبار، يمكنك إعادة المحاولة <t:{cd_row[0]}:R>.",
                ephemeral=True
            )

        # التحقق من عدم وجود طلب نشط أو رتبة إدارة حالية
        c.execute("SELECT in_interview FROM active_applications WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
        if c.fetchone():
            conn.close()
            return await interaction.response.send_message("⚠️ لديك طلب نشط حالياً! توجه لروم الانتظار لإكمال مقابلتك.", ephemeral=True)
        conn.close()

        if cfg.get("staff_role_id") and any(r.id == cfg["staff_role_id"] for r in member.roles):
            return await interaction.response.send_message("✅ أنت بالفعل ضمن طاقم الإدارة!", ephemeral=True)

        await interaction.response.send_modal(ApplicationModal(is_appeal=False))

# ==========================================
# المراقبة التلقائية للرتب والانتظار الصوتي
# ==========================================
@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    if before.roles == after.roles:
        return
    is_user_dismissed(after.guild, after)

@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
    if member.bot or not after.channel:
        return
    if before.channel and before.channel.id == after.channel.id:
        return

    cfg = get_config(member.guild.id)
    if not cfg or not cfg.get("waiting_vc_id"):
        return

    if after.channel.id == cfg["waiting_vc_id"]:
        dismissed, _ = is_user_dismissed(member.guild, member)
        if dismissed:
            try:
                await member.move_to(None, reason="مقيد من التقديم الإداري بانتظار موافقة الإدارة العليا")
            except discord.HTTPException:
                pass
            return

        await start_interview_session(member.guild, member)

# ==========================================
# أوامر الإدارة العليا (Slash Commands)
# ==========================================
@bot.tree.command(name="hr_setup", description="إعداد نظام التوظيف والمقابلات الآلي (للمؤسسين)")
@app_commands.checks.has_permissions(administrator=True)
@app_commands.describe(
    candidate_role="رتبة المرشح / الانتظار التي تُعطى بعد القبول المبدئي",
    staff_role="رتبة الإدارة التي تُعطى تلقائياً عند النجاح",
    interview_channel="الروم الكتابي الذي تُفتح فيه جلسات المقابلة السرية (Threads)",
    log_channel="روم سجلات الإدارة وتقارير المقابلات",
    appeal_channel="روم مراجعة والتصويت على طلبات المفصولين من الإدارة (قبول/رفض)",
    waiting_vc="روم الانتظار الصوتي الذي يسحب منه البوت المتقدمين (اختياري)",
    pass_score="نسبة النجاح المئوية المطلوبة (الافتراضي 80)",
    cooldown_days="مدة الانتظار بالأيام عند الرسوب (الافتراضي 7)",
    num_questions="عدد الأسئلة في كل مقابلة (الافتراضي 6)"
)
async def hr_setup(
    interaction: discord.Interaction,
    candidate_role: discord.Role,
    staff_role: discord.Role,
    interview_channel: discord.TextChannel,
    log_channel: discord.TextChannel,
    appeal_channel: discord.TextChannel = None,
    waiting_vc: discord.VoiceChannel = None,
    pass_score: int = 80,
    cooldown_days: int = 7,
    num_questions: int = 6
):
    chosen_appeal_channel = appeal_channel or log_channel
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT OR REPLACE INTO config 
        (guild_id, candidate_role_id, staff_role_id, log_channel_id, interview_channel_id, appeal_channel_id, waiting_vc_id, pass_score, cooldown_days, num_questions, is_open)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
    """, (
        interaction.guild.id,
        candidate_role.id,
        staff_role.id,
        log_channel.id,
        interview_channel.id,
        chosen_appeal_channel.id,
        waiting_vc.id if waiting_vc else None,
        max(1, min(100, pass_score)),
        max(0, cooldown_days),
        max(1, min(20, num_questions))
    ))
    conn.commit()
    conn.close()

    await interaction.response.send_message(
        f"✅ **تم حفظ إعدادات نظام التوظيف الذكي بنجاح!**
"
        f"• رتبة الانتظار: {candidate_role.mention}
"
        f"• رتبة القبول: {staff_role.mention}
"
        f"• روم المقابلات السرية: {interview_channel.mention}
"
        f"• روم السجلات: {log_channel.mention}
"
        f"• روم مراجعة المفصولين: {chosen_appeal_channel.mention}
"
        f"• روم الانتظار الصوتي: {waiting_vc.mention if waiting_vc else 'فوري بدون صوتي'}
"
        f"• نسبة النجاح: `{pass_score}%` | عدد الأسئلة: `{num_questions}` | الكولداون: `{cooldown_days}` أيام",
        ephemeral=True
    )

@bot.tree.command(name="setappealchannel", description="تحديد روم إشعارات وقرارات المفصولين من الإدارة (قبول/رفض)")
@app_commands.checks.has_permissions(administrator=True)
async def setappealchannel(interaction: discord.Interaction, channel: discord.TextChannel):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE config SET appeal_channel_id = ? WHERE guild_id = ?", (channel.id, interaction.guild.id))
    updated = c.rowcount
    conn.commit()
    conn.close()
    if updated == 0:
        return await interaction.response.send_message("⚠️ يرجى تشغيل أمر `/hr_setup` أولاً لضبط الإعدادات الأساسية.", ephemeral=True)
    await interaction.response.send_message(f"✅ تم تحديد روم مراجعة طلبات المفصولين إلى {channel.mention}.", ephemeral=True)

@bot.tree.command(name="hr_panel", description="إرسال لوحة التقديم على الإدارة في الروم الحالي")
@app_commands.checks.has_permissions(administrator=True)
async def hr_panel(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🛡️ بوابة التوظيف والمقابلات الإدارية",
        description=(
            "نرحب بالكفاءات الراغبة في الانضمام إلى طاقم الإدارة والمساهمة في تطوير المجتمع.

"
            "⚙️ **آلية القبول والمقابلة الآلية:**
"
            "1️⃣ اضغط على زر **التقديم على الإدارة** بالأسفل وعبّئ بياناتك بدقة.
"
            "2️⃣ بعد القبول المبدئي، توجه لروم الانتظار ليفتح لك البوت جلسة مقابلة سرية فورية.
"
            "3️⃣ أجب على أسئلة الاختبار قبل انتهاء المؤقت ليتم تصحيحها وترقيتك تلقائياً.

"
            "⚠️ *ملاحظة: في حال وجود قيد إداري سابق (مفصول من الإدارة) يُرفع طلبك للإدارة العليا للموافقة أولاً.*"
        ),
        color=discord.Color.blue()
    )
    embed.set_footer(text=f"{interaction.guild.name} • نظام التوظيف الذكي")
    await interaction.channel.send(embed=embed, view=ApplyPanelView())
    await interaction.response.send_message("✅ تم نشر لوحة التقديم بنجاح.", ephemeral=True)

@bot.tree.command(name="hr_toggle", description="فتح أو إغلاق التقديم على الإدارة")
@app_commands.checks.has_permissions(administrator=True)
@app_commands.choices(status=[
    app_commands.Choice(name="فتح التقديم (Open)", value=1),
    app_commands.Choice(name="إغلاق التقديم (Closed)", value=0)
])
async def hr_toggle(interaction: discord.Interaction, status: app_commands.Choice[int]):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE config SET is_open = ? WHERE guild_id = ?", (status.value, interaction.guild.id))
    conn.commit()
    conn.close()
    await interaction.response.send_message(f"✅ تم تحديث حالة التقديم إلى: **{status.name}**", ephemeral=True)

@bot.tree.command(name="addblockrole", description="إضافة رتبة مفصول من الإدارة لتحويل أصحابها لموافقة الإدارة العليا")
@app_commands.checks.has_permissions(administrator=True)
async def addblockrole(interaction: discord.Interaction, role: discord.Role):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO blocked_roles (guild_id, role_id) VALUES (?, ?)", (interaction.guild.id, role.id))
    
    count = 0
    for member in role.members:
        c.execute(
            "INSERT OR IGNORE INTO blacklist (guild_id, user_id, reason, timestamp) VALUES (?, ?, ?, ?)",
            (interaction.guild.id, member.id, f"حامل رتبة ({role.name})", int(time.time()))
        )
        count += 1
        
    conn.commit()
    conn.close()
    await interaction.response.send_message(
        f"✅ تم ربط رتبة {role.mention} بنظام الاستئذان والمراجعة، وتم تسجيل **{count}** عضو يحملونها حالياً.",
        ephemeral=True
    )

@bot.tree.command(name="unblacklist", description="إزالة عضو من القائمة السوداء الدائمة والسماح له بالتقديم مباشرة")
@app_commands.checks.has_permissions(administrator=True)
async def unblacklist(interaction: discord.Interaction, user: discord.User):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM blacklist WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, user.id))
    conn.commit()
    conn.close()
    await interaction.response.send_message(f"✅ تم رفع القيد الإداري عن {user.mention} (`{user.id}`).", ephemeral=True)

@bot.tree.command(name="addquestion", description="إضافة سؤال جديد إلى بنك أسئلة المقابلة")
@app_commands.checks.has_permissions(administrator=True)
@app_commands.choices(correct=[
    app_commands.Choice(name="الخيار أ", value="A"),
    app_commands.Choice(name="الخيار ب", value="B"),
    app_commands.Choice(name="الخيار ج", value="C"),
    app_commands.Choice(name="الخيار د", value="D")
])
async def addquestion(
    interaction: discord.Interaction,
    question: str,
    opt_a: str,
    opt_b: str,
    opt_c: str,
    opt_d: str,
    correct: app_commands.Choice[str]
):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO questions (guild_id, question, opt_a, opt_b, opt_c, opt_d, correct) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (interaction.guild.id, question, opt_a, opt_b, opt_c, opt_d, correct.value)
    )
    conn.commit()
    conn.close()
    await interaction.response.send_message(f"✅ تم إضافة السؤال بنجاح إلى بنك الأسئلة (الإجابة الصحيحة: **{correct.name}**).", ephemeral=True)

@bot.tree.command(name="resetcooldown", description="إلغاء فترة الانتظار لعضو رسب في المقابلة")
@app_commands.checks.has_permissions(administrator=True)
async def resetcooldown(interaction: discord.Interaction, member: discord.Member):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM cooldowns WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, member.id))
    conn.commit()
    conn.close()
    await interaction.response.send_message(f"✅ تم تصفير الكولداون للعضو {member.mention}.", ephemeral=True)

@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message("❌ هذا الأمر مخصص للإدارة العليا (Administrator) فقط.", ephemeral=True)
    else:
        if not interaction.response.is_done():
            await interaction.response.send_message(f"⚠️ حدث خطأ غير متوقع: `{error}`", ephemeral=True)

if __name__ == "__main__":
    token = os.getenv("TOKEN")
    if not token:
        raise RuntimeError("❌ متغير TOKEN غير موجود في إعدادات Variables على Railway!")
    bot.run(token)
