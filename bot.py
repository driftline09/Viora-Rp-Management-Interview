import os
import time
import random
import asyncio
import sqlite3
import discord
from discord.ext import commands
from discord import app_commands

DB_PATH = "hr_system.db"

DEFAULT_ADMIN_RULES = (
    "1️⃣ الالتزام بالعدل والحيادية التامة وعدم التفرقة بين الأعضاء أو الأصدقاء.\n"
    "2️⃣ عدم استغلال الصلاحيات الإدارية لأغراض شخصية أو للمزح.\n"
    "3️⃣ الحفاظ على سرية نقاشات وقرارات الإدارة وعدم تسريبها.\n"
    "4️⃣ احترام جميع الأعضاء والتعامل مع التذاكر والمشاكل بهدوء واحترافية.\n"
    "5️⃣ التواجد المستمر وتنفيذ توجيهات الإدارة العليا."
)


# ==========================================
# 1. تهيئة قاعدة البيانات والترحيل التلقائي
# ==========================================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS config (
            guild_id INTEGER PRIMARY KEY,
            candidate_role_id INTEGER,
            interviewer_role_id INTEGER,
            staff_role_id INTEGER,
            interview_alerts_channel_id INTEGER,
            interview_channel_id INTEGER,
            final_review_channel_id INTEGER,
            log_channel_id INTEGER,
            appeal_channel_id INTEGER,
            waiting_vc_id INTEGER,
            pass_score INTEGER DEFAULT 80,
            cooldown_days INTEGER DEFAULT 1,
            num_questions INTEGER DEFAULT 6,
            question_time INTEGER DEFAULT 30,
            use_default_questions INTEGER DEFAULT 1,
            admin_rules TEXT,
            is_open INTEGER DEFAULT 1
        )
    """)

    c.execute("PRAGMA table_info(config)")
    existing_cols = {r[1] for r in c.fetchall()}
    migrations = {
        "interviewer_role_id": "INTEGER",
        "interview_alerts_channel_id": "INTEGER",
        "final_review_channel_id": "INTEGER",
        "appeal_channel_id": "INTEGER",
        "question_time": "INTEGER DEFAULT 30",
        "use_default_questions": "INTEGER DEFAULT 1",
        "admin_rules": "TEXT",
    }
    for col, col_type in migrations.items():
        if col not in existing_cols:
            c.execute(f"ALTER TABLE config ADD COLUMN {col} {col_type}")

    c.execute("CREATE TABLE IF NOT EXISTS blocked_roles (guild_id INTEGER, role_id INTEGER, PRIMARY KEY (guild_id, role_id))")
    c.execute("CREATE TABLE IF NOT EXISTS blacklist (guild_id INTEGER, user_id INTEGER, reason TEXT, timestamp INTEGER, PRIMARY KEY (guild_id, user_id))")
    c.execute("CREATE TABLE IF NOT EXISTS pending_appeals (message_id INTEGER PRIMARY KEY, guild_id INTEGER, user_id INTEGER, name TEXT, age TEXT, exp TEXT, hours TEXT, reason TEXT, created_at INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS cooldowns (guild_id INTEGER, user_id INTEGER, expires_at INTEGER, PRIMARY KEY (guild_id, user_id))")
    c.execute("CREATE TABLE IF NOT EXISTS questions (id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, question TEXT, opt_a TEXT, opt_b TEXT, opt_c TEXT, opt_d TEXT, correct TEXT)")

    c.execute("""
        CREATE TABLE IF NOT EXISTS active_applications (
            guild_id INTEGER,
            user_id INTEGER,
            name TEXT,
            age TEXT,
            exp TEXT,
            hours TEXT,
            in_interview INTEGER DEFAULT 0,
            alert_message_id INTEGER,
            thread_id INTEGER,
            interviewer_id INTEGER,
            PRIMARY KEY (guild_id, user_id)
        )
    """)
    c.execute("PRAGMA table_info(active_applications)")
    app_cols = {r[1] for r in c.fetchall()}
    for col, col_type in {"alert_message_id": "INTEGER", "thread_id": "INTEGER", "interviewer_id": "INTEGER"}.items():
        if col not in app_cols:
            c.execute(f"ALTER TABLE active_applications ADD COLUMN {col} {col_type}")

    c.execute("""
        CREATE TABLE IF NOT EXISTS pending_final_approvals (
            message_id INTEGER PRIMARY KEY,
            guild_id INTEGER,
            user_id INTEGER,
            interviewer_id INTEGER,
            name TEXT,
            age TEXT,
            exp TEXT,
            hours TEXT,
            score INTEGER,
            correct_count INTEGER,
            total_q INTEGER,
            selected_role_ids TEXT,
            created_at INTEGER
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS interview_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            user_id INTEGER,
            username TEXT,
            score INTEGER,
            correct_count INTEGER,
            total_q INTEGER,
            passed INTEGER,
            timestamp INTEGER
        )
    """)

    # إعادة تهيئة أي اختبار انقطع بسبب إعادة تشغيل البوت
    c.execute("UPDATE active_applications SET in_interview = 0 WHERE in_interview = 1")

    c.execute("SELECT COUNT(*) FROM questions WHERE guild_id = 0")
    if c.fetchone()[0] == 0:
        defaults = [
            (0, "دخل عضو شات عام وبدأ يسب ويثير الفتنة بين الأعضاء، ما هو التصرف الإداري الصحيح؟", "أسبه وأطرده فوراً بدون دليل", "أحذف الرسائل، أعطيه ميوت حسب القوانين، وأوثق الدليل", "أتجاهله لين يهدأ من نفسه", "أقفل السيرفر بالكامل", "B"),
            (0, "صديقك المقرب في السيرفر خالف قانوناً واضحاً وطلب منك تمشي له الموضوع، ماذا تفعل؟", "أمشي له الموضوع هالمرة بس", "أطبق عليه القانون مثل أي عضو آخر بكل حيادية", "أعطيه رتبة إدارة عشان ما يتعاقب", "أحذف الشات عشان محد ينتبه", "B"),
            (0, "واجهتك مشكلة تقنية أو تكت معقد وما عرفت تحله، وش التصرف السليم؟", "أقفل التكت بوجه العضو", "أفتي من راسي بأي جواب", "أرفع التكت للإدارة الأعلى مني وأطلب مساندتهم", "أطلع من السيرفر", "C"),
            (0, "متى يحق للإداري استخدام صلاحياته (مثل السحب أو الباند)؟", "في أي وقت للمزح مع الشباب", "فقط عند وجود مخالفة مثبتة أو حاجة رسمية للعمل الإداري", "إذا زعل من عضو في لعبة", "عشان يستعرض قدام الأعضاء", "B"),
            (0, "عضو فتح تكت وهو معصب ويتكلم بأسلوب حاد، كيف تتعامل معه؟", "أرد عليه بنفس عصبيته", "أمتص غضبه بهدوء واحترام وأسمع مشكلته للنهاية", "أعطيه باند نهائي فوراً", "أترك التكت مفتوح بدون رد أيام", "B"),
            (0, "اكتشفت ثغرة أو خطأ في صلاحيات الرتب بالسيرفر، ما هو واجبك؟", "أستغلها وأعطي نفسي رتب", "أعلم أصحابي يجربونها", "أبلغ الإدارة العليا فوراً في الخاص بشكل سري", "أنشرها في الشات العام", "C"),
            (0, "ما هي أهم صفة يجب أن يتحلى بها الإداري الناجح؟", "التكبر على الأعضاء", "العدل، الصبر، وحفظ أسرار الإدارة", "التواجد ساعة بالشهر", "الفزعة للأصدقاء على حساب القوانين", "B"),
            (0, "إذا تم قبولك في الإدارة، هل يحق لك نشر نقاشات رومات الإدارة للعامة؟", "نعم، عادي كلنا واحد", "لا، تعتبر خيانة للأمانة وتعرضني للفصل والبلاك ليست", "فقط لأقرب صديق لي", "نعم إذا كانت أخبار حلوة", "B"),
        ]
        c.executemany("INSERT INTO questions (guild_id, question, opt_a, opt_b, opt_c, opt_d, correct) VALUES (?, ?, ?, ?, ?, ?, ?)", defaults)
    conn.commit()
    conn.close()


def ensure_config(guild_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT OR IGNORE INTO config (guild_id, pass_score, cooldown_days, num_questions, question_time, use_default_questions, admin_rules, is_open) VALUES (?, 80, 1, 6, 30, 1, ?, 1)",
        (guild_id, DEFAULT_ADMIN_RULES),
    )
    conn.commit()
    conn.close()


def get_config(guild_id: int) -> dict:
    ensure_config(guild_id)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM config WHERE guild_id = ?", (guild_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else {}


def is_interviewer_or_admin(member: discord.Member, cfg: dict) -> bool:
    if member.guild_permissions.administrator:
        return True
    int_role_id = cfg.get("interviewer_role_id")
    if int_role_id and any(r.id == int_role_id for r in member.roles):
        return True
    return False


def is_user_dismissed(guild: discord.Guild, member: discord.Member):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT role_id FROM blocked_roles WHERE guild_id = ?", (guild.id,))
    blocked_ids = {r[0] for r in c.fetchall()}
    for role in member.roles:
        if role.id in blocked_ids:
            reason = f"حامل رتبة ({role.name})"
            c.execute(
                "INSERT OR REPLACE INTO blacklist (guild_id, user_id, reason, timestamp) VALUES (?, ?, ?, ?)",
                (guild.id, member.id, reason, int(time.time())),
            )
            conn.commit()
            conn.close()
            return True, reason
    c.execute("SELECT reason FROM blacklist WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
    bl_row = c.fetchone()
    conn.close()
    return (True, bl_row[0]) if bl_row else (False, None)


def check_role_hierarchy_warning(guild: discord.Guild, role: discord.Role) -> str:
    if not guild.me:
        return ""
    if role.managed:
        return "\n⚠️ **تنبيه:** هذه الرتبة تابعة لبوت/تكامل ولا يمكن تسليمها يدوياً!"
    if role.position >= guild.me.top_role.position:
        return f"\n⚠️ **تنبيه هام:** رتبة البوت ({guild.me.top_role.mention}) أقل من {role.mention}! ارفع رتبة البوت فوقها في إعدادات السيرفر عشان يقدر يتعامل معها."
    return ""


async def refresh_main_panel(guild: discord.Guild, panel_msg: discord.Message | None):
    if not panel_msg:
        return
    try:
        await panel_msg.edit(embed=build_admin_panel_embed(guild), view=AdminControlPanelView())
    except discord.HTTPException:
        pass


def build_admin_panel_embed(guild: discord.Guild) -> discord.Embed:
    cfg = get_config(guild.id)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT role_id FROM blocked_roles WHERE guild_id = ?", (guild.id,))
    blocked_roles = [f"<@&{r[0]}>" for r in c.fetchall()]
    c.execute("SELECT COUNT(*) FROM questions WHERE guild_id = ?", (guild.id,))
    custom_q = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM blacklist WHERE guild_id = ?", (guild.id,))
    bl_count = c.fetchone()[0]
    c.execute("SELECT COUNT(*), COALESCE(SUM(passed), 0) FROM interview_history WHERE guild_id = ?", (guild.id,))
    total_apps, passed_apps = c.fetchone()
    conn.close()

    status_txt = "🟢 مفتوح حالياً" if cfg.get("is_open", 1) == 1 else "🔴 مغلق حالياً"
    cand = f"<@&{cfg['candidate_role_id']}>" if cfg.get("candidate_role_id") else "➖ اختياري"
    int_role = f"<@&{cfg['interviewer_role_id']}>" if cfg.get("interviewer_role_id") else "⚠️ غير محدد"
    blk = " ، ".join(blocked_roles) if blocked_roles else "➖ غير محدد"

    alert_ch = f"<#{cfg['interview_alerts_channel_id']}>" if cfg.get("interview_alerts_channel_id") else "⚠️ غير محدد (مطلوب)"
    test_ch = f"<#{cfg['interview_channel_id']}>" if cfg.get("interview_channel_id") else "⚠️ غير محدد (مطلوب)"
    final_ch = f"<#{cfg['final_review_channel_id']}>" if cfg.get("final_review_channel_id") else "⚠️ غير محدد (مطلوب)"
    log_ch = f"<#{cfg['log_channel_id']}>" if cfg.get("log_channel_id") else "➖ غير محدد"
    app_ch = f"<#{cfg['appeal_channel_id']}>" if cfg.get("appeal_channel_id") else (log_ch if cfg.get("log_channel_id") else "➖ غير محدد")
    vc_ch = f"<#{cfg['waiting_vc_id']}>" if cfg.get("waiting_vc_id") else "➖ غير محدد"
    q_mode = "مخصصة + افتراضية" if cfg.get("use_default_questions", 1) == 1 else "مخصصة فقط"

    embed = discord.Embed(
        title="🎛️ لوحة تحكم الإدارة العليا — نظام التوظيف والإنترفيو المتكامل",
        description="نظام المقابلات الميدانية: تقديم ➔ استلام الإنترفيو وشير سكرين ➔ اختبار البوت ➔ تحقق اللعبة وتحديد الرتب ➔ القبول النهائي.",
        color=discord.Color.from_rgb(43, 45, 49),
    )
    embed.add_field(
        name="🎖️ الرتب المعتمدة",
        value=f"• **رتبة المرشح (انتظار):** {cand}\n• **رتبة فريق الإنترفيو:** {int_role}\n• **رتبة المفصولين:** {blk}",
        inline=True,
    )
    embed.add_field(
        name="📺 الرومات المربوطة",
        value=(
            f"• **تنبيهات التقديم (للإنترفيو):** {alert_ch}\n"
            f"• **غرف الاختبارات السرية:** {test_ch}\n"
            f"• **الاعتماد وتحديد الرتب:** {final_ch}\n"
            f"• **السجلات:** {log_ch} | **المفصولين:** {app_ch}\n"
            f"• **الانتظار الصوتي:** {vc_ch}"
        ),
        inline=True,
    )
    embed.add_field(
        name="⚙️ إعدادات الاختبار والإحصائيات",
        value=(
            f"• **حالة البوابة:** {status_txt} | **نسبة النجاح:** `{cfg.get('pass_score', 80)}%`\n"
            f"• **الأسئلة:** `{cfg.get('num_questions', 6)}` | **وقت السؤال:** `{cfg.get('question_time', 30)}ث` | **الإعادة:** `{cfg.get('cooldown_days', 1)}` يوم\n"
            f"• **الأسئلة المخصصة:** `{custom_q}` (`{q_mode}`) | **البلاك ليست:** `{bl_count}` | **المختبرين:** `{total_apps}`"
        ),
        inline=False,
    )
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.set_footer(text=f"{guild.name} • نظام الإنترفيو والاعتماد اليدوي")
    return embed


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
        self.add_view(InterviewClaimView())
        self.add_view(StartTestButtonView())
        self.add_view(FinalApprovalView())
        self.add_view(AppealDecisionView())
        self.add_view(AdminControlPanelView())
        await self.tree.sync()
        print("✅ تم تشغيل نظام الإنترفيو والتوظيف المتكامل بنجاح!")


bot = HRBot()


# ==========================================
# 2. إعدادات الرتب في لوحة التحكم
# ==========================================
class CandidateRoleSelect(discord.ui.RoleSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="1️⃣ اختر رتبة المرشح (تُعطى مؤقتاً أثناء المراجعة والاختبار)", min_values=1, max_values=1, row=0)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        role = self.values[0]
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET candidate_role_id = ? WHERE guild_id = ?", (role.id, interaction.guild.id))
        conn.commit()
        conn.close()
        warn = check_role_hierarchy_warning(interaction.guild, role)
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"✅ تم تعيين **رتبة المرشح** إلى {role.mention}.{warn}", ephemeral=True)


class InterviewerRoleSelect(discord.ui.RoleSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="2️⃣ اختر رتبة فريق الإنترفيو (يُمنشنون ويحق لهم الاستلام والاعتماد)", min_values=1, max_values=1, row=1)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        role = self.values[0]
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET interviewer_role_id = ? WHERE guild_id = ?", (role.id, interaction.guild.id))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"✅ تم تعيين **رتبة فريق الإنترفيو** إلى {role.mention}.", ephemeral=True)


class BlockedRoleSelect(discord.ui.RoleSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="3️⃣ اختر رتبة مفصول من الإدارة (تُضاف لقائمة الحظر)", min_values=1, max_values=1, row=2)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        role = self.values[0]
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO blocked_roles (guild_id, role_id) VALUES (?, ?)", (interaction.guild.id, role.id))
        count = 0
        for m in role.members:
            c.execute(
                "INSERT OR IGNORE INTO blacklist (guild_id, user_id, reason, timestamp) VALUES (?, ?, ?, ?)",
                (interaction.guild.id, m.id, f"حامل رتبة ({role.name})", int(time.time())),
            )
            count += 1
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"✅ تم اعتماد {role.mention} كرتبة مفصولين وتسجيل **{count}** عضو يحملونها.", ephemeral=True)


class RolesSetupView(discord.ui.View):
    def __init__(self, panel_msg: discord.Message | None = None):
        super().__init__(timeout=180)
        self.panel_msg = panel_msg
        self.add_item(CandidateRoleSelect(panel_msg))
        self.add_item(InterviewerRoleSelect(panel_msg))
        self.add_item(BlockedRoleSelect(panel_msg))

    @discord.ui.button(label="إلغاء رتبة المرشح", style=discord.ButtonStyle.secondary, emoji="➖", row=3)
    async def clear_candidate(self, interaction: discord.Interaction, button: discord.ui.Button):
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET candidate_role_id = NULL WHERE guild_id = ?", (interaction.guild.id,))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message("✅ تم إلغاء رتبة المرشح.", ephemeral=True)

    @discord.ui.button(label="مسح رتب المفصولين", style=discord.ButtonStyle.danger, emoji="🗑️", row=3)
    async def clear_blocked(self, interaction: discord.Interaction, button: discord.ui.Button):
        conn = sqlite3.connect(DB_PATH)
        conn.execute("DELETE FROM blocked_roles WHERE guild_id = ?", (interaction.guild.id,))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message("🗑️ تم مسح جميع رتب المفصولين المربوطة.", ephemeral=True)


# ==========================================
# 3. إعدادات الرومات في لوحة التحكم
# ==========================================
class AlertChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="1️⃣ روم تنبيهات التقديم للإنترفيو (يصل فيه الطلب الجديد)", channel_types=[discord.ChannelType.text], min_values=1, max_values=1, row=0)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET interview_alerts_channel_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"✅ تم تعيين **روم تنبيهات الإنترفيو** إلى <#{self.values[0].id}>.", ephemeral=True)


class TestThreadChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="2️⃣ روم الاختبارات السرية (يُفتح فيه ثريد حل الأسئلة)", channel_types=[discord.ChannelType.text], min_values=1, max_values=1, row=1)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET interview_channel_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"✅ تم تعيين **روم الاختبارات السرية** إلى <#{self.values[0].id}>.", ephemeral=True)


class FinalReviewChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="3️⃣ روم الاعتماد وتحديد الرتب (تصل فيه نتيجة الناجح)", channel_types=[discord.ChannelType.text], min_values=1, max_values=1, row=2)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET final_review_channel_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"✅ تم تعيين **روم الاعتماد وتحديد الرتب** إلى <#{self.values[0].id}>.", ephemeral=True)


class LogChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="4️⃣ روم السجلات والتقارير العامة", channel_types=[discord.ChannelType.text], min_values=1, max_values=1, row=3)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET log_channel_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"✅ تم تعيين **روم السجلات** إلى <#{self.values[0].id}>.", ephemeral=True)


class AppealChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="اختر روم تصويت المفصولين من الإدارة...", channel_types=[discord.ChannelType.text], min_values=1, max_values=1, row=0)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET appeal_channel_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"✅ تم تعيين **روم تصويت المفصولين** إلى <#{self.values[0].id}>.", ephemeral=True)


class WaitingVCSelect(discord.ui.ChannelSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="اختر روم الانتظار الصوتي للإنترفيو...", channel_types=[discord.ChannelType.voice], min_values=1, max_values=1, row=1)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET waiting_vc_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"✅ تم تعيين **روم الانتظار الصوتي** إلى <#{self.values[0].id}>.", ephemeral=True)


class ExtraChannelsView(discord.ui.View):
    def __init__(self, panel_msg: discord.Message | None = None):
        super().__init__(timeout=180)
        self.add_item(AppealChannelSelect(panel_msg))
        self.add_item(WaitingVCSelect(panel_msg))


class ChannelsSetupView(discord.ui.View):
    def __init__(self, panel_msg: discord.Message | None = None):
        super().__init__(timeout=180)
        self.panel_msg = panel_msg
        self.add_item(AlertChannelSelect(panel_msg))
        self.add_item(TestThreadChannelSelect(panel_msg))
        self.add_item(FinalReviewChannelSelect(panel_msg))
        self.add_item(LogChannelSelect(panel_msg))

    @discord.ui.button(label="إعداد روم الانتظار الصوتي وروم المفصولين", style=discord.ButtonStyle.secondary, emoji="🔊", row=4)
    async def extra_channels(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🔊 **إعدادات الرومات الإضافية:**", view=ExtraChannelsView(self.panel_msg), ephemeral=True)


# ==========================================
# 4. إعدادات الاختبار وقوانين الإدارة
# ==========================================
class ExamSettingsModal(discord.ui.Modal, title="ضبط إعدادات الاختبار ومدة الإعادة"):
    def __init__(self, cfg: dict, panel_msg: discord.Message | None = None):
        super().__init__()
        self.panel_msg = panel_msg
        self.p_score = discord.ui.TextInput(label="نسبة النجاح المئوية (1 إلى 100)", default=str(cfg.get("pass_score", 80)), max_length=3, required=True)
        self.n_q = discord.ui.TextInput(label="عدد الأسئلة في كل اختبار (1 إلى 20)", default=str(cfg.get("num_questions", 6)), max_length=2, required=True)
        self.q_time = discord.ui.TextInput(label="وقت الإجابة لكل سؤال بالثواني (10 إلى 120)", default=str(cfg.get("question_time", 30)), max_length=3, required=True)
        self.cd = discord.ui.TextInput(label="إعادة المحاولة بعد الرسوب بالأيام (0 = فوري)", default=str(cfg.get("cooldown_days", 1)), max_length=3, required=True)
        self.add_item(self.p_score)
        self.add_item(self.n_q)
        self.add_item(self.q_time)
        self.add_item(self.cd)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            ps = max(1, min(100, int(self.p_score.value.strip())))
            nq = max(1, min(20, int(self.n_q.value.strip())))
            qt = max(10, min(120, int(self.q_time.value.strip())))
            cd = max(0, int(self.cd.value.strip()))
        except ValueError:
            return await interaction.response.send_message("❌ يرجى إدخال أرقام صحيحة فقط.", ephemeral=True)

        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "UPDATE config SET pass_score = ?, num_questions = ?, question_time = ?, cooldown_days = ? WHERE guild_id = ?",
            (ps, nq, qt, cd, interaction.guild.id),
        )
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(
            f"✅ تم الحفظ: نسبة النجاح `{ps}%` | الأسئلة `{nq}` | وقت السؤال `{qt}ث` | إعادة المحاولة بعد `{cd}` يوم.",
            ephemeral=True,
        )


class AdminRulesModal(discord.ui.Modal, title="تعديل قوانين الإدارة (رسالة القبول النهائي)"):
    def __init__(self, current_rules: str):
        super().__init__()
        self.rules_input = discord.ui.TextInput(
            label="قوانين الإدارة (تُرسل للمقبول نهائياً في الخاص)",
            style=discord.TextStyle.paragraph,
            default=current_rules[:1800] if current_rules else DEFAULT_ADMIN_RULES,
            max_length=1800,
            required=True,
        )
        self.add_item(self.rules_input)

    async def on_submit(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET admin_rules = ? WHERE guild_id = ?", (self.rules_input.value.strip(), interaction.guild.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message("✅ **تم تحديث قوانين الإدارة بنجاح!** ستُرسل تلقائياً لأي عضو يتم قبوله نهائياً.", ephemeral=True)


# ==========================================
# 5. نشر لوحة التقديم للأعضاء
# ==========================================
class DeployPanelChannelSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="اختر الروم الذي تريد نشر لوحة التقديم فيه...", channel_types=[discord.ChannelType.text], min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        cfg = get_config(interaction.guild.id)
        missing = []
        if not cfg.get("interview_alerts_channel_id"):
            missing.append("• روم تنبيهات التقديم للإنترفيو")
        if not cfg.get("interview_channel_id"):
            missing.append("• روم الاختبارات السرية")
        if not cfg.get("final_review_channel_id"):
            missing.append("• روم الاعتماد وتحديد الرتب")

        if missing:
            return await interaction.response.send_message(
                "❌ **لا يمكن نشر لوحة التقديم قبل تحديد الرومات الأساسية:**\n" + "\n".join(missing),
                ephemeral=True,
            )

        target = interaction.guild.get_channel(self.values[0].id)
        if not target:
            return await interaction.response.send_message("❌ تعذر الوصول للروم.", ephemeral=True)

        vc_line = f" (تفضل بالدخول إلى <#{cfg['waiting_vc_id']}> بعد التقديم)" if cfg.get("waiting_vc_id") else ""
        embed = discord.Embed(
            title="🛡️ بوابة التوظيف والمقابلات الإدارية",
            description=(
                "نرحب بالكفاءات الراغبة في الانضمام إلى طاقم الإدارة والمساهمة في تطوير المجتمع.\n\n"
                "⚙️ **خطوات التقديم والمقابلة:**\n"
                "1️⃣ اضغط على زر **التقديم على الإدارة** بالأسفل وعبّئ بياناتك.\n"
                f"2️⃣ سيصل طلبك لفريق الإنترفيو للمراجعة{vc_line}.\n"
                "3️⃣ سيتواصل معك مسؤول الإنترفيو لفتح **شير سكرين** وحل اختبار البوت.\n"
                "4️⃣ بعد اجتياز الاختبار والتحقق من حسابك في اللعبة، يتم اعتماد قبولك النهائي ومنحك رتبك.\n\n"
                "⚠️ *ملاحظة: المفصولون من الإدارة سابقاً يُرفع طلبهم للإدارة العليا للمراجعة أولاً.*"
            ),
            color=discord.Color.blue(),
        )
        if interaction.guild.icon:
            embed.set_thumbnail(url=interaction.guild.icon.url)
        embed.set_footer(text=f"{interaction.guild.name} • بوابة التوظيف والإنترفيو")
        await target.send(embed=embed, view=ApplyPanelView())
        await interaction.response.send_message(f"✅ تم نشر لوحة التقديم في {target.mention} بنجاح.", ephemeral=True)


class DeployPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=120)
        self.add_item(DeployPanelChannelSelect())


# ==========================================
# 6. إدارة بنك الأسئلة
# ==========================================
class CorrectAnswerSelectView(discord.ui.View):
    def __init__(self, guild_id: int, q: str, a: str, b: str, c: str, d: str, panel_msg: discord.Message | None):
        super().__init__(timeout=120)
        self.data = (guild_id, q, a, b, c, d)
        self.panel_msg = panel_msg

    async def save_q(self, interaction: discord.Interaction, letter: str, label_ar: str):
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "INSERT INTO questions (guild_id, question, opt_a, opt_b, opt_c, opt_d, correct) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (*self.data, letter),
        )
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.edit_message(
            content=f"✅ **تم حفظ السؤال بنجاح!**\n• السؤال: {self.data[1]}\n• الإجابة الصحيحة: **{label_ar}**",
            view=None,
        )

    @discord.ui.button(label="الصحيح: أ", style=discord.ButtonStyle.success)
    async def ca(self, i: discord.Interaction, b: discord.ui.Button):
        await self.save_q(i, "A", f"أ ({self.data[2]})")

    @discord.ui.button(label="الصحيح: ب", style=discord.ButtonStyle.success)
    async def cb(self, i: discord.Interaction, b: discord.ui.Button):
        await self.save_q(i, "B", f"ب ({self.data[3]})")

    @discord.ui.button(label="الصحيح: ج", style=discord.ButtonStyle.success)
    async def cc(self, i: discord.Interaction, b: discord.ui.Button):
        await self.save_q(i, "C", f"ج ({self.data[4]})")

    @discord.ui.button(label="الصحيح: د", style=discord.ButtonStyle.success)
    async def cd(self, i: discord.Interaction, b: discord.ui.Button):
        await self.save_q(i, "D", f"د ({self.data[5]})")


class AddQuestionModal(discord.ui.Modal, title="إضافة سؤال جديد لبنك المقابلة"):
    def __init__(self, panel_msg: discord.Message | None = None):
        super().__init__()
        self.panel_msg = panel_msg

    q_text = discord.ui.TextInput(label="نص السؤال", placeholder="اكتب السؤال هنا...", max_length=250, required=True)
    opt_a = discord.ui.TextInput(label="الخيار أ", max_length=100, required=True)
    opt_b = discord.ui.TextInput(label="الخيار ب", max_length=100, required=True)
    opt_c = discord.ui.TextInput(label="الخيار ج", max_length=100, required=True)
    opt_d = discord.ui.TextInput(label="الخيار د", max_length=100, required=True)

    async def on_submit(self, interaction: discord.Interaction):
        view = CorrectAnswerSelectView(
            interaction.guild.id, self.q_text.value, self.opt_a.value, self.opt_b.value, self.opt_c.value, self.opt_d.value, self.panel_msg
        )
        await interaction.response.send_message(
            f"📝 **اختر الإجابة الصحيحة لإتمام الحفظ:**\n**السؤال:** {self.q_text.value}",
            view=view,
            ephemeral=True,
        )


class DeleteQuestionSelect(discord.ui.Select):
    def __init__(self, rows: list, panel_msg: discord.Message | None):
        self.panel_msg = panel_msg
        opts = [
            discord.SelectOption(label=f"حذف سؤال #{r['id']}", description=r["question"][:90], value=str(r["id"]), emoji="🗑️")
            for r in rows[:25]
        ]
        super().__init__(placeholder="اختر سؤالاً مخصصاً لحذفه من بنك الأسئلة...", options=opts, row=0)

    async def callback(self, interaction: discord.Interaction):
        qid = int(self.values[0])
        conn = sqlite3.connect(DB_PATH)
        conn.execute("DELETE FROM questions WHERE id = ? AND guild_id = ?", (qid, interaction.guild.id))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"🗑️ تم حذف السؤال رقم `#{qid}`.", ephemeral=True)


class QuestionsManageView(discord.ui.View):
    def __init__(self, guild_id: int, panel_msg: discord.Message | None = None):
        super().__init__(timeout=180)
        self.panel_msg = panel_msg
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute("SELECT id, question FROM questions WHERE guild_id = ? ORDER BY id DESC LIMIT 25", (guild_id,)).fetchall()]
        conn.close()
        if rows:
            self.add_item(DeleteQuestionSelect(rows, panel_msg))

    @discord.ui.button(label="إضافة سؤال جديد", style=discord.ButtonStyle.success, emoji="➕", row=1)
    async def add_q(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AddQuestionModal(self.panel_msg))

    @discord.ui.button(label="عرض جميع الأسئلة", style=discord.ButtonStyle.primary, emoji="📖", row=1)
    async def list_q(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = get_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        custom_rows = [dict(r) for r in conn.execute("SELECT * FROM questions WHERE guild_id = ? ORDER BY id ASC", (interaction.guild.id,)).fetchall()]
        default_rows = [dict(r) for r in conn.execute("SELECT * FROM questions WHERE guild_id = 0 ORDER BY id ASC").fetchall()]
        conn.close()

        lines = []
        if custom_rows:
            lines.append("**📌 الأسئلة المخصصة للسيرفر:**")
            for r in custom_rows[:15]:
                lines.append(f"`#{r['id']}` {r['question']} *(الصحيح: {r['correct']})*")
        if cfg.get("use_default_questions", 1) == 1:
            lines.append("\n**📚 الأسئلة الافتراضية المفعلة:**")
            for idx, r in enumerate(default_rows, 1):
                lines.append(f"`افتراضي {idx}` {r['question']} *(الصحيح: {r['correct']})*")

        text = "\n".join(lines) if lines else "⚠️ لا توجد أي أسئلة مفعلة حالياً!"
        await interaction.response.send_message(text[:1950], ephemeral=True)

    @discord.ui.button(label="تبديل الأسئلة الافتراضية", style=discord.ButtonStyle.secondary, emoji="🔀", row=1)
    async def toggle_defaults(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = get_config(interaction.guild.id)
        new_val = 0 if cfg.get("use_default_questions", 1) == 1 else 1
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET use_default_questions = ? WHERE guild_id = ?", (new_val, interaction.guild.id))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        msg = "✅ تم تفعيل دمج الأسئلة الافتراضية مع المخصصة." if new_val == 1 else "✅ تم إيقاف الأسئلة الافتراضية؛ سيعتمد الاختبار على أسئلتك المخصصة فقط."
        await interaction.response.send_message(msg, ephemeral=True)


# ==========================================
# 7. إدارة المتقدمين والبلاك ليست
# ==========================================
class ManualBlacklistModal(discord.ui.Modal, title="إضافة عضو للبلاك ليست الإداري"):
    def __init__(self, target_user: discord.User | discord.Member, panel_msg: discord.Message | None):
        super().__init__()
        self.target_user = target_user
        self.panel_msg = panel_msg
        self.reason_input = discord.ui.TextInput(
            label="سبب التقييد / الفصل من الإدارة",
            placeholder="مثال: مخالفة قوانين الإدارة أو استغلال الصلاحيات",
            max_length=150,
            required=True,
        )
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction):
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "INSERT OR REPLACE INTO blacklist (guild_id, user_id, reason, timestamp) VALUES (?, ?, ?, ?)",
            (interaction.guild.id, self.target_user.id, self.reason_input.value.strip(), int(time.time())),
        )
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(
            f"🚫 تم تسجيل {self.target_user.mention} في البلاك ليست الإداري.\n• **السبب:** {self.reason_input.value.strip()}",
            ephemeral=True,
        )


class AddBlacklistUserSelect(discord.ui.UserSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="1️⃣ اختر عضواً لإضافته للبلاك ليست الإداري...", min_values=1, max_values=1, row=0)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(ManualBlacklistModal(self.values[0], self.panel_msg))


class UnblacklistUserSelect(discord.ui.UserSelect):
    def __init__(self, panel_msg: discord.Message | None):
        super().__init__(placeholder="2️⃣ اختر عضواً لإزالته من البلاك ليست الإداري...", min_values=1, max_values=1, row=1)
        self.panel_msg = panel_msg

    async def callback(self, interaction: discord.Interaction):
        u = self.values[0]
        conn = sqlite3.connect(DB_PATH)
        conn.execute("DELETE FROM blacklist WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, u.id))
        conn.commit()
        conn.close()
        await refresh_main_panel(interaction.guild, self.panel_msg)
        await interaction.response.send_message(f"✅ تم رفع القيد الإداري وإزالة {u.mention} من البلاك ليست.", ephemeral=True)


class ResetCooldownUserSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="3️⃣ اختر عضواً لتصفير مدة الانتظار وحذف الطلب المعلق...", min_values=1, max_values=1, row=2)

    async def callback(self, interaction: discord.Interaction):
        u = self.values[0]
        conn = sqlite3.connect(DB_PATH)
        conn.execute("DELETE FROM cooldowns WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, u.id))
        conn.execute("DELETE FROM active_applications WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, u.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم تصفير مدة الانتظار وتنظيف أي طلب معلق للعضو {u.mention}.", ephemeral=True)


class InspectUserSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="4️⃣ اختر عضواً لفحص سجله الإداري ونتائج اختباراته...", min_values=1, max_values=1, row=3)

    async def callback(self, interaction: discord.Interaction):
        u = self.values[0]
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        bl = c.execute("SELECT reason, timestamp FROM blacklist WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, u.id)).fetchone()
        cd = c.execute("SELECT expires_at FROM cooldowns WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, u.id)).fetchone()
        hist = c.execute(
            "SELECT score, correct_count, total_q, passed, timestamp FROM interview_history WHERE guild_id = ? AND user_id = ? ORDER BY id DESC LIMIT 5",
            (interaction.guild.id, u.id),
        ).fetchall()
        conn.close()

        bl_txt = f"🚫 **مقيد:** {bl['reason']} (<t:{bl['timestamp']}:R>)" if bl else "✅ سليم (غير مقيد)"
        cd_txt = f"⏳ ينتهي <t:{cd['expires_at']}:R>" if (cd and cd["expires_at"] > int(time.time())) else "✅ متاح للتقديم الآن"
        hist_lines = [
            f"• {'✅ اجتاز' if h['passed'] else '❌ رسب'} — **{h['score']}%** ({h['correct_count']}/{h['total_q']}) — <t:{h['timestamp']}:R>"
            for h in hist
        ]

        emb = discord.Embed(title=f"🔍 السجل الإداري للعضو: {u.display_name}", color=discord.Color.blurple())
        emb.add_field(name="حالة البلاك ليست", value=bl_txt, inline=False)
        emb.add_field(name="حالة التقديم", value=cd_txt, inline=False)
        emb.add_field(name="آخر 5 محاولات اختبار", value="\n".join(hist_lines) if hist_lines else "لا توجد محاولات سابقة.", inline=False)
        await interaction.response.send_message(embed=emb, ephemeral=True)


class UsersManageView(discord.ui.View):
    def __init__(self, panel_msg: discord.Message | None = None):
        super().__init__(timeout=180)
        self.add_item(AddBlacklistUserSelect(panel_msg))
        self.add_item(UnblacklistUserSelect(panel_msg))
        self.add_item(ResetCooldownUserSelect())
        self.add_item(InspectUserSelect())


# ==========================================
# 8. القائمة المنسدلة الرئيسية للإدارة العليا
# ==========================================
class AdminPanelSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="ضبط الرتب (المرشح / فريق الإنترفيو / المفصولين)", description="تحديد رتب المرشح وفريق الإنترفيو والمفصولين من الإدارة", value="setup_roles", emoji="🎖️"),
            discord.SelectOption(label="ضبط الرومات (التنبيهات / الاختبار / الاعتماد)", description="تحديد روم تنبيهات الإنترفيو والاختبارات السرية والاعتماد النهائي", value="setup_channels", emoji="📺"),
            discord.SelectOption(label="إعدادات الاختبار والمؤقت", description="نسبة النجاح، عدد الأسئلة، وقت السؤال، وأيام إعادة المحاولة", value="setup_exam", emoji="⏱️"),
            discord.SelectOption(label="تعديل قوانين الإدارة (رسالة القبول النهائي)", description="كتابة أو تعديل القوانين اللي توصل للمقبول نهائياً في الخاص", value="edit_rules", emoji="📜"),
            discord.SelectOption(label="فتح / إغلاق التقديم على الإدارة", description="تبديل حالة بوابة التقديم بين مفتوح ومغلق فوراً", value="toggle_open", emoji="🔓"),
            discord.SelectOption(label="نشر لوحة التقديم للأعضاء", description="اختيار الروم ونشر رسالة التقديم الرسمية مع الزر", value="deploy_panel", emoji="📢"),
            discord.SelectOption(label="إدارة بنك الأسئلة (إضافة / عرض / حذف)", description="إضافة أسئلة جديدة أو استعراض وحذف الأسئلة الحالية", value="manage_questions", emoji="❓"),
            discord.SelectOption(label="إدارة المتقدمين والبلاك ليست", description="إضافة/فك البلاك ليست، تصفير الوقت، وفحص سجل أي عضو", value="manage_users", emoji="👤"),
            discord.SelectOption(label="تحديث بيانات اللوحة", description="تحديث عرض الإعدادات والإحصائيات الحالية", value="refresh_panel", emoji="🔄"),
        ]
        super().__init__(placeholder="أخـتـار الـقـائـمـة الـمُـنـاسـبـة لـك", min_values=1, max_values=1, options=options, custom_id="hr_admin_panel_select_v4")

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ هذه اللوحة مخصصة للإدارة العليا (Administrator) فقط.", ephemeral=True)

        choice = self.values[0]
        guild = interaction.guild
        panel_msg = interaction.message

        if choice == "setup_roles":
            return await interaction.response.send_message("🎖️ **إعداد الرتب:** اختر الرتب المطلوبة من القوائم أدناه:", view=RolesSetupView(panel_msg), ephemeral=True)
        elif choice == "setup_channels":
            return await interaction.response.send_message("📺 **إعداد الرومات:** اختر الرومات المطلوبة من القوائم أدناه:", view=ChannelsSetupView(panel_msg), ephemeral=True)
        elif choice == "setup_exam":
            cfg = get_config(guild.id)
            return await interaction.response.send_modal(ExamSettingsModal(cfg, panel_msg))
        elif choice == "edit_rules":
            cfg = get_config(guild.id)
            return await interaction.response.send_modal(AdminRulesModal(cfg.get("admin_rules") or DEFAULT_ADMIN_RULES))
        elif choice == "toggle_open":
            cfg = get_config(guild.id)
            new_state = 0 if cfg.get("is_open", 1) == 1 else 1
            conn = sqlite3.connect(DB_PATH)
            conn.execute("UPDATE config SET is_open = ? WHERE guild_id = ?", (new_state, guild.id))
            conn.commit()
            conn.close()
            await refresh_main_panel(guild, panel_msg)
            return await interaction.response.send_message(f"✅ تم تغيير حالة التقديم إلى: **{'🟢 مفتوح الآن' if new_state == 1 else '🔴 مغلق الآن'}**", ephemeral=True)
        elif choice == "deploy_panel":
            return await interaction.response.send_message("📢 **نشر لوحة التقديم:** اختر الروم الذي ستظهر فيه رسالة التقديم:", view=DeployPanelView(), ephemeral=True)
        elif choice == "manage_questions":
            return await interaction.response.send_message("❓ **إدارة بنك الأسئلة:**", view=QuestionsManageView(guild.id, panel_msg), ephemeral=True)
        elif choice == "manage_users":
            return await interaction.response.send_message("👤 **إدارة المتقدمين والبلاك ليست:**", view=UsersManageView(panel_msg), ephemeral=True)
        elif choice == "refresh_panel":
            await refresh_main_panel(guild, panel_msg)
            return await interaction.response.send_message("🔄 تم تحديث بيانات لوحة الإدارة العليا.", ephemeral=True)


class AdminControlPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(AdminPanelSelect())


# ==========================================
# 9. المرحلة الأولى للإنترفيو: استلام المقابلة وفتح الاختبار
# ==========================================
class InitialRejectModal(discord.ui.Modal, title="رفض طلب التقديم مبدئياً"):
    def __init__(self, alert_msg: discord.Message):
        super().__init__()
        self.alert_msg = alert_msg
        self.reason_input = discord.ui.TextInput(label="سبب الرفض", placeholder="مثال: عدم استيفاء الشروط أو عدم التواجد", max_length=200, required=True)
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        cfg = get_config(guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        app_row = c.execute("SELECT * FROM active_applications WHERE alert_message_id = ?", (self.alert_msg.id,)).fetchone()
        if not app_row:
            conn.close()
            return await interaction.response.send_message("⚠️ تم التعامل مع هذا الطلب مسبقاً.", ephemeral=True)

        user_id = app_row["user_id"]
        c.execute("DELETE FROM active_applications WHERE guild_id = ? AND user_id = ?", (guild.id, user_id))
        cd_days = cfg.get("cooldown_days") if cfg.get("cooldown_days") is not None else 1
        exp_at = int(time.time()) + (cd_days * 86400)
        if cd_days > 0:
            c.execute("INSERT OR REPLACE INTO cooldowns (guild_id, user_id, expires_at) VALUES (?, ?, ?)", (guild.id, user_id, exp_at))
        conn.commit()
        conn.close()

        member = guild.get_member(user_id)
        if member:
            cand_role = guild.get_role(cfg["candidate_role_id"]) if cfg.get("candidate_role_id") else None
            if cand_role and cand_role in member.roles:
                try:
                    await member.remove_roles(cand_role, reason="رفض الطلب مبدئياً")
                except discord.HTTPException:
                    pass
            try:
                await member.send(f"❌ **تم رفض طلب تقديمك على الإدارة في {guild.name}.**\n• **السبب:** {self.reason_input.value.strip()}")
            except discord.HTTPException:
                pass

        emb = self.alert_msg.embeds[0] if self.alert_msg.embeds else discord.Embed(title="طلب تقديم")
        emb.color = discord.Color.red()
        emb.add_field(name="⚖️ القرار", value=f"❌ **تم الرفض** بواسطة {interaction.user.mention}\n• **السبب:** {self.reason_input.value.strip()}", inline=False)
        await self.alert_msg.edit(embed=emb, view=None)
        await interaction.response.send_message("✅ تم رفض الطلب وإشعار المتقدم.", ephemeral=True)


class InterviewClaimView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="استلام المقابلة وفتح غرفة الاختبار", style=discord.ButtonStyle.primary, emoji="🎙️", custom_id="hr_claim_interview_v1")
    async def claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        cfg = get_config(guild.id)
        if not is_interviewer_or_admin(interaction.user, cfg):
            return await interaction.response.send_message("❌ هذا الزر مخصص لفريق الإنترفيو أو الإدارة العليا فقط.", ephemeral=True)

        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        app_row = c.execute("SELECT * FROM active_applications WHERE alert_message_id = ?", (interaction.message.id,)).fetchone()
        if not app_row:
            conn.close()
            return await interaction.response.send_message("⚠️ هذا الطلب غير نشط أو تم إنهاؤه مسبقاً.", ephemeral=True)

        if app_row["thread_id"]:
            conn.close()
            return await interaction.response.send_message(f"⚠️ تم استلام هذه المقابلة مسبقاً! غرفة الاختبار: <#{app_row['thread_id']}>", ephemeral=True)

        member = guild.get_member(app_row["user_id"])
        if not member:
            c.execute("DELETE FROM active_applications WHERE alert_message_id = ?", (interaction.message.id,))
            conn.commit()
            conn.close()
            return await interaction.response.send_message("❌ المتقدم غادر السيرفر.", ephemeral=True)

        test_ch = guild.get_channel(cfg["interview_channel_id"]) if cfg.get("interview_channel_id") else None
        if not test_ch or not isinstance(test_ch, discord.TextChannel):
            conn.close()
            return await interaction.response.send_message("❌ لم يتم تحديد روم الاختبارات السرية في لوحة التحكم.", ephemeral=True)

        try:
            thread = await test_ch.create_thread(name=f"إنترفيو-{member.name}", type=discord.ChannelType.private_thread, invitable=False)
            await thread.add_user(member)
            await thread.add_user(interaction.user)
        except discord.HTTPException as e:
            conn.close()
            return await interaction.response.send_message(f"❌ تعذر إنشاء غرفة الاختبار السرية: `{e}`", ephemeral=True)

        c.execute(
            "UPDATE active_applications SET thread_id = ?, interviewer_id = ? WHERE guild_id = ? AND user_id = ?",
            (thread.id, interaction.user.id, guild.id, member.id),
        )
        conn.commit()
        conn.close()

        # تحديث رسالة التنبيه في روم الإنترفيو
        emb = interaction.message.embeds[0] if interaction.message.embeds else discord.Embed(title="طلب تقديم")
        emb.color = discord.Color.gold()
        emb.add_field(
            name="🎙️ حالة المقابلة",
            value=f"🟡 **تم الاستلام بواسطة:** {interaction.user.mention}\n• **غرفة الاختبار:** {thread.mention}",
            inline=False,
        )
        await interaction.message.edit(embed=emb, view=None)

        # إرسال رسالة الترحيب والتعليمات داخل غرفة الاختبار السرية
        welcome_emb = discord.Embed(
            title="🎙️ غرفة المقابلة والاختبار السرية",
            description=(
                f"حياك الله {member.mention}، مسؤول الإنترفيو {interaction.user.mention} استلم مقابلتك.\n\n"
                "📺 **المطلوب منك الآن قبل بدء الاختبار:**\n"
                "1️⃣ ادخل الروم الصوتي مع مسؤول الإنترفيو.\n"
                "2️⃣ افتح **شير سكرين (مشاركة الشاشة)** قدامه.\n"
                "3️⃣ إذا أذن لك المسؤول وكنت جاهز، اضغط على زر **بدء حل الأسئلة** بالأسفل."
            ),
            color=discord.Color.blurple(),
        )
        await thread.send(content=f"{member.mention} {interaction.user.mention}", embed=welcome_emb, view=StartTestButtonView())

        try:
            vc_txt = f" وادخل روم <#{cfg['waiting_vc_id']}>" if cfg.get("waiting_vc_id") else ""
            await member.send(f"🎙️ **تم استلام طلبك من قبل مسؤول الإنترفيو ({interaction.user.display_name}) في {guild.name}!**\nتوجه لغرفة الاختبار {thread.mention}{vc_txt} وجهّز الشير سكرين.")
        except discord.HTTPException:
            pass

        await interaction.response.send_message(f"✅ تم استلام المقابلة وفتح الغرفة السرية {thread.mention}.", ephemeral=True)

    @discord.ui.button(label="رفض الطلب", style=discord.ButtonStyle.danger, emoji="❌", custom_id="hr_reject_initial_v1")
    async def reject_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = get_config(interaction.guild.id)
        if not is_interviewer_or_admin(interaction.user, cfg):
            return await interaction.response.send_message("❌ مخصص لفريق الإنترفيو أو الإدارة العليا فقط.", ephemeral=True)
        await interaction.response.send_modal(InitialRejectModal(interaction.message))


# ==========================================
# 10. زر بدء الأسئلة ومحرك الاختبار (بدون منح رتبة تلقائية)
# ==========================================
class StartTestButtonView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="بدء حل الأسئلة", style=discord.ButtonStyle.success, emoji="▶️", custom_id="hr_begin_questions_v1")
    async def begin_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        app_row = c.execute("SELECT * FROM active_applications WHERE thread_id = ?", (interaction.channel.id,)).fetchone()
        conn.close()

        if not app_row:
            return await interaction.response.send_message("⚠️ لا يوجد اختبار نشط مرتبط بهذه الغرفة.", ephemeral=True)

        if interaction.user.id != app_row["user_id"]:
            return await interaction.response.send_message("❌ فقط المتقدم صاحب الطلب يقدر يضغط زر بدء الأسئلة.", ephemeral=True)

        if app_row["in_interview"] == 1:
            return await interaction.response.send_message("⚠️ الاختبار شغال بالفعل!", ephemeral=True)

        await interaction.response.edit_message(view=None)
        asyncio.create_task(run_interview_exam(guild, interaction.user, interaction.channel, interaction.message))


class QuestionView(discord.ui.View):
    def __init__(self, user_id: int, timeout: float = 30.0):
        super().__init__(timeout=timeout)
        self.user_id = user_id
        self.selected = None
        self.aborted = False

    async def handle(self, interaction: discord.Interaction, choice: str):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("❌ هذه الأسئلة خاصة بالمتقدم فقط.", ephemeral=True)
        self.selected = choice
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="أ", style=discord.ButtonStyle.primary, row=0)
    async def ba(self, i: discord.Interaction, b: discord.ui.Button):
        await self.handle(i, "A")

    @discord.ui.button(label="ب", style=discord.ButtonStyle.primary, row=0)
    async def bb(self, i: discord.Interaction, b: discord.ui.Button):
        await self.handle(i, "B")

    @discord.ui.button(label="ج", style=discord.ButtonStyle.primary, row=0)
    async def bc(self, i: discord.Interaction, b: discord.ui.Button):
        await self.handle(i, "C")

    @discord.ui.button(label="د", style=discord.ButtonStyle.primary, row=0)
    async def bd(self, i: discord.Interaction, b: discord.ui.Button):
        await self.handle(i, "D")

    @discord.ui.button(label="انسحاب وإنهاء الاختبار", style=discord.ButtonStyle.danger, emoji="🚪", row=1)
    async def abort_btn(self, i: discord.Interaction, b: discord.ui.Button):
        if i.user.id != self.user_id:
            return await i.response.send_message("❌ هذه الأسئلة خاصة بالمتقدم فقط.", ephemeral=True)
        self.aborted = True
        await i.response.defer()
        self.stop()


async def run_interview_exam(guild: discord.Guild, member: discord.Member, thread: discord.Thread, hud: discord.Message):
    cfg = get_config(guild.id)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    app_data = c.execute("SELECT * FROM active_applications WHERE guild_id = ? AND user_id = ?", (guild.id, member.id)).fetchone()
    if not app_data or app_data["in_interview"] == 1:
        conn.close()
        return

    c.execute("UPDATE active_applications SET in_interview = 1 WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
    num_q = cfg.get("num_questions") or 6
    q_time = cfg.get("question_time") or 30
    use_defaults = cfg.get("use_default_questions", 1) == 1

    guild_qs = [dict(r) for r in c.execute("SELECT * FROM questions WHERE guild_id = ?", (guild.id,)).fetchall()]
    if use_defaults:
        pool = guild_qs + [dict(r) for r in c.execute("SELECT * FROM questions WHERE guild_id = 0").fetchall()]
    else:
        pool = guild_qs if guild_qs else [dict(r) for r in c.execute("SELECT * FROM questions WHERE guild_id = 0").fetchall()]

    selected_qs = random.sample(pool, min(num_q, len(pool)))
    conn.commit()
    conn.close()

    correct_count = 0
    logs = []
    aborted = False

    for idx, q in enumerate(selected_qs, 1):
        end_t = int(time.time()) + q_time
        qe = discord.Embed(
            title=f"📝 السؤال {idx} من {len(selected_qs)}",
            description=f"**{q['question']}**\n\n**أ)** {q['opt_a']}\n**ب)** {q['opt_b']}\n**ج)** {q['opt_c']}\n**د)** {q['opt_d']}\n\n⏱️ ينتهي الوقت: <t:{end_t}:R>",
            color=discord.Color.gold(),
        )
        view = QuestionView(member.id, float(q_time))
        try:
            await hud.edit(embed=qe, view=view)
        except discord.HTTPException:
            break
        await view.wait()

        if view.aborted:
            aborted = True
            logs.append(f"🚪 س{idx}: انسحب المتقدم")
            break

        ans = view.selected
        if ans == q["correct"]:
            correct_count += 1
            logs.append(f"✅ س{idx}: صحيح")
        elif ans is None:
            logs.append(f"⏰ س{idx}: انتهى الوقت")
        else:
            logs.append(f"❌ س{idx}: خطأ (اختار {ans} والصحيح {q['correct']})")

    total_q = len(selected_qs)
    score = 0 if aborted else (round((correct_count / total_q) * 100) if total_q else 0)
    passed = (not aborted) and (score >= cfg["pass_score"])

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM active_applications WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
    c.execute(
        "INSERT INTO interview_history (guild_id, user_id, username, score, correct_count, total_q, passed, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (guild.id, member.id, str(member), score, correct_count, total_q, 1 if passed else 0, int(time.time())),
    )

    cand_role = guild.get_role(cfg["candidate_role_id"]) if cfg.get("candidate_role_id") else None
    log_ch = guild.get_channel(cfg["log_channel_id"]) if cfg.get("log_channel_id") else None
    interviewer_id = app_data["interviewer_id"]
    interviewer_mention = f"<@{interviewer_id}>" if interviewer_id else "غير محدد"

    if passed:
        # لا يتم إعطاء أي رتبة تلقائياً! يتم إرسال الملف لروم الاعتماد في الإنترفيو
        res_embed = discord.Embed(
            title="✅ تم قبولك مبدئياً! (اجتزت الاختبار بنجاح)",
            description=(
                f"ألف مبروك {member.mention}!\n"
                f"📊 **نتيجتك في الاختبار:** `{score}%` ({correct_count}/{total_q})\n\n"
                "⏳ **الخطوة الأخيرة:**\n"
                "تم رفع ملفك الآن إلى قسم الاعتماد في الإنترفيو للتحقق من وجودك في اللعبة وتحديد رتبك واعتماد قبولك النهائي.\n"
                "🔒 تُغلق هذه الغرفة خلال 20 ثانية."
            ),
            color=discord.Color.green(),
        )

        final_ch_id = cfg.get("final_review_channel_id") or cfg.get("interview_alerts_channel_id")
        final_ch = guild.get_channel(final_ch_id) if final_ch_id else None

        if final_ch:
            final_emb = discord.Embed(
                title="📋 اعتماد القبول النهائي وتحديد الرتب (إنترفيو)",
                description=(
                    f"المتقدم {member.mention} اجتاز اختبار البوت بنجاح!\n\n"
                    "**المطلوب من مسؤول الإنترفيو الآن:**\n"
                    "1️⃣ التأكد من وجود الشخص في اللعبة ومعرفة **آيديه**.\n"
                    "2️⃣ اختيار **الرتب الإدارية** المناسبة له من القائمة المنسدلة بالأسفل.\n"
                    "3️⃣ الضغط على **تأكيد البيانات والقبول النهائي** لإدخال الآيدي وتسليمه الرتب."
                ),
                color=discord.Color.blurple(),
            )
            final_emb.add_field(name="👤 المتقدم", value=f"{member.mention} (`{member.id}`)", inline=True)
            final_emb.add_field(name="📊 نتيجة الاختبار", value=f"**{score}%** ({correct_count}/{total_q})", inline=True)
            final_emb.add_field(name="🎙️ مسؤول الإنترفيو", value=interviewer_mention, inline=True)
            final_emb.add_field(
                name="📝 بيانات التقديم",
                value=f"**الاسم:** {app_data['name']} | **العمر:** {app_data['age']} | **التواجد:** {app_data['hours']}\n**الخبرات:** {app_data['exp']}",
                inline=False,
            )
            final_emb.add_field(name="🎖️ الرتب المحددة للتسليم", value="⚠️ *لم يتم تحديد رتب بعد — اختر من القائمة بالأسفل*", inline=False)
            final_emb.set_thumbnail(url=member.display_avatar.url)

            ping_txt = f"{interviewer_mention}" if interviewer_id else ""
            sent_final = await final_ch.send(content=ping_txt, embed=final_emb, view=FinalApprovalView())

            c.execute(
                """
                INSERT OR REPLACE INTO pending_final_approvals
                (message_id, guild_id, user_id, interviewer_id, name, age, exp, hours, score, correct_count, total_q, selected_role_ids, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?)
                """,
                (
                    sent_final.id,
                    guild.id,
                    member.id,
                    interviewer_id or 0,
                    app_data["name"],
                    app_data["age"],
                    app_data["exp"],
                    app_data["hours"],
                    score,
                    correct_count,
                    total_q,
                    int(time.time()),
                ),
            )
    else:
        cd_days = cfg.get("cooldown_days") if cfg.get("cooldown_days") is not None else 1
        exp_at = int(time.time()) + (cd_days * 86400)
        if cd_days > 0:
            c.execute("INSERT OR REPLACE INTO cooldowns (guild_id, user_id, expires_at) VALUES (?, ?, ?)", (guild.id, member.id, exp_at))
        if cand_role and cand_role in member.roles:
            try:
                await member.remove_roles(cand_role, reason="عدم اجتياز اختبار الإدارة")
            except discord.HTTPException:
                pass

        title_txt = "🚪 تم إنهاء الاختبار بناءً على انسحابك" if aborted else "❌ نعتذر، لم تجتز الاختبار الإداري"
        retry_txt = f"<t:{exp_at}:R>" if cd_days > 0 else "فوراً"
        res_embed = discord.Embed(
            title=title_txt,
            description=f"شكراً لمحاولتك {member.mention}.\n📊 **درجتك:** `{score}%` ({correct_count}/{total_q}) | المطلوب: `{cfg['pass_score']}%`\n⏳ **إعادة التقديم:** {retry_txt}\n🔒 تُغلق الغرفة خلال 20 ثانية.",
            color=discord.Color.red(),
        )
        try:
            await member.send(f"❌ **لم تجتز اختبار الإدارة في {guild.name}** (الدرجة: **{score}%**). يمكنك المحاولة مرة أخرى {retry_txt}.")
        except discord.HTTPException:
            pass

    conn.commit()
    conn.close()

    try:
        await hud.edit(embed=res_embed, view=None)
    except discord.HTTPException:
        pass

    if log_ch:
        status_label = "اجتاز الاختبار (بانتظار الاعتماد النهائي) 🟡" if passed else ("منسحب 🚪" if aborted else "مرفوض ❌")
        rep = discord.Embed(title=f"📋 تقرير اختبار إنترفيو — {status_label}", color=discord.Color.gold() if passed else discord.Color.red())
        rep.add_field(name="المتقدم", value=f"{member.mention} (`{member.id}`)", inline=True)
        rep.add_field(name="مسؤول الإنترفيو", value=interviewer_mention, inline=True)
        rep.add_field(name="النتيجة", value=f"**{score}%** ({correct_count}/{total_q})", inline=True)
        rep.add_field(name="تفاصيل الإجابات", value="\n".join(logs) if logs else "لا يوجد", inline=False)
        await log_ch.send(embed=rep)

    await asyncio.sleep(20)
    try:
        await thread.edit(locked=True, archived=True)
    except discord.HTTPException:
        pass


# ==========================================
# 11. المرحلة النهائية: تحديد الرتب + التحقق في اللعبة + القبول النهائي
# ==========================================
class FinalRolesSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(
            placeholder="🎖️ اختر الرتب الإدارية التي ستُمنح للشخص عند القبول النهائي...",
            min_values=1,
            max_values=5,
            row=0,
            custom_id="hr_final_roles_select_v1",
        )

    async def callback(self, interaction: discord.Interaction):
        cfg = get_config(interaction.guild.id)
        if not is_interviewer_or_admin(interaction.user, cfg):
            return await interaction.response.send_message("❌ مخصص لفريق الإنترفيو أو الإدارة العليا فقط.", ephemeral=True)

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        row = c.execute("SELECT user_id FROM pending_final_approvals WHERE message_id = ?", (interaction.message.id,)).fetchone()
        if not row:
            conn.close()
            return await interaction.response.send_message("⚠️ تم البت في هذا الطلب مسبقاً.", ephemeral=True)

        role_ids_str = ",".join(str(r.id) for r in self.values)
        c.execute("UPDATE pending_final_approvals SET selected_role_ids = ? WHERE message_id = ?", (role_ids_str, interaction.message.id))
        conn.commit()
        conn.close()

        roles_mentions = " ، ".join(r.mention for r in self.values)
        warnings = [check_role_hierarchy_warning(interaction.guild, r) for r in self.values]
        warn_txt = "".join(warnings)

        emb = interaction.message.embeds[0] if interaction.message.embeds else discord.Embed(title="اعتماد القبول النهائي")
        updated = False
        for i, f in enumerate(emb.fields):
            if "الرتب المحددة للتسليم" in f.name:
                emb.set_field_at(i, name="🎖️ الرتب المحددة للتسليم", value=roles_mentions, inline=False)
                updated = True
                break
        if not updated:
            emb.add_field(name="🎖️ الرتب المحددة للتسليم", value=roles_mentions, inline=False)

        await interaction.message.edit(embed=emb, view=FinalApprovalView())
        await interaction.response.send_message(f"✅ تم تحديد الرتب: {roles_mentions}{warn_txt}", ephemeral=True)


class FinalApprovalModal(discord.ui.Modal, title="تأكيد بيانات اللعبة والقبول النهائي"):
    def __init__(self, review_msg: discord.Message):
        super().__init__()
        self.review_msg = review_msg

    ingame_id = discord.ui.TextInput(label="آيدي الشخص في اللعبة (In-Game ID)", placeholder="مثال: 4821", max_length=30, required=True)
    ingame_name = discord.ui.TextInput(label="اسمه في اللعبة (In-Game Name)", placeholder="مثال: Viora Rp ", max_length=50, required=True)
    notes = discord.ui.TextInput(label="ملاحظات الاعتماد (اختياري)", placeholder="تم التأكد من وجوده في اللعبة وتطابق بياناته", max_length=150, required=False)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        cfg = get_config(guild.id)

        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        rec = c.execute("SELECT * FROM pending_final_approvals WHERE message_id = ?", (self.review_msg.id,)).fetchone()
        if not rec:
            conn.close()
            return await interaction.response.send_message("⚠️ تم اعتماد أو رفض هذا الطلب مسبقاً.", ephemeral=True)

        role_ids = [int(x) for x in (rec["selected_role_ids"] or "").split(",") if x.strip().isdigit()]
        if not role_ids:
            conn.close()
            return await interaction.response.send_message("⚠️ يرجى اختيار الرتب من القائمة المنسدلة أولاً قبل الضغط على القبول النهائي!", ephemeral=True)

        c.execute("DELETE FROM pending_final_approvals WHERE message_id = ?", (self.review_msg.id,))
        conn.commit()
        conn.close()

        member = guild.get_member(rec["user_id"])
        if not member:
            return await interaction.response.send_message("❌ العضو غادر السيرفر قبل إتمام القبول النهائي.", ephemeral=True)

        roles_to_add = [guild.get_role(rid) for rid in role_ids if guild.get_role(rid)]
        failed_roles = []
        added_roles = []

        for r in roles_to_add:
            try:
                await member.add_roles(r, reason=f"قبول نهائي في الإدارة بواسطة {interaction.user} | ID: {self.ingame_id.value}")
                added_roles.append(r)
            except discord.HTTPException:
                failed_roles.append(r)

        cand_role = guild.get_role(cfg["candidate_role_id"]) if cfg.get("candidate_role_id") else None
        if cand_role and cand_role in member.roles:
            try:
                await member.remove_roles(cand_role, reason="إتمام القبول النهائي في الإدارة")
            except discord.HTTPException:
                pass

        added_txt = " ، ".join(r.mention for r in added_roles) if added_roles else "⚠️ تعذر تسليم الرتب (تأكد من ترتيب رتبة البوت)"
        rules_text = cfg.get("admin_rules") or DEFAULT_ADMIN_RULES

        # إرسال رسالة القبول النهائي + قوانين الإدارة في الخاص
        dm_sent = True
        try:
            dm_embed = discord.Embed(
                title=f"🎉 تم قبولك نهائياً في طاقم الإدارة — {guild.name}",
                description=(
                    f"ألف مبروك {member.mention}! تم اعتماد قبولك النهائي وتفعيل صلاحياتك الإدارية.\n\n"
                    f"🆔 **آيدي اللعبة المعتمد:** `{self.ingame_id.value.strip()}`\n"
                    f"👤 **الاسم في اللعبة:** `{self.ingame_name.value.strip()}`\n"
                    f"🎖️ **الرتب الممنوحة:** {added_txt}\n\n"
                    f"📜 **قوانين الإدارة:**\n{rules_text}\n\n"
                    "**راجع قوانين الإدارة والله يوفقك إن شاء الله.**"
                ),
                color=discord.Color.green(),
            )
            if guild.icon:
                dm_embed.set_thumbnail(url=guild.icon.url)
            await member.send(embed=dm_embed)
        except discord.HTTPException:
            dm_sent = False

        # تحديث بطاقة الاعتماد في الروم
        emb = self.review_msg.embeds[0] if self.review_msg.embeds else discord.Embed(title="اعتماد القبول النهائي")
        emb.title = "🎉 تم القبول النهائي والاعتماد في الإدارة"
        emb.color = discord.Color.green()
        emb.add_field(
            name="✅ تفاصيل الاعتماد النهائي",
            value=(
                f"• **تم القبول النهائي بواسطة:** {interaction.user.mention}\n"
                f"• **آيدي اللعبة:** `{self.ingame_id.value.strip()}` | **الاسم في اللعبة:** `{self.ingame_name.value.strip()}`\n"
                f"• **الرتب المسلمة:** {added_txt}\n"
                f"• **ملاحظات:** {self.notes.value.strip() or 'لا يوجد'}\n"
                f"• **إرسال رسالة الخاص والقوانين:** {'✅ تم الإرسال' if dm_sent else '⚠️ الخاص مغلق عند العضو'}"
            ),
            inline=False,
        )
        await self.review_msg.edit(embed=emb, view=None)

        log_ch = guild.get_channel(cfg["log_channel_id"]) if cfg.get("log_channel_id") else None
        if log_ch:
            log_emb = discord.Embed(title="🎖️ توثيق قبول نهائي في الإدارة", color=discord.Color.green())
            log_emb.add_field(name="الإداري الجديد", value=f"{member.mention} (`{member.id}`)", inline=True)
            log_emb.add_field(name="المعتمد", value=f"{interaction.user.mention}", inline=True)
            log_emb.add_field(name="بيانات اللعبة", value=f"ID: `{self.ingame_id.value.strip()}` | Name: `{self.ingame_name.value.strip()}`", inline=False)
            log_emb.add_field(name="الرتب الممنوحة", value=added_txt, inline=False)
            await log_ch.send(embed=log_emb)

        warn_msg = f"\n⚠️ تعذر تسليم: {', '.join(r.mention for r in failed_roles)} (ارفع رتبة البوت فوقها)." if failed_roles else ""
        await interaction.response.send_message(f"✅ **تم قبول {member.mention} نهائياً وتسليمه الرتب وإرسال القوانين له!**{warn_msg}", ephemeral=True)


class FinalRejectModal(discord.ui.Modal, title="رفض نهائي بعد مرحلة التحقق"):
    def __init__(self, review_msg: discord.Message):
        super().__init__()
        self.review_msg = review_msg
        self.reason_input = discord.ui.TextInput(label="سبب الرفض النهائي", placeholder="مثال: الشخص غير متواجد في اللعبة أو البيانات غير مطابقة", max_length=200, required=True)
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        cfg = get_config(guild.id)

        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        rec = c.execute("SELECT * FROM pending_final_approvals WHERE message_id = ?", (self.review_msg.id,)).fetchone()
        if not rec:
            conn.close()
            return await interaction.response.send_message("⚠️ تم البت في هذا الطلب مسبقاً.", ephemeral=True)

        c.execute("DELETE FROM pending_final_approvals WHERE message_id = ?", (self.review_msg.id,))
        cd_days = cfg.get("cooldown_days") if cfg.get("cooldown_days") is not None else 1
        exp_at = int(time.time()) + (cd_days * 86400)
        if cd_days > 0:
            c.execute("INSERT OR REPLACE INTO cooldowns (guild_id, user_id, expires_at) VALUES (?, ?, ?)", (guild.id, rec["user_id"], exp_at))
        conn.commit()
        conn.close()

        member = guild.get_member(rec["user_id"])
        if member:
            cand_role = guild.get_role(cfg["candidate_role_id"]) if cfg.get("candidate_role_id") else None
            if cand_role and cand_role in member.roles:
                try:
                    await member.remove_roles(cand_role, reason="رفض نهائي في الإنترفيو")
                except discord.HTTPException:
                    pass
            try:
                await member.send(f"❌ **نعتذر، تم رفض طلب انضمامك للإدارة في {guild.name} بعد المراجعة النهائية.**\n• **السبب:** {self.reason_input.value.strip()}")
            except discord.HTTPException:
                pass

        emb = self.review_msg.embeds[0] if self.review_msg.embeds else discord.Embed(title="اعتماد القبول النهائي")
        emb.title = "❌ تم الرفض النهائي"
        emb.color = discord.Color.red()
        emb.add_field(name="⚖️ قرار الرفض", value=f"❌ **تم الرفض** بواسطة {interaction.user.mention}\n• **السبب:** {self.reason_input.value.strip()}", inline=False)
        await self.review_msg.edit(embed=emb, view=None)
        await interaction.response.send_message("✅ تم تسجيل الرفض النهائي وإشعار المتقدم.", ephemeral=True)


class FinalApprovalView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(FinalRolesSelect())

    @discord.ui.button(label="تأكيد البيانات والقبول النهائي", style=discord.ButtonStyle.success, emoji="✅", row=1, custom_id="hr_final_approve_btn_v1")
    async def final_approve_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = get_config(interaction.guild.id)
        if not is_interviewer_or_admin(interaction.user, cfg):
            return await interaction.response.send_message("❌ مخصص لفريق الإنترفيو أو الإدارة العليا فقط.", ephemeral=True)

        conn = sqlite3.connect(DB_PATH)
        row = conn.execute("SELECT selected_role_ids FROM pending_final_approvals WHERE message_id = ?", (interaction.message.id,)).fetchone()
        conn.close()

        if not row:
            return await interaction.response.send_message("⚠️ تم اعتماد أو رفض هذا الطلب مسبقاً.", ephemeral=True)
        if not row[0]:
            return await interaction.response.send_message("⚠️ اختر الرتب الإدارية من القائمة المنسدلة بالأسفل أولاً!", ephemeral=True)

        await interaction.response.send_modal(FinalApprovalModal(interaction.message))

    @discord.ui.button(label="رفض نهائي", style=discord.ButtonStyle.danger, emoji="❌", row=1, custom_id="hr_final_reject_btn_v1")
    async def final_reject_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = get_config(interaction.guild.id)
        if not is_interviewer_or_admin(interaction.user, cfg):
            return await interaction.response.send_message("❌ مخصص لفريق الإنترفيو أو الإدارة العليا فقط.", ephemeral=True)
        await interaction.response.send_modal(FinalRejectModal(interaction.message))


# ==========================================
# 12. قرار الإدارة العليا للمفصولين
# ==========================================
class AppealDecisionView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def process_decision(self, interaction: discord.Interaction, approved: bool):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ مخصص للإدارة العليا (Administrator) فقط.", ephemeral=True)

        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        appeal = c.execute("SELECT * FROM pending_appeals WHERE message_id = ?", (interaction.message.id,)).fetchone()
        if not appeal:
            conn.close()
            return await interaction.response.send_message("⚠️ تم البت في هذا الطلب مسبقاً.", ephemeral=True)

        guild = interaction.guild
        user_id = appeal["user_id"]
        c.execute("DELETE FROM pending_appeals WHERE message_id = ?", (interaction.message.id,))
        cfg = get_config(guild.id)
        member = guild.get_member(user_id)
        old_embed = interaction.message.embeds[0] if interaction.message.embeds else discord.Embed(title="طلب استثناء إداري")

        if approved:
            c.execute("DELETE FROM blacklist WHERE guild_id = ? AND user_id = ?", (guild.id, user_id))
            c.execute("DELETE FROM cooldowns WHERE guild_id = ? AND user_id = ?", (guild.id, user_id))
            if member:
                blocked_ids = {r[0] for r in c.execute("SELECT role_id FROM blocked_roles WHERE guild_id = ?", (guild.id,)).fetchall()}
                to_remove = [r for r in member.roles if r.id in blocked_ids]
                if to_remove:
                    try:
                        await member.remove_roles(*to_remove, reason=f"قبول استثناء بواسطة {interaction.user}")
                    except discord.HTTPException:
                        pass

                cand_role = guild.get_role(cfg["candidate_role_id"]) if cfg.get("candidate_role_id") else None
                if cand_role:
                    try:
                        await member.add_roles(cand_role, reason=f"قبول استثناء المفصولين بواسطة {interaction.user}")
                    except discord.HTTPException:
                        pass

                old_embed.color = discord.Color.green()
                old_embed.add_field(name="⚖️ قرار الإدارة العليا", value=f"✅ **تم القبول** وإحالته لفريق الإنترفيو بواسطة {interaction.user.mention}", inline=False)
                await interaction.response.edit_message(embed=old_embed, view=None)

                # إرسال الطلب لفريق الإنترفيو للمقابلة
                alert_ch = guild.get_channel(cfg["interview_alerts_channel_id"]) if cfg.get("interview_alerts_channel_id") else None
                alert_msg_id = None
                if alert_ch:
                    int_role_mention = f"<@&{cfg['interviewer_role_id']}>" if cfg.get("interviewer_role_id") else ""
                    alert_emb = discord.Embed(
                        title="📥 متقدم جديد بانتظار المقابلة (استثناء معتمد)",
                        description=f"**يا فريق الإنترفيو، في شخص حالياً مقدم (تم قبول استثنائه من الإدارة العليا) ويلزم عليكم أحد يروح يقابله!**\n\n👤 **المتقدم:** {member.mention} (`{member.id}`)",
                        color=discord.Color.blue(),
                    )
                    alert_emb.add_field(name="الاسم", value=appeal["name"], inline=True)
                    alert_emb.add_field(name="العمر", value=appeal["age"], inline=True)
                    alert_emb.add_field(name="التواجد", value=appeal["hours"], inline=True)
                    alert_emb.add_field(name="الخبرات", value=appeal["exp"], inline=False)
                    alert_emb.set_thumbnail(url=member.display_avatar.url)
                    sent_alert = await alert_ch.send(content=int_role_mention, embed=alert_emb, view=InterviewClaimView())
                    alert_msg_id = sent_alert.id

                c.execute(
                    "INSERT OR REPLACE INTO active_applications (guild_id, user_id, name, age, exp, hours, in_interview, alert_message_id, thread_id, interviewer_id) VALUES (?, ?, ?, ?, ?, ?, 0, ?, NULL, NULL)",
                    (guild.id, user_id, appeal["name"], appeal["age"], appeal["exp"], appeal["hours"], alert_msg_id),
                )
                conn.commit()
                conn.close()

                try:
                    await member.send(f"🎉 **تمت الموافقة على طلب استثنائك في {guild.name}!**\nطلبك الآن **قيد المراجعة** لدى فريق الإنترفيو وسيتواصل معك أحد المسؤولين قريباً.")
                except discord.HTTPException:
                    pass
            else:
                conn.commit()
                conn.close()
                old_embed.color = discord.Color.orange()
                old_embed.add_field(name="⚖️ قرار الإدارة العليا", value=f"✅ تمت الموافقة بواسطة {interaction.user.mention} (العضو خارج السيرفر)", inline=False)
                await interaction.response.edit_message(embed=old_embed, view=None)
        else:
            conn.commit()
            conn.close()
            old_embed.color = discord.Color.dark_red()
            old_embed.add_field(name="⚖️ قرار الإدارة العليا", value=f"❌ **تم الرفض** واستمرار المنع بواسطة {interaction.user.mention}", inline=False)
            await interaction.response.edit_message(embed=old_embed, view=None)
            if member:
                try:
                    await member.send(f"❌ **تم رفض طلب استثنائك للتقديم على الإدارة في {guild.name} من قبل الإدارة العليا.**")
                except discord.HTTPException:
                    pass

    @discord.ui.button(label="قبول", style=discord.ButtonStyle.success, emoji="✅", custom_id="hr_appeal_accept_v1")
    async def accept_btn(self, i: discord.Interaction, b: discord.ui.Button):
        await self.process_decision(i, True)

    @discord.ui.button(label="رفض", style=discord.ButtonStyle.danger, emoji="❌", custom_id="hr_appeal_reject_v1")
    async def reject_btn(self, i: discord.Interaction, b: discord.ui.Button):
        await self.process_decision(i, False)


# ==========================================
# 13. نموذج التقديم ولوحة الأعضاء
# ==========================================
class ApplicationModal(discord.ui.Modal, title="نموذج التقديم على طاقم الإدارة"):
    def __init__(self, is_appeal: bool = False, appeal_reason: str = ""):
        super().__init__()
        self.is_appeal = is_appeal
        self.appeal_reason = appeal_reason

    q_name = discord.ui.TextInput(label="الاسم / اللقب", placeholder="مثال: Viora Rp", max_length=40, required=True)
    q_age = discord.ui.TextInput(label="العمر", placeholder="مثال: 18", max_length=5, required=True)
    q_hours = discord.ui.TextInput(label="ساعات تواجدك اليومية", placeholder="مثال: 4 إلى 6 ساعات يومياً", max_length=50, required=True)
    q_exp = discord.ui.TextInput(
        label="خبراتك الإدارية السابقة / سبب العودة",
        style=discord.TextStyle.paragraph,
        placeholder="اذكر خبراتك السابقة (وإذا كنت مفصولاً اكتب سبب رغبتك في العودة)...",
        max_length=400,
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        guild, member = interaction.guild, interaction.user
        cfg = get_config(guild.id)

        if self.is_appeal:
            target_id = cfg.get("appeal_channel_id") or cfg.get("log_channel_id")
            app_ch = guild.get_channel(target_id) if target_id else None
            if not app_ch:
                return await interaction.response.send_message(
                    "⛔ حسابك مسجل عليه قيد (مفصول من الإدارة)، ولم يتم تحديد روم مراجعة الاستثناءات بعد.",
                    ephemeral=True,
                )

            emb = discord.Embed(
                title="⚖️ طلب تقديم لشخص مفصول من الإدارة",
                description=f"**يوجد متقدم مسجل عليه قيد (مفصول من الإدارة)، هل يتم قبوله؟**\n\n👤 **المتقدم:** {member.mention} (`{member.id}`)\n🚫 **القيد:** `{self.appeal_reason}`",
                color=discord.Color.orange(),
            )
            emb.add_field(name="الاسم", value=self.q_name.value, inline=True)
            emb.add_field(name="العمر", value=self.q_age.value, inline=True)
            emb.add_field(name="التواجد", value=self.q_hours.value, inline=True)
            emb.add_field(name="الخبرات / مبرر العودة", value=self.q_exp.value, inline=False)
            emb.set_thumbnail(url=member.display_avatar.url)

            sent = await app_ch.send(
                content=f"📢 **تنبيه للإدارة العليا: المتقدم ({member.mention}) مفصول من الإدارة سابقاً، هل يتم قبوله؟**",
                embed=emb,
                view=AppealDecisionView(),
            )
            conn = sqlite3.connect(DB_PATH)
            conn.execute(
                "INSERT OR REPLACE INTO pending_appeals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (sent.id, guild.id, member.id, self.q_name.value, self.q_age.value, self.q_exp.value, self.q_hours.value, self.appeal_reason, int(time.time())),
            )
            conn.commit()
            conn.close()
            return await interaction.response.send_message(
                "⏳ **تنبيه:** حسابك مسجل عليه قيد (**مفصول من الإدارة**)، تم رفع طلبك للإدارة العليا للمراجعة.",
                ephemeral=True,
            )

        # التقديم العادي -> يُرسل لفريق الإنترفيو ويكون الطلب قيد المراجعة
        alert_ch = guild.get_channel(cfg["interview_alerts_channel_id"]) if cfg.get("interview_alerts_channel_id") else None
        if not alert_ch:
            return await interaction.response.send_message("❌ عذراً، لم يتم ضبط روم تنبيهات الإنترفيو من قبل الإدارة بعد.", ephemeral=True)

        cand = guild.get_role(cfg["candidate_role_id"]) if cfg.get("candidate_role_id") else None
        if cand:
            try:
                await member.add_roles(cand, reason="متقدم جديد - قيد المراجعة")
            except discord.HTTPException:
                pass

        int_role_mention = f"<@&{cfg['interviewer_role_id']}>" if cfg.get("interviewer_role_id") else ""
        alert_emb = discord.Embed(
            title="📥 متقدم جديد بانتظار المقابلة (إنترفيو)",
            description=(
                f"**يا فريق الإنترفيو، في شخص حالياً مقدم ويلزم عليكم أحد يروح يقابله!**\n\n"
                f"👤 **المتقدم:** {member.mention} (`{member.id}`)\n"
                f"📌 **الحالة:** ⏳ بانتظار استلام أحد مسؤولي الإنترفيو"
            ),
            color=discord.Color.blue(),
        )
        alert_emb.add_field(name="الاسم / اللقب", value=self.q_name.value, inline=True)
        alert_emb.add_field(name="العمر", value=self.q_age.value, inline=True)
        alert_emb.add_field(name="ساعات التواجد", value=self.q_hours.value, inline=True)
        alert_emb.add_field(name="الخبرات الإدارية", value=self.q_exp.value, inline=False)
        alert_emb.set_thumbnail(url=member.display_avatar.url)

        sent_alert = await alert_ch.send(content=int_role_mention, embed=alert_emb, view=InterviewClaimView())

        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "INSERT OR REPLACE INTO active_applications (guild_id, user_id, name, age, exp, hours, in_interview, alert_message_id, thread_id, interviewer_id) VALUES (?, ?, ?, ?, ?, ?, 0, ?, NULL, NULL)",
            (guild.id, member.id, self.q_name.value, self.q_age.value, self.q_exp.value, self.q_hours.value, sent_alert.id),
        )
        conn.commit()
        conn.close()

        vc_note = f"\n🔊 تفضل بالدخول إلى روم الانتظار <#{cfg['waiting_vc_id']}> وانتظر مسؤول الإنترفيو." if cfg.get("waiting_vc_id") else ""
        await interaction.response.send_message(
            f"✅ **تم استلام طلبك بنجاح!**\n"
            f"📌 **حالة الطلب:** ⏳ **قيد المراجعة** لدى فريق الإنترفيو.\n"
            f"سيتواصل معك أحد مسؤولي الإنترفيو قريباً لبدء المقابلة واختبار البوت.{vc_note}",
            ephemeral=True,
        )


class ApplyPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="التقديم على الإدارة", style=discord.ButtonStyle.success, emoji="📝", custom_id="hr_apply_button_v1")
    async def apply_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild, member = interaction.guild, interaction.user
        cfg = get_config(guild.id)

        if cfg.get("is_open", 1) == 0:
            return await interaction.response.send_message("🔒 التقديم على الإدارة مغلق حالياً.", ephemeral=True)

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        if c.execute("SELECT message_id FROM pending_appeals WHERE guild_id = ? AND user_id = ?", (guild.id, member.id)).fetchone():
            conn.close()
            return await interaction.response.send_message("⏳ طلب استثنائك مرفوع بالفعل وبانتظار قرار الإدارة العليا.", ephemeral=True)

        dismissed, reason = is_user_dismissed(guild, member)
        if dismissed:
            conn.close()
            return await interaction.response.send_modal(ApplicationModal(is_appeal=True, appeal_reason=reason))

        cd_row = c.execute("SELECT expires_at FROM cooldowns WHERE guild_id = ? AND user_id = ?", (guild.id, member.id)).fetchone()
        if cd_row and cd_row[0] > int(time.time()):
            conn.close()
            return await interaction.response.send_message(f"⏳ يمكنك إعادة المحاولة <t:{cd_row[0]}:R>.", ephemeral=True)

        if c.execute("SELECT user_id FROM active_applications WHERE guild_id = ? AND user_id = ?", (guild.id, member.id)).fetchone():
            conn.close()
            return await interaction.response.send_message("⏳ طلبك الحالي **قيد المراجعة** لدى فريق الإنترفيو، انتظر تواصلهم معك.", ephemeral=True)

        if c.execute("SELECT user_id FROM pending_final_approvals WHERE guild_id = ? AND user_id = ?", (guild.id, member.id)).fetchone():
            conn.close()
            return await interaction.response.send_message("⏳ تم قبولك مبدئياً وطلبك الآن في مرحلة الاعتماد النهائي وتحديد الرتب.", ephemeral=True)
        conn.close()

        await interaction.response.send_modal(ApplicationModal(is_appeal=False))


# ==========================================
# 14. الأحداث والأوامر
# ==========================================
@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    if before.roles != after.roles:
        is_user_dismissed(after.guild, after)


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or not message.guild:
        return

    content = message.content.strip()
    if content.startswith("اكتب لي بانل") and message.author.guild_permissions.administrator:
        try:
            await message.delete()
        except discord.HTTPException:
            pass
        await message.channel.send(embed=build_admin_panel_embed(message.guild), view=AdminControlPanelView())
        return

    await bot.process_commands(message)


@bot.tree.command(name="panel", description="نشر لوحة تحكم الإدارة العليا التفاعلية (للمؤسسين)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_panel(interaction: discord.Interaction):
    await interaction.channel.send(embed=build_admin_panel_embed(interaction.guild), view=AdminControlPanelView())
    await interaction.response.send_message("✅ تم نشر لوحة تحكم الإدارة العليا بنجاح.", ephemeral=True)


@bot.command(name="panel")
@commands.has_permissions(administrator=True)
async def prefix_panel(ctx: commands.Context):
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    await ctx.send(embed=build_admin_panel_embed(ctx.guild), view=AdminControlPanelView())


if __name__ == "__main__":
    token = os.getenv("TOKEN")
    if not token:
        raise RuntimeError("❌ متغير TOKEN غير موجود في إعدادات Variables على Railway!")
    bot.run(token)
