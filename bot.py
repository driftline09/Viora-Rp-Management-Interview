import os
import time
import random
import asyncio
import sqlite3
import discord
from discord.ext import commands
from discord import app_commands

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
    if "appeal_channel_id" not in [r[1] for r in c.fetchall()]:
        c.execute("ALTER TABLE config ADD COLUMN appeal_channel_id INTEGER")

    c.execute("CREATE TABLE IF NOT EXISTS blocked_roles (guild_id INTEGER, role_id INTEGER, PRIMARY KEY (guild_id, role_id))")
    c.execute("CREATE TABLE IF NOT EXISTS blacklist (guild_id INTEGER, user_id INTEGER, reason TEXT, timestamp INTEGER, PRIMARY KEY (guild_id, user_id))")
    c.execute("CREATE TABLE IF NOT EXISTS pending_appeals (message_id INTEGER PRIMARY KEY, guild_id INTEGER, user_id INTEGER, name TEXT, age TEXT, exp TEXT, hours TEXT, reason TEXT, created_at INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS cooldowns (guild_id INTEGER, user_id INTEGER, expires_at INTEGER, PRIMARY KEY (guild_id, user_id))")
    c.execute("CREATE TABLE IF NOT EXISTS questions (id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, question TEXT, opt_a TEXT, opt_b TEXT, opt_c TEXT, opt_d TEXT, correct TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS active_applications (guild_id INTEGER, user_id INTEGER, name TEXT, age TEXT, exp TEXT, hours TEXT, in_interview INTEGER DEFAULT 0, PRIMARY KEY (guild_id, user_id))")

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
            (0, "إذا تم قبولك في الإدارة، هل يحق لك نشر نقاشات رومات الإدارة للعامة؟", "نعم، عادي كلنا واحد", "لا، تعتبر خيانة للأمانة وتعرضني للفصل والبلاك ليست", "فقط لأقرب صديق لي", "نعم إذا كانت أخبار حلوة", "B")
        ]
        c.executemany("INSERT INTO questions (guild_id, question, opt_a, opt_b, opt_c, opt_d, correct) VALUES (?, ?, ?, ?, ?, ?, ?)", defaults)
    conn.commit()
    conn.close()

def ensure_config(guild_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO config (guild_id, pass_score, cooldown_days, num_questions, is_open) VALUES (?, 80, 1, 6, 1)", (guild_id,))
    conn.commit()
    conn.close()

def get_config(guild_id: int):
    ensure_config(guild_id)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM config WHERE guild_id = ?", (guild_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def is_user_dismissed(guild: discord.Guild, member: discord.Member):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT role_id FROM blocked_roles WHERE guild_id = ?", (guild.id,))
    blocked_ids = {r[0] for r in c.fetchall()}
    for role in member.roles:
        if role.id in blocked_ids:
            reason = f"حامل رتبة ({role.name})"
            c.execute("INSERT OR REPLACE INTO blacklist (guild_id, user_id, reason, timestamp) VALUES (?, ?, ?, ?)", (guild.id, member.id, reason, int(time.time())))
            conn.commit()
            conn.close()
            return True, reason
    c.execute("SELECT reason FROM blacklist WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
    bl_row = c.fetchone()
    conn.close()
    return (True, bl_row[0]) if bl_row else (False, None)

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
    conn.close()

    status_txt = "🟢 مفتوح حالياً" if cfg.get("is_open", 1) == 1 else "🔴 مغلق حالياً"
    cand = f"<@&{cfg['candidate_role_id']}>" if cfg.get("candidate_role_id") else "⚠️ غير محدد"
    staff = f"<@&{cfg['staff_role_id']}>" if cfg.get("staff_role_id") else "⚠️ غير محدد"
    blk = " ، ".join(blocked_roles) if blocked_roles else "⚠️ غير محدد"
    int_ch = f"<#{cfg['interview_channel_id']}>" if cfg.get("interview_channel_id") else "⚠️ غير محدد"
    log_ch = f"<#{cfg['log_channel_id']}>" if cfg.get("log_channel_id") else "⚠️ غير محدد"
    app_ch = f"<#{cfg['appeal_channel_id']}>" if cfg.get("appeal_channel_id") else (log_ch if cfg.get("log_channel_id") else "⚠️ غير محدد")
    vc_ch = f"<#{cfg['waiting_vc_id']}>" if cfg.get("waiting_vc_id") else "⚡ فوري بدون روم صوتي"

    embed = discord.Embed(
        title="🎛️ لوحة تحكم الإدارة العليا — نظام التوظيف والمقابلات",
        description="تحكم كامل بجميع إعدادات التوظيف، الرتب، الرومات، بنك الأسئلة، والمفصولين من مكان واحد.\n**اختر الإجراء المطلوب من القائمة المنسدلة بالأسفل:**",
        color=discord.Color.from_rgb(43, 45, 49)
    )
    embed.add_field(name="🎖️ الرتب المعتمدة", value=f"• **رتبة المرشح:** {cand}\n• **رتبة الإدارة:** {staff}\n• **رتبة المفصولين:** {blk}", inline=True)
    embed.add_field(name="📺 الرومات المربوطة", value=f"• **المقابلات السرية:** {int_ch}\n• **السجلات والتقارير:** {log_ch}\n• **تصويت المفصولين:** {app_ch}\n• **الانتظار الصوتي:** {vc_ch}", inline=True)
    embed.add_field(name="⚙️ حالة النظام والاختبار", value=f"• **حالة التقديم:** {status_txt}\n• **نسبة النجاح:** `{cfg.get('pass_score', 80)}%` | **الأسئلة:** `{cfg.get('num_questions', 6)}`\n• **إعادة المحاولة بعد:** `{cfg.get('cooldown_days', 1)}` يوم\n• **الأسئلة المخصصة:** `{custom_q}` | **المقيدين إدارياً:** `{bl_count}`", inline=False)
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.set_footer(text=f"{guild.name} • لوحة الإدارة العليا الذكية")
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
        self.add_view(AppealDecisionView())
        self.add_view(AdminControlPanelView())
        await self.tree.sync()
        print("✅ تم تحميل لوحة تحكم الإدارة العليا ونظام التوظيف بنجاح!")

bot = HRBot()

# ==========================================
# القوائم الفرعية للوحة الإدارة العليا
# ==========================================
class CandidateRoleSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="1️⃣ اختر رتبة المرشح / الانتظار", min_values=1, max_values=1, row=0)
    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET candidate_role_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم تعيين رتبة المرشح إلى {self.values[0].mention}.", ephemeral=True)

class StaffRoleSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="2️⃣ اختر رتبة الإدارة (تُعطى عند النجاح)", min_values=1, max_values=1, row=1)
    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET staff_role_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم تعيين رتبة الإدارة إلى {self.values[0].mention}.", ephemeral=True)

class BlockedRoleSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="3️⃣ اختر رتبة مفصول من الإدارة (للحظر والاستئذان)", min_values=1, max_values=1, row=2)
    async def callback(self, interaction: discord.Interaction):
        role = self.values[0]
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO blocked_roles (guild_id, role_id) VALUES (?, ?)", (interaction.guild.id, role.id))
        count = 0
        for m in role.members:
            c.execute("INSERT OR IGNORE INTO blacklist (guild_id, user_id, reason, timestamp) VALUES (?, ?, ?, ?)", (interaction.guild.id, m.id, f"حامل رتبة ({role.name})", int(time.time())))
            count += 1
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم ربط رتبة {role.mention} وتسجيل **{count}** عضو يحملونها حالياً.", ephemeral=True)

class RolesSetupView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)
        self.add_item(CandidateRoleSelect())
        self.add_item(StaffRoleSelect())
        self.add_item(BlockedRoleSelect())

class InterviewChannelSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="1️⃣ اختر روم المقابلات السرية (كتابي)", channel_types=[discord.ChannelType.text], min_values=1, max_values=1, row=0)
    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET interview_channel_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم تعيين روم المقابلات السرية إلى <#{self.values[0].id}>.", ephemeral=True)

class LogChannelSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="2️⃣ اختر روم السجلات وتقارير المقابلات (كتابي)", channel_types=[discord.ChannelType.text], min_values=1, max_values=1, row=1)
    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET log_channel_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم تعيين روم السجلات إلى <#{self.values[0].id}>.", ephemeral=True)

class AppealChannelSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="3️⃣ اختر روم تصويت المفصولين (قبول / رفض)", channel_types=[discord.ChannelType.text], min_values=1, max_values=1, row=2)
    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET appeal_channel_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم تعيين روم تصويت المفصولين إلى <#{self.values[0].id}>.", ephemeral=True)

class WaitingVCSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="4️⃣ اختر روم الانتظار الصوتي (اختياري)", channel_types=[discord.ChannelType.voice], min_values=1, max_values=1, row=3)
    async def callback(self, interaction: discord.Interaction):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET waiting_vc_id = ? WHERE guild_id = ?", (self.values[0].id, interaction.guild.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم تعيين روم الانتظار الصوتي إلى <#{self.values[0].id}>.", ephemeral=True)

class ChannelsSetupView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)
        self.add_item(InterviewChannelSelect())
        self.add_item(LogChannelSelect())
        self.add_item(AppealChannelSelect())
        self.add_item(WaitingVCSelect())

    @discord.ui.button(label="إلغاء الروم الصوتي (مقابلة فورية)", style=discord.ButtonStyle.secondary, emoji="⚡", row=4)
    async def clear_vc(self, interaction: discord.Interaction, button: discord.ui.Button):
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET waiting_vc_id = NULL WHERE guild_id = ?", (interaction.guild.id,))
        conn.commit()
        conn.close()
        await interaction.response.send_message("✅ تم إلغاء الروم الصوتي؛ ستبدأ المقابلة فوراً بعد القبول المبدئي.", ephemeral=True)

class ExamSettingsModal(discord.ui.Modal, title="ضبط إعدادات الاختبار ومدة الإعادة"):
    def __init__(self, cfg: dict):
        super().__init__()
        self.p_score = discord.ui.TextInput(label="نسبة النجاح المئوية (1 إلى 100)", default=str(cfg.get("pass_score", 80)), max_length=3, required=True)
        self.n_q = discord.ui.TextInput(label="عدد الأسئلة في كل مقابلة (1 إلى 20)", default=str(cfg.get("num_questions", 6)), max_length=2, required=True)
        self.cd = discord.ui.TextInput(label="إعادة المحاولة بعد الرسوب بالأيام (مثال: 1)", default=str(cfg.get("cooldown_days", 1)), max_length=3, required=True)
        self.add_item(self.p_score)
        self.add_item(self.n_q)
        self.add_item(self.cd)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            ps = max(1, min(100, int(self.p_score.value.strip())))
            nq = max(1, min(20, int(self.n_q.value.strip())))
            cd = max(0, int(self.cd.value.strip()))
        except ValueError:
            return await interaction.response.send_message("❌ يرجى إدخال أرقام صحيحة فقط.", ephemeral=True)
        ensure_config(interaction.guild.id)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE config SET pass_score = ?, num_questions = ?, cooldown_days = ? WHERE guild_id = ?", (ps, nq, cd, interaction.guild.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم الحفظ: نسبة النجاح `{ps}%` | الأسئلة `{nq}` | إعادة المحاولة بعد `{cd}` يوم.", ephemeral=True)

class DeployPanelChannelSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="اختر الروم الذي تريد نشر لوحة التقديم فيه...", channel_types=[discord.ChannelType.text], min_values=1, max_values=1)
    async def callback(self, interaction: discord.Interaction):
        target = interaction.guild.get_channel(self.values[0].id)
        if not target:
            return await interaction.response.send_message("❌ تعذر الوصول للروم.", ephemeral=True)
        embed = discord.Embed(
            title="🛡️ بوابة التوظيف والمقابلات الإدارية",
            description=(
                "نرحب بالكفاءات الراغبة في الانضمام إلى طاقم الإدارة والمساهمة في تطوير المجتمع.\n\n"
                "⚙️ **آلية القبول والمقابلة الآلية:**\n"
                "1️⃣ اضغط على زر **التقديم على الإدارة** بالأسفل وعبّئ بياناتك بدقة.\n"
                "2️⃣ بعد القبول المبدئي، توجه لروم الانتظار ليفتح لك البوت جلسة مقابلة سرية فورية.\n"
                "3️⃣ أجب على أسئلة الاختبار قبل انتهاء المؤقت ليتم تصحيحها وترقيتك تلقائياً.\n\n"
                "⚠️ *ملاحظة: في حال وجود قيد إداري سابق (مفصول من الإدارة) يُرفع طلبك للإدارة العليا للموافقة أولاً.*"
            ),
            color=discord.Color.blue()
        )
        embed.set_footer(text=f"{interaction.guild.name} • نظام التوظيف الذكي")
        await target.send(embed=embed, view=ApplyPanelView())
        await interaction.response.send_message(f"✅ تم نشر لوحة التقديم في {target.mention} بنجاح.", ephemeral=True)

class DeployPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=120)
        self.add_item(DeployPanelChannelSelect())

class CorrectAnswerSelectView(discord.ui.View):
    def __init__(self, guild_id: int, q: str, a: str, b: str, c: str, d: str):
        super().__init__(timeout=120)
        self.data = (guild_id, q, a, b, c, d)

    async def save_q(self, interaction: discord.Interaction, letter: str, label_ar: str):
        conn = sqlite3.connect(DB_PATH)
        conn.execute("INSERT INTO questions (guild_id, question, opt_a, opt_b, opt_c, opt_d, correct) VALUES (?, ?, ?, ?, ?, ?, ?)", (*self.data, letter))
        conn.commit()
        conn.close()
        await interaction.response.edit_message(content=f"✅ **تم حفظ السؤال بنجاح!**\n• السؤال: {self.data[1]}\n• الإجابة الصحيحة: **{label_ar}**", view=None)

    @discord.ui.button(label="الصحيح: أ", style=discord.ButtonStyle.success)
    async def ca(self, i: discord.Interaction, b: discord.ui.Button): await self.save_q(i, "A", f"أ ({self.data[2]})")
    @discord.ui.button(label="الصحيح: ب", style=discord.ButtonStyle.success)
    async def cb(self, i: discord.Interaction, b: discord.ui.Button): await self.save_q(i, "B", f"ب ({self.data[3]})")
    @discord.ui.button(label="الصحيح: ج", style=discord.ButtonStyle.success)
    async def cc(self, i: discord.Interaction, b: discord.ui.Button): await self.save_q(i, "C", f"ج ({self.data[4]})")
    @discord.ui.button(label="الصحيح: د", style=discord.ButtonStyle.success)
    async def cd(self, i: discord.Interaction, b: discord.ui.Button): await self.save_q(i, "D", f"د ({self.data[5]})")

class AddQuestionModal(discord.ui.Modal, title="إضافة سؤال جديد لبنك المقابلة"):
    q_text = discord.ui.TextInput(label="نص السؤال", placeholder="اكتب السؤال هنا...", max_length=250, required=True)
    opt_a = discord.ui.TextInput(label="الخيار أ", max_length=100, required=True)
    opt_b = discord.ui.TextInput(label="الخيار ب", max_length=100, required=True)
    opt_c = discord.ui.TextInput(label="الخيار ج", max_length=100, required=True)
    opt_d = discord.ui.TextInput(label="الخيار د", max_length=100, required=True)

    async def on_submit(self, interaction: discord.Interaction):
        view = CorrectAnswerSelectView(interaction.guild.id, self.q_text.value, self.opt_a.value, self.opt_b.value, self.opt_c.value, self.opt_d.value)
        await interaction.response.send_message(f"📝 **اختر الإجابة الصحيحة لإتمام الحفظ:**\n**السؤال:** {self.q_text.value}", view=view, ephemeral=True)

class DeleteQuestionSelect(discord.ui.Select):
    def __init__(self, rows: list):
        opts = [discord.SelectOption(label=f"حذف سؤال #{r['id']}", description=r["question"][:90], value=str(r["id"]), emoji="🗑️") for r in rows[:25]]
        super().__init__(placeholder="اختر سؤالاً مخصصاً لحذفه من بنك الأسئلة...", options=opts)
    async def callback(self, interaction: discord.Interaction):
        qid = int(self.values[0])
        conn = sqlite3.connect(DB_PATH)
        conn.execute("DELETE FROM questions WHERE id = ? AND guild_id = ?", (qid, interaction.guild.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"🗑️ تم حذف السؤال رقم `#{qid}`.", ephemeral=True)

class QuestionsManageView(discord.ui.View):
    def __init__(self, guild_id: int):
        super().__init__(timeout=180)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute("SELECT id, question FROM questions WHERE guild_id = ? ORDER BY id DESC LIMIT 25", (guild_id,)).fetchall()]
        conn.close()
        if rows:
            self.add_item(DeleteQuestionSelect(rows))

    @discord.ui.button(label="إضافة سؤال جديد", style=discord.ButtonStyle.success, emoji="➕", row=1)
    async def add_q(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AddQuestionModal())

class UnblacklistUserSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="1️⃣ اختر عضواً لإزالته من البلاك ليست الإداري...", min_values=1, max_values=1, row=0)
    async def callback(self, interaction: discord.Interaction):
        u = self.values[0]
        conn = sqlite3.connect(DB_PATH)
        conn.execute("DELETE FROM blacklist WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, u.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم رفع القيد الإداري وإزالة {u.mention} من البلاك ليست.", ephemeral=True)

class ResetCooldownUserSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="2️⃣ اختر عضواً لتصفير مدة الانتظار (السماح بالإعادة فوراً)...", min_values=1, max_values=1, row=1)
    async def callback(self, interaction: discord.Interaction):
        u = self.values[0]
        conn = sqlite3.connect(DB_PATH)
        conn.execute("DELETE FROM cooldowns WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, u.id))
        conn.commit()
        conn.close()
        await interaction.response.send_message(f"✅ تم تصفير مدة الانتظار للعضو {u.mention}.", ephemeral=True)

class UsersManageView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)
        self.add_item(UnblacklistUserSelect())
        self.add_item(ResetCooldownUserSelect())

# ==========================================
# القائمة المنسدلة الرئيسية للإدارة العليا (البانل)
# ==========================================
class AdminPanelSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="ضبط الرتب (المرشح / الإدارة / المفصولين)", description="تحديد رتب القبول والانتظار ورتبة مفصول من الإدارة", value="setup_roles", emoji="🎖️"),
            discord.SelectOption(label="ضبط الرومات (المقابلات / السجلات / الصوتي)", description="تحديد رومات المقابلات السرية والسجلات وتصويت المفصولين", value="setup_channels", emoji="📺"),
            discord.SelectOption(label="إعدادات الاختبار ومدة إعادة المحاولة", description="تعديل نسبة النجاح، عدد الأسئلة، وأيام الانتظار بعد الرسوب", value="setup_exam", emoji="⏱️"),
            discord.SelectOption(label="فتح / إغلاق التقديم على الإدارة", description="تبديل حالة بوابة التقديم بين مفتوح ومغلق فوراً", value="toggle_open", emoji="🔓"),
            discord.SelectOption(label="نشر لوحة التقديم للأعضاء", description="اختيار الروم ونشر رسالة التقديم الرسمية مع الزر", value="deploy_panel", emoji="📢"),
            discord.SelectOption(label="إدارة بنك الأسئلة (إضافة / حذف)", description="إضافة أسئلة جديدة للمقابلة أو حذف الأسئلة المخصصة", value="manage_questions", emoji="❓"),
            discord.SelectOption(label="إدارة المتقدمين (فك البلاك ليست / تصفير الوقت)", description="إزالة عضو من القائمة السوداء أو السماح له بإعادة الاختبار", value="manage_users", emoji="👤"),
            discord.SelectOption(label="تحديث بيانات اللوحة", description="تحديث عرض الإعدادات والإحصائيات الحالية في هذه اللوحة", value="refresh_panel", emoji="🔄"),
        ]
        super().__init__(placeholder="أخـتـار الـقـائـمـة الـمُـنـاسـبـة لـك", min_values=1, max_values=1, options=options, custom_id="hr_admin_panel_select_v2")

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ هذه اللوحة مخصصة للإدارة العليا (Administrator) فقط.", ephemeral=True)

        choice = self.values[0]
        guild = interaction.guild

        if choice == "setup_roles":
            await interaction.message.edit(embed=build_admin_panel_embed(guild), view=AdminControlPanelView())
            return await interaction.response.send_message("🎖️ **إعداد الرتب:** اختر الرتب المطلوبة من القوائم أدناه:", view=RolesSetupView(), ephemeral=True)
        elif choice == "setup_channels":
            await interaction.message.edit(embed=build_admin_panel_embed(guild), view=AdminControlPanelView())
            return await interaction.response.send_message("📺 **إعداد الرومات:** اختر الرومات المطلوبة من القوائم أدناه:", view=ChannelsSetupView(), ephemeral=True)
        elif choice == "setup_exam":
            cfg = get_config(guild.id)
            await interaction.response.send_modal(ExamSettingsModal(cfg))
            try:
                await interaction.message.edit(embed=build_admin_panel_embed(guild), view=AdminControlPanelView())
            except discord.HTTPException:
                pass
            return
        elif choice == "toggle_open":
            cfg = get_config(guild.id)
            new_state = 0 if cfg.get("is_open", 1) == 1 else 1
            conn = sqlite3.connect(DB_PATH)
            conn.execute("UPDATE config SET is_open = ? WHERE guild_id = ?", (new_state, guild.id))
            conn.commit()
            conn.close()
            await interaction.message.edit(embed=build_admin_panel_embed(guild), view=AdminControlPanelView())
            return await interaction.response.send_message(f"✅ تم تغيير حالة التقديم إلى: **{'🟢 مفتوح الآن' if new_state == 1 else '🔴 مغلق الآن'}**", ephemeral=True)
        elif choice == "deploy_panel":
            await interaction.message.edit(embed=build_admin_panel_embed(guild), view=AdminControlPanelView())
            return await interaction.response.send_message("📢 **نشر لوحة التقديم:** اختر الروم الذي ستظهر فيه رسالة التقديم:", view=DeployPanelView(), ephemeral=True)
        elif choice == "manage_questions":
            await interaction.message.edit(embed=build_admin_panel_embed(guild), view=AdminControlPanelView())
            return await interaction.response.send_message("❓ **إدارة بنك الأسئلة:**", view=QuestionsManageView(guild.id), ephemeral=True)
        elif choice == "manage_users":
            await interaction.message.edit(embed=build_admin_panel_embed(guild), view=AdminControlPanelView())
            return await interaction.response.send_message("👤 **إدارة المتقدمين:**", view=UsersManageView(), ephemeral=True)
        elif choice == "refresh_panel":
            await interaction.message.edit(embed=build_admin_panel_embed(guild), view=AdminControlPanelView())
            return await interaction.response.send_message("🔄 تم تحديث بيانات لوحة الإدارة العليا.", ephemeral=True)

class AdminControlPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(AdminPanelSelect())

# ==========================================
# أزرار قرار الإدارة العليا للمفصولين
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
        c.execute("SELECT * FROM pending_appeals WHERE message_id = ?", (interaction.message.id,))
        appeal = c.fetchone()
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
                c.execute("INSERT OR REPLACE INTO active_applications (guild_id, user_id, name, age, exp, hours, in_interview) VALUES (?, ?, ?, ?, ?, ?, 0)", (guild.id, user_id, appeal["name"], appeal["age"], appeal["exp"], appeal["hours"]))
                conn.commit()
                conn.close()

                cand_role = guild.get_role(cfg["candidate_role_id"]) if cfg and cfg.get("candidate_role_id") else None
                if cand_role:
                    try:
                        await member.add_roles(cand_role, reason=f"قبول استثناء المفصولين بواسطة {interaction.user}")
                    except discord.HTTPException:
                        pass

                old_embed.color = discord.Color.green()
                old_embed.add_field(name="⚖️ قرار الإدارة العليا", value=f"✅ **تم القبول** ومنحه فرصة المقابلة بواسطة {interaction.user.mention}", inline=False)
                await interaction.response.edit_message(embed=old_embed, view=None)

                vc_id = cfg.get("waiting_vc_id") if cfg else None
                vc = guild.get_channel(vc_id) if vc_id else None
                try:
                    msg = f"🎉 **تمت الموافقة على طلب استثنائك في {guild.name}!**\nتوجه الآن إلى روم الانتظار الصوتي **{vc.name}** لبدء المقابلة." if vc else f"🎉 **تمت الموافقة على طلب استثنائك في {guild.name}!**\nتم فتح غرفة المقابلة السرية لك الآن."
                    await member.send(msg)
                except discord.HTTPException:
                    pass

                if vc_id:
                    if member.voice and member.voice.channel and member.voice.channel.id == vc_id:
                        asyncio.create_task(start_interview_session(guild, member))
                else:
                    asyncio.create_task(start_interview_session(guild, member))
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
    async def accept_btn(self, i: discord.Interaction, b: discord.ui.Button): await self.process_decision(i, True)
    @discord.ui.button(label="رفض", style=discord.ButtonStyle.danger, emoji="❌", custom_id="hr_appeal_reject_v1")
    async def reject_btn(self, i: discord.Interaction, b: discord.ui.Button): await self.process_decision(i, False)

# ==========================================
# واجهة ومحرك الاختبار الآلي
# ==========================================
class QuestionView(discord.ui.View):
    def __init__(self, user_id: int, timeout: float = 30.0):
        super().__init__(timeout=timeout)
        self.user_id = user_id
        self.selected = None

    async def handle(self, interaction: discord.Interaction, choice: str):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("❌ هذه المقابلة خاصة بالمتقدم فقط.", ephemeral=True)
        self.selected = choice
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="أ", style=discord.ButtonStyle.primary, custom_id="ans_a")
    async def ba(self, i: discord.Interaction, b: discord.ui.Button): await self.handle(i, "A")
    @discord.ui.button(label="ب", style=discord.ButtonStyle.primary, custom_id="ans_b")
    async def bb(self, i: discord.Interaction, b: discord.ui.Button): await self.handle(i, "B")
    @discord.ui.button(label="ج", style=discord.ButtonStyle.primary, custom_id="ans_c")
    async def bc(self, i: discord.Interaction, b: discord.ui.Button): await self.handle(i, "C")
    @discord.ui.button(label="د", style=discord.ButtonStyle.primary, custom_id="ans_d")
    async def bd(self, i: discord.Interaction, b: discord.ui.Button): await self.handle(i, "D")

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
    guild_qs = [dict(r) for r in c.execute("SELECT * FROM questions WHERE guild_id = ?", (guild.id,)).fetchall()]
    if len(guild_qs) >= num_q:
        selected_qs = random.sample(guild_qs, num_q)
    else:
        pool = guild_qs + [dict(r) for r in c.execute("SELECT * FROM questions WHERE guild_id = 0").fetchall()]
        selected_qs = random.sample(pool, min(num_q, len(pool)))
    conn.close()

    ch = guild.get_channel(cfg["interview_channel_id"])
    if not ch or not isinstance(ch, discord.TextChannel):
        return

    try:
        thread = await ch.create_thread(name=f"مقابلة-{member.name}", type=discord.ChannelType.private_thread, invitable=False)
        await thread.add_user(member)
    except discord.HTTPException:
        return

    intro = discord.Embed(
        title="🎙️ جلسة المقابلة والاختبار الإداري الآلي",
        description=f"حياك الله {member.mention} في غرفة المقابلة السرية.\n• عدد الأسئلة: **{len(selected_qs)}** | مدة السؤال: **30 ثانية** | النجاح: **{cfg['pass_score']}%**\n⏳ **سيبدأ السؤال الأول خلال 8 ثوانٍ...**",
        color=discord.Color.blurple()
    )
    hud = await thread.send(content=member.mention, embed=intro)
    await asyncio.sleep(8)

    correct_count = 0
    logs = []
    for idx, q in enumerate(selected_qs, 1):
        end_t = int(time.time()) + 30
        qe = discord.Embed(
            title=f"📝 السؤال {idx} من {len(selected_qs)}",
            description=f"**{q['question']}**\n\n**أ)** {q['opt_a']}\n**ب)** {q['opt_b']}\n**ج)** {q['opt_c']}\n**د)** {q['opt_d']}\n\n⏱️ ينتهي الوقت: <t:{end_t}:R>",
            color=discord.Color.gold()
        )
        view = QuestionView(member.id, 30.0)
        try:
            await hud.edit(embed=qe, view=view)
        except discord.HTTPException:
            break
        await view.wait()
        ans = view.selected
        if ans == q["correct"]:
            correct_count += 1
            logs.append(f"✅ س{idx}: صحيح")
        elif ans is None:
            logs.append(f"⏰ س{idx}: انتهى الوقت")
        else:
            logs.append(f"❌ س{idx}: خطأ (اختار {ans} والصحيح {q['correct']})")

    total_q = len(selected_qs)
    score = round((correct_count / total_q) * 100) if total_q else 0
    passed = score >= cfg["pass_score"]

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM active_applications WHERE guild_id = ? AND user_id = ?", (guild.id, member.id))
    cand_role = guild.get_role(cfg["candidate_role_id"]) if cfg.get("candidate_role_id") else None
    staff_role = guild.get_role(cfg["staff_role_id"]) if cfg.get("staff_role_id") else None
    log_ch = guild.get_channel(cfg["log_channel_id"]) if cfg.get("log_channel_id") else None

    if passed:
        try:
            if cand_role and cand_role in member.roles:
                await member.remove_roles(cand_role, reason="اجتياز المقابلة")
            if staff_role:
                await member.add_roles(staff_role, reason="قبول في الإدارة")
        except discord.HTTPException:
            pass
        res_embed = discord.Embed(title="🎉 تهانينا! تم قبولك في طاقم الإدارة", description=f"ألف مبروك {member.mention}!\n📊 **الدرجة:** `{score}%` ({correct_count}/{total_q})\n🎖️ **الرتبة:** {staff_role.mention if staff_role else 'الإدارة'}\n🔒 تُغلق الغرفة خلال 20 ثانية.", color=discord.Color.green())
    else:
        cd_days = cfg.get("cooldown_days") if cfg.get("cooldown_days") is not None else 1
        exp_at = int(time.time()) + (cd_days * 86400)
        c.execute("INSERT OR REPLACE INTO cooldowns (guild_id, user_id, expires_at) VALUES (?, ?, ?)", (guild.id, member.id, exp_at))
        try:
            if cand_role and cand_role in member.roles:
                await member.remove_roles(cand_role, reason="رسوب في المقابلة")
        except discord.HTTPException:
            pass
        res_embed = discord.Embed(title="❌ نعتذر، لم تجتز المقابلة", description=f"شكراً لمحاولتك {member.mention}.\n📊 **درجتك:** `{score}%` ({correct_count}/{total_q}) | المطلوب: `{cfg['pass_score']}%`\n⏳ **إعادة التقديم:** <t:{exp_at}:R>\n🔒 تُغلق الغرفة خلال 20 ثانية.", color=discord.Color.red())

    conn.commit()
    conn.close()
    try:
        await hud.edit(embed=res_embed, view=None)
    except discord.HTTPException:
        pass

    if log_ch:
        rep = discord.Embed(title=f"📋 تقرير مقابلة — {'مقبول ✅' if passed else 'مرفوض ❌'}", color=discord.Color.green() if passed else discord.Color.red())
        rep.add_field(name="المتقدم", value=f"{member.mention} (`{member.id}`)", inline=True)
        rep.add_field(name="النتيجة", value=f"**{score}%** ({correct_count}/{total_q})", inline=True)
        rep.add_field(name="البيانات", value=f"**الاسم:** {app_data['name']} | **العمر:** {app_data['age']} | **التواجد:** {app_data['hours']}\n**الخبرات:** {app_data['exp']}", inline=False)
        rep.add_field(name="الإجابات", value="\n".join(logs), inline=False)
        await log_ch.send(embed=rep)

    await asyncio.sleep(20)
    try:
        await thread.edit(locked=True, archived=True)
    except discord.HTTPException:
        pass

# ==========================================
# نموذج التقديم ولوحة الأعضاء
# ==========================================
class ApplicationModal(discord.ui.Modal, title="نموذج التقديم على طاقم الإدارة"):
    def __init__(self, is_appeal: bool = False, appeal_reason: str = ""):
        super().__init__()
        self.is_appeal = is_appeal
        self.appeal_reason = appeal_reason

    q_name = discord.ui.TextInput(label="الاسم / اللقب", placeholder="مثال: Richard", max_length=40, required=True)
    q_age = discord.ui.TextInput(label="العمر", placeholder="مثال: 18", max_length=5, required=True)
    q_hours = discord.ui.TextInput(label="ساعات تواجدك اليومية", placeholder="مثال: 4 إلى 6 ساعات يومياً", max_length=50, required=True)
    q_exp = discord.ui.TextInput(label="خبراتك الإدارية السابقة / سبب العودة", style=discord.TextStyle.paragraph, placeholder="اذكر خبراتك السابقة (وإذا كنت مفصولاً اكتب سبب رغبتك في العودة)...", max_length=400, required=True)

    async def on_submit(self, interaction: discord.Interaction):
        guild, member = interaction.guild, interaction.user
        cfg = get_config(guild.id)

        if self.is_appeal:
            target_id = cfg.get("appeal_channel_id") or cfg.get("log_channel_id")
            app_ch = guild.get_channel(target_id) if target_id else None
            if not app_ch:
                return await interaction.response.send_message("⛔ حسابك مسجل عليه قيد (مفصول من الإدارة)، ولم يتم تحديد روم مراجعة الاستثناءات بعد.", ephemeral=True)

            emb = discord.Embed(
                title="⚖️ طلب تقديم لشخص مفصول من الإدارة",
                description=f"**يا شباب ترى في شخص مقدم وعليه رتبة مفصول من الإدارة، هل يتم قبوله أو لا؟**\n\n👤 **المتقدم:** {member.mention} (`{member.id}`)\n🚫 **القيد:** `{self.appeal_reason}`",
                color=discord.Color.orange()
            )
            emb.add_field(name="الاسم", value=self.q_name.value, inline=True)
            emb.add_field(name="العمر", value=self.q_age.value, inline=True)
            emb.add_field(name="التواجد", value=self.q_hours.value, inline=True)
            emb.add_field(name="الخبرات / مبرر العودة", value=self.q_exp.value, inline=False)
            emb.set_thumbnail(url=member.display_avatar.url)

            sent = await app_ch.send(content=f"📢 **يا شباب ترى في شخص مقدم ({member.mention}) وكان مفصول من الإدارة، هل يتم قبوله أو لا؟**", embed=emb, view=AppealDecisionView())
            conn = sqlite3.connect(DB_PATH)
            conn.execute("INSERT OR REPLACE INTO pending_appeals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (sent.id, guild.id, member.id, self.q_name.value, self.q_age.value, self.q_exp.value, self.q_hours.value, self.appeal_reason, int(time.time())))
            conn.commit()
            conn.close()
            return await interaction.response.send_message("⏳ **تنبيه:** حسابك مسجل عليه قيد (**مفصول من الإدارة**)، تم رفع طلبك للإدارة العليا للمراجعة.", ephemeral=True)

        conn = sqlite3.connect(DB_PATH)
        conn.execute("INSERT OR REPLACE INTO active_applications VALUES (?, ?, ?, ?, ?, ?, 0)", (guild.id, member.id, self.q_name.value, self.q_age.value, self.q_exp.value, self.q_hours.value))
        conn.commit()
        conn.close()

        cand = guild.get_role(cfg["candidate_role_id"]) if cfg.get("candidate_role_id") else None
        if cand:
            try:
                await member.add_roles(cand, reason="قبول مبدئي")
            except discord.HTTPException:
                pass

        vc_id = cfg.get("waiting_vc_id")
        if vc_id:
            vc = guild.get_channel(vc_id)
            await interaction.response.send_message(f"✅ **تم قبول طلبك المبدئي!** توجه الآن إلى روم الانتظار الصوتي {vc.mention if vc else ''} لبدء المقابلة.", ephemeral=True)
            if member.voice and member.voice.channel and member.voice.channel.id == vc_id:
                asyncio.create_task(start_interview_session(guild, member))
        else:
            await interaction.response.send_message("✅ **تم قبول طلبك المبدئي!** جاري فتح غرفة المقابلة السرية الآن...", ephemeral=True)
            asyncio.create_task(start_interview_session(guild, member))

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

        if c.execute("SELECT in_interview FROM active_applications WHERE guild_id = ? AND user_id = ?", (guild.id, member.id)).fetchone():
            conn.close()
            return await interaction.response.send_message("⚠️ لديك طلب نشط حالياً! توجه لروم الانتظار.", ephemeral=True)
        conn.close()

        if cfg.get("staff_role_id") and any(r.id == cfg["staff_role_id"] for r in member.roles):
            return await interaction.response.send_message("✅ أنت بالفعل ضمن طاقم الإدارة!", ephemeral=True)

        await interaction.response.send_modal(ApplicationModal(is_appeal=False))

@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    if before.roles != after.roles:
        is_user_dismissed(after.guild, after)

@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
    if member.bot or not after.channel or (before.channel and before.channel.id == after.channel.id):
        return
    cfg = get_config(member.guild.id)
    if cfg and cfg.get("waiting_vc_id") and after.channel.id == cfg["waiting_vc_id"]:
        dismissed, _ = is_user_dismissed(member.guild, member)
        if dismissed:
            try:
                await member.move_to(None, reason="مقيد من التقديم الإداري")
            except discord.HTTPException:
                pass
            return
        await start_interview_session(member.guild, member)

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
