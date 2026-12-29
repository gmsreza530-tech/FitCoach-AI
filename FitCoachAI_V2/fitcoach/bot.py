import asyncio, tempfile
from types import SimpleNamespace
from pathlib import Path
from aiogram import Bot,Dispatcher,F
from aiogram.filters import Command,CommandStart
from aiogram.types import Message,CallbackQuery,ReplyKeyboardMarkup,KeyboardButton,ReplyKeyboardRemove,InlineKeyboardMarkup,InlineKeyboardButton,FSInputFile
from aiogram.fsm.state import StatesGroup,State
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from fitcoach.config import BOT_TOKEN,COACH_IDS,ADMIN_IDS,APPROVAL_MODE,UPLOAD_DIR,SUBSCRIPTION_DAYS,SUBSCRIPTION_PLAN_LIMIT,FREE_MODE
from fitcoach.db import *
import logging
from fitcoach.ai import ask, analyze_body_photo, AIServiceError, AIRateLimitError, WorkoutOutputTruncatedError

logger = logging.getLogger(__name__)
from fitcoach.ai_runtime import run_ai_for_user, AIRequestBusy, AIQueueFull
from fitcoach.program_formatter import format_workout_plan, validate_workout_plan, parse_workout_plan, WorkoutFormatError, _profile_days
from fitcoach.excel_import import import_excel
from fitcoach.video_analysis import analyze_video
from fitcoach.coach_engine import analyze_training_safety, evaluate_double_progression, format_progression_feedback
from fitcoach.pain_followup import normalize_pain_choice, parse_pain_callback_data
from fitcoach.training_schedule import parse_training_weekdays, WEEKDAY_FA
from fitcoach.exercise_review import pending_exercises, exercise_review_detail, review_exercise
from fitcoach.exercise_seed import seed_exercise_catalog
from fitcoach.exercise_library import (
    select_approved_exercises, build_catalog_prompt, bind_workout_to_catalog,
    ExerciseCatalogError,
)

class Form(StatesGroup):
    name=State(); age=State(); sex=State(); height=State(); weight=State()
    goal=State(); experience=State(); equipment=State(); days=State(); weekdays=State()
    recovery=State(); limitations=State(); medication=State(); notes=State()
class ProgressForm(StatesGroup): entry=State()
class QuestionForm(StatesGroup): question=State()
class WorkoutLogForm(StatesGroup): program=State(); exercise_choice=State(); exercise=State(); sets=State(); set_entry=State(); reps=State(); weight=State(); rir=State(); notes=State()
class NutritionForm(StatesGroup): meal=State(); calories=State(); protein=State(); carbs=State(); fat=State(); notes=State()
class MeasurementForm(StatesGroup): weight=State(); waist=State(); chest=State(); arm=State(); thigh=State()
class CheckinForm(StatesGroup): sleep=State(); energy=State(); soreness=State(); adherence=State(); notes=State()
class DeleteForm(StatesGroup): confirm=State()
class BodyPhotoForm(StatesGroup): consent=State(); view=State(); photo=State()
class ExtendedMeasurementForm(StatesGroup): hip=State(); shoulder=State(); forearm=State(); calf=State(); neck=State()
class PainFollowupForm(StatesGroup): confirm=State(); details=State()
class PreWorkoutPainForm(StatesGroup): confirm=State(); details=State()

def split_telegram_text(text, limit=3900):
    """Split long plain-text replies without dropping content."""
    text = str(text or "").strip()
    if not text:
        return []
    chunks, current = [], ""
    for paragraph in text.split("\n"):
        while len(paragraph) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(paragraph[:limit])
            paragraph = paragraph[limit:]
        candidate = paragraph if not current else current + "\n" + paragraph
        if len(candidate) > limit:
            if current:
                chunks.append(current)
            current = paragraph
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


async def send_long_text(message: Message, text: str, limit=3900):
    for chunk in split_telegram_text(text, limit=limit):
        await message.answer(chunk)


def kb(show_coach_entry=False):
    keyboard = [
      [KeyboardButton(text="👤 حساب کاربری"),KeyboardButton(text="👛 کیف پول")],
      [KeyboardButton(text="📝 تکمیل پروفایل"),KeyboardButton(text="👤 پروفایل من")],
      [KeyboardButton(text="🏋️ برنامه تمرین"),KeyboardButton(text="🥗 راهنمای تغذیه")],
      [KeyboardButton(text="💬 سؤال از مربی"),KeyboardButton(text="📈 ثبت پیشرفت")],
      [KeyboardButton(text="🔚 پایان گفتگو")],
      [KeyboardButton(text="🎥 تحلیل فرم حرکت"),KeyboardButton(text="📚 برنامه‌های قبلی")],
      [KeyboardButton(text="🏃 ثبت تمرین"),KeyboardButton(text="🍽 ثبت غذا")],
      [KeyboardButton(text="⚖️ اندازه‌گیری بدن"),KeyboardButton(text="🛌 چک‌این روزانه")],
      [KeyboardButton(text="📊 گزارش من"),KeyboardButton(text="ℹ️ راهنما")],
      [KeyboardButton(text="📸 پرونده تصویری"),KeyboardButton(text="📏 اندازه‌های تکمیلی")]
    ]
    if show_coach_entry:
        keyboard.append([KeyboardButton(text="🧑‍🏫 بازگشت به پنل مربی")])
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)

def coach_kb():
    return ReplyKeyboardMarkup(keyboard=[
      [KeyboardButton(text="👥 ورزشکاران من"), KeyboardButton(text="📥 درخواست‌های بررسی")],
      [KeyboardButton(text="📚 دانش اختصاصی"), KeyboardButton(text="📤 راهنمای بارگذاری دانش")],
      [KeyboardButton(text="🏋️ امکانات ورزشی من")]
    ], resize_keyboard=True)

def pre_workout_pain_kb():
    """Inline choices for clarifying whether a historical pain report is current."""
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="درد ندارم", callback_data="prepain:no"),
        InlineKeyboardButton(text="هنوز درد دارم", callback_data="prepain:yes"),
    ]])


def pain_confirm_kb(program_id):
    """Build restart-safe inline choices tied to the approved workout record."""
    program_id = int(program_id)
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="خیر", callback_data=f"pain:no:{program_id}"),
        InlineKeyboardButton(text="بله", callback_data=f"pain:yes:{program_id}"),
    ]])


PAIN_CONFIRMATION_TEXT = (
    "🩺 یک بررسی کوتاه ایمنی: آیا در حال حاضر هنگام تمرین یا در زندگی روزمره "
    "درد یا ناراحتی جسمی داری؟\n"
    "اگر دردی نداری «خیر» و اگر درد داری «بله» را انتخاب کن. "
    "اگر دکمه‌ها نمایش داده نشدند، همین‌جا «خیر» یا «بله» را تایپ کن."
)

PAIN_DETAILS_TEXT = (
    "لطفاً در یک پیام بنویس: محل دقیق درد، آیا همین الان هم وجود دارد، "
    "از چه زمانی شروع شده و شدت آن از ۱ تا ۱۰ چقدر است. "
    "اگر حرکت خاصی درد را ایجاد می‌کند، نام آن حرکت را هم بگو."
)


async def restore_pain_followup_state(state: FSMContext, program):
    """Rebuild the follow-up context from the durable approved program record."""
    await state.clear()
    await state.update_data(
        pain_program_id=int(program["id"]),
        pain_original_plan=program["content"],
        pain_coach_id=program["coach_id"],
        pain_original_request=program.get("request") or "",
    )
    await state.set_state(PainFollowupForm.details)


async def send_pain_confirmation(bot: Bot, chat_id: int, program_id: int):
    """Send and verify the inline keyboard; retry attaching it if Telegram omits it."""
    sent = await bot.send_message(
        chat_id,
        PAIN_CONFIRMATION_TEXT,
        reply_markup=pain_confirm_kb(program_id),
    )
    markup = getattr(sent, "reply_markup", None)
    inline_rows = getattr(markup, "inline_keyboard", None)
    if not inline_rows:
        logger.warning(
            "Pain confirmation message returned without inline keyboard; retrying markup attachment"
        )
        try:
            sent = await bot.edit_message_reply_markup(
                chat_id=chat_id,
                message_id=sent.message_id,
                reply_markup=pain_confirm_kb(program_id),
            )
        except Exception:
            logger.exception("Could not attach pain confirmation inline keyboard")
    markup = getattr(sent, "reply_markup", None)
    inline_rows = getattr(markup, "inline_keyboard", None)
    logger.info(
        "Pain confirmation delivered: chat_id=%s program_id=%s message_id=%s inline_keyboard_attached=%s",
        chat_id,
        program_id,
        getattr(sent, "message_id", None),
        bool(inline_rows),
    )
    return sent


def is_coach(uid): return uid in COACH_IDS or uid in ADMIN_IDS

async def main():
    if not BOT_TOKEN: raise RuntimeError("BOT_TOKEN is missing")
    init(); UPLOAD_DIR.mkdir(exist_ok=True)
    bot=Bot(BOT_TOKEN); dp=Dispatcher(storage=MemoryStorage())
    # Pose analysis is CPU-heavy; serialize it to prevent parallel uploads
    # from exhausting the small production instance. Telegram handlers stay responsive.
    video_semaphore = asyncio.Semaphore(1)

    @dp.message(CommandStart())
    async def start(m: Message, state: FSMContext):
        await state.clear()
        uid = m.from_user.id
        role = "admin" if uid in ADMIN_IDS else ("coach" if uid in COACH_IDS else "athlete")
        register_account(m.from_user, role=role)
        # Safe automatic assignment only when exactly one coach is configured.
        if role == "athlete" and len(COACH_IDS) == 1 and athlete_coach(uid) is None:
            configured_coach_id = next(iter(COACH_IDS))
            # The coach must have opened the bot once so their account role exists.
            coach_account = account_info(configured_coach_id)
            if coach_account and coach_account.get("role") == "coach":
                assign_athlete(uid, configured_coach_id)
        if is_coach(uid):
            await m.answer(
                "به FitCoach AI خوش آمدی. 🧑‍🏫\n"
                "از پنل مربی برای مدیریت استفاده کن؛ برای تمرین شخصی، امکانات ورزشی من را باز کن.",
                reply_markup=coach_kb()
            )
        else:
            await m.answer(
                "به FitCoach AI خوش آمدی. 🏋️\n"
                "ابتدا پروفایل را تکمیل کن. این ربات ابزار آموزشی است و جایگزین پزشک نیست.",
                reply_markup=kb()
            )

    @dp.message(Command("cancel"))
    async def cancel(m:Message,state:FSMContext):
        await state.clear(); await m.answer("عملیات لغو شد.",reply_markup=coach_kb() if is_coach(m.from_user.id) else kb())

    @dp.message(F.text=="📝 تکمیل پروفایل")
    async def begin(m:Message,state:FSMContext):
        await state.clear(); await state.set_state(Form.name); await m.answer("نام یا نام مستعار؟")

    @dp.message(Form.name)
    async def f1(m: Message, state: FSMContext): await state.update_data(name=(m.text or "")[:80]); await state.set_state(Form.age); await m.answer("سن؟ (۱۳ تا ۹۰)")
    @dp.message(Form.age)
    async def f2(m: Message, state: FSMContext):
        try: n=int(m.text)
        except: n=0
        if not 13<=n<=90: return await m.answer("سن معتبر وارد کن.")
        await state.update_data(age=n); await state.set_state(Form.sex); await m.answer("جنسیت (اختیاری): مرد / زن / ترجیح می‌دهم نگویم")
    @dp.message(Form.sex)
    async def f3(m: Message, state: FSMContext): await state.update_data(sex=(m.text or "")[:50]); await state.set_state(Form.height); await m.answer("قد به سانتی‌متر؟")
    @dp.message(Form.height)
    async def f4(m: Message, state: FSMContext):
        try: n=float(m.text.replace(",",".")); assert 100<=n<=230
        except: return await m.answer("قد معتبر بین ۱۰۰ تا ۲۳۰ وارد کن.")
        await state.update_data(height=n); await state.set_state(Form.weight); await m.answer("وزن به کیلوگرم؟")
    @dp.message(Form.weight)
    async def f5(m: Message, state: FSMContext):
        try: n=float(m.text.replace(",",".")); assert 25<=n<=300
        except: return await m.answer("وزن معتبر وارد کن.")
        await state.update_data(weight=n); await state.set_state(Form.goal); await m.answer("هدف: افزایش حجم / کاهش چربی / قدرت / تناسب / آمادگی ورزشی")
    @dp.message(Form.goal)
    async def f6(m: Message, state: FSMContext): await state.update_data(goal=(m.text or "")[:150]); await state.set_state(Form.experience); await m.answer("سابقه و سطح تمرینت؟ مبتدی / متوسط / پیشرفته + توضیح")
    @dp.message(Form.experience)
    async def f7(m: Message, state: FSMContext): await state.update_data(experience=(m.text or "")[:250]); await state.set_state(Form.equipment); await m.answer("امکانات: باشگاه کامل / دمبل خانه / وزن بدن / سایر")
    @dp.message(Form.equipment)
    async def f8(m: Message, state: FSMContext): await state.update_data(equipment=(m.text or "")[:150]); await state.set_state(Form.days); await m.answer("هفته‌ای چند جلسه می‌توانی تمرین کنی؟ ۱ تا ۷")
    @dp.message(Form.days)
    async def f9(m: Message, state: FSMContext):
        try: n=int(m.text); assert 1<=n<=7
        except: return await m.answer("عدد ۱ تا ۷ وارد کن.")
        await state.update_data(days=n)
        await state.set_state(Form.weekdays)
        await m.answer(
            f"معمولاً کدام روزهای هفته تمرین می‌کنی؟ دقیقاً {n} روز را با کاما جدا کن. "
            "مثال: شنبه، دوشنبه، چهارشنبه. اگر برنامه روز مشخصی ندارد بنویس: نامشخص"
        )

    @dp.message(Form.weekdays)
    async def f9_weekdays(m: Message, state: FSMContext):
        data = await state.get_data()
        try:
            weekdays = parse_training_weekdays(m.text or "", int(data.get("days")))
        except (TypeError, ValueError) as exc:
            return await m.answer(str(exc) + " دوباره وارد کن.")
        await state.update_data(training_weekdays=weekdays)
        await state.set_state(Form.recovery)
        await m.answer("وضعیت خواب و ریکاوری؟ (مثلاً ۷ ساعت خواب، استرس متوسط)")
    @dp.message(Form.recovery)
    async def f10(m: Message, state: FSMContext): await state.update_data(recovery=(m.text or "")[:250]); await state.set_state(Form.limitations); await m.answer("تمام آسیب‌ها، بیماری‌ها یا محدودیت‌های پزشکی را با کاما جدا کن. اگر نداری بنویس: خیر")
    @dp.message(Form.limitations)
    async def f11(m: Message, state: FSMContext): await state.update_data(limitations=(m.text or "")[:700]); await state.set_state(Form.medication); await m.answer("داروی منظم مصرف می‌کنی؟ خیر / بله + نام دارو (در صورت تمایل)")
    @dp.message(Form.medication)
    async def f12(m: Message, state: FSMContext): await state.update_data(medication=(m.text or "")[:350]); await state.set_state(Form.notes); await m.answer("توضیحات تکمیلی، حساسیت غذایی یا حرکات ممنوع؟ اگر نداری: ندارد")
    @dp.message(Form.notes)
    async def f13(m: Message, state: FSMContext):
        await state.update_data(notes=(m.text or "")[:700]); d=await state.get_data(); save_profile(m.from_user.id,d); await state.clear()
        await m.answer("پروفایل ذخیره شد. اکنون می‌توانی از امکانات استفاده کنی.",reply_markup=kb(show_coach_entry=is_coach(m.from_user.id)))

    @dp.message(F.text=="👤 حساب کاربری")
    async def show_account(m: Message):
        uid = m.from_user.id
        role = "مدیر" if uid in ADMIN_IDS else ("مربی" if uid in COACH_IDS else "ورزشکار")
        p = profile(uid)
        a = account_info(uid)
        name = (a or {}).get("first_name") or m.from_user.first_name or "کاربر"
        username = f"@{a['username']}" if a and a.get("username") else "ثبت نشده"
        profile_status = "تکمیل‌شده" if p else "تکمیل‌نشده"
        await m.answer(
            "👤 حساب کاربری FitCoach AI\n"
            f"نام: {name}\n"
            f"شناسه تلگرام: `{uid}`\n"
            f"نام کاربری: {username}\n"
            f"نقش: {role}\n"
            f"وضعیت پروفایل ورزشی: {profile_status}\n"
            f"موجودی کیف پول: {wallet_balance(uid):,} تومان"
        )

    @dp.message(F.text=="👛 کیف پول")
    async def show_wallet(m: Message):
        uid = m.from_user.id
        balance = wallet_balance(uid)
        history = wallet_history(uid, limit=5)
        lines = ["👛 کیف پول FitCoach AI", f"موجودی: {balance:,} تومان"]
        if history:
            lines.append("\nآخرین تراکنش‌ها:")
            for item in history:
                sign = "+" if item["amount"] > 0 else ""
                lines.append(
                    f"• {sign}{item['amount']:,} تومان | {item['description'] or item['transaction_type']}"
                )
        else:
            lines.append("\nهنوز تراکنشی ثبت نشده است.")
        lines.append("\nافزایش موجودی و پرداخت آنلاین در مرحله اتصال درگاه فعال خواهد شد.")
        await m.answer("\n".join(lines))

    @dp.message(F.text=="👤 پروفایل من")
    async def show_profile(m):
        p=profile(m.from_user.id)
        if not p: return await m.answer("ابتدا پروفایل را تکمیل کن.")
        keys=[("نام","name"),("سن","age"),("قد","height"),("وزن","weight"),("هدف","goal"),("سابقه","experience"),("تجهیزات","equipment"),("جلسات","days"),("ریکاوری","recovery"),("محدودیت‌ها","limitations"),("دارو","medication"),("توضیحات","notes")]
        lines = [f"{a}: {p.get(b) or '—'}" for a,b in keys]
        weekdays = p.get("training_weekdays")
        lines.insert(8, "روزهای تمرین: " + ("، ".join(WEEKDAY_FA[d] for d in weekdays if d in WEEKDAY_FA) if weekdays else "ثبت نشده"))
        await m.answer("👤 پروفایل:\n"+"\n".join(lines))

    async def generate(m,kind,question,state=None):
        p=profile(m.from_user.id)
        if not p: return await m.answer("ابتدا پروفایل را تکمیل کن.")
        visual_assessment = latest_body_assessment(m.from_user.id)
        if visual_assessment:
            p["visual_assessment"] = visual_assessment
        training_context = build_athlete_training_context(m.from_user.id)
        if training_context:
            p["training_history"] = training_context
        if kind == "workout":
            pain_record = get_pain_status(m.from_user.id)
            safety = analyze_training_safety(
                p.get("limitations"),
                p.get("medication"),
                p.get("training_history"),
                current_pain_status=pain_record.get("status", "unknown"),
                current_pain_details=pain_record.get("details", ""),
            )
            p["safety_context"] = safety
            # Historical pain is not an active restriction until the athlete confirms
            # the current state. Stop before AI/quota and ask with inline choices.
            if safety.get("needs_clarification"):
                if state is not None:
                    await state.clear()
                    await state.update_data(pre_workout_question=question)
                    await state.set_state(PreWorkoutPainForm.confirm)
                return await m.answer(
                    "🩺 در سوابق تمرینی یا محدودیت‌ها سابقه درد ثبت شده است، اما مشخص نیست اکنون هم وجود دارد یا خیر.\n"
                    "برای ایمنی، قبل از ساخت برنامه وضعیت فعلی را مشخص کن. هیچ درخواست AI یا سهمیه‌ای مصرف نمی‌شود.",
                    reply_markup=pre_workout_pain_kb(),
                )
        if kind == "workout" and _profile_days(p) is None:
            return await m.answer(
                "برای ساخت برنامه دقیق، تعداد جلسات تمرین در هفته در پروفایلت مشخص یا معتبر نیست. "
                "از بخش «تکمیل پروفایل» تعداد جلسات را بین ۱ تا ۷ ثبت کن؛ "
                "تا آن زمان هیچ درخواست AI یا سهمیه برنامه مصرف نمی‌شود."
            )
        uid = m.from_user.id
        staff_mode = is_coach(uid)
        # Coaches and admins can use the athlete experience for their own account.
        # Their own ID scopes knowledge and program ownership; athletes still need assignment.
        if not staff_mode:
            allowed, access_message = check_plan_access(uid)
            if not allowed:
                return await m.answer(access_message + "\nبرای فعال‌سازی، با مربی تماس بگیر.")
        coach_id = uid if staff_mode else athlete_coach(uid)
        if coach_id is None:
            return await m.answer("هنوز مربی به حساب تو اختصاص داده نشده است. مدیر باید با دستور /assign شناسه_ورزشکار شناسه_مربی این اتصال را انجام دهد.")
        if kind == "workout":
            try:
                approved_candidates = select_approved_exercises(p, limit=80)
            except Exception as exc:
                logger.error("Approved exercise catalog lookup failed: error_type=%s", type(exc).__name__)
                return await m.answer(
                    "بانک حرکات تأییدشده موقتاً در دسترس نیست؛ برای جلوگیری از پیشنهاد حرکت بررسی‌نشده، "
                    "برنامه‌ای ساخته نشد. لطفاً کمی بعد دوباره تلاش کن."
                )
            if not approved_candidates:
                return await m.answer(
                    "هنوز حرکت تأییدشده و سازگار با تجهیزات و محدودیت‌های پروفایل در بانک حرکات موجود نیست. "
                    "برای حفظ ایمنی، فعلاً برنامه‌ای با حرکت حدسی تولید نمی‌کنم. پس از تأیید علمی حرکات مناسب، "
                    "امکان ساخت برنامه فعال می‌شود."
                )
            p["_approved_exercise_catalog"] = approved_candidates
            p["_approved_exercise_catalog_prompt"] = build_catalog_prompt(approved_candidates)
        await m.answer("در حال ساخت پاسخ بر اساس پروفایل و بانک حرکات تأییدشده... ⏳")
        if kind == "workout":
            quality_warnings = []
            answer = None
            validation_error = None

            # Allow one bounded regeneration after deterministic validation failure.
            # Keep the output budget conservative to reduce Groq TPM reservations.
            for attempt in range(2):
                retry_question = question
                if validation_error:
                    expected_sessions = p.get("days")
                    session_instruction = (
                        f" تعداد جلسات مورد انتظار دقیقاً {expected_sessions} است؛ "
                        f"weekly_schedule باید دقیقاً {expected_sessions} عضو داشته باشد و روز استراحت در آن نیاید."
                        if expected_sessions not in (None, "")
                        else " تعداد جلسات در پروفایل مشخص نیست؛ حدس نزن و سؤال تکمیلی بپرس."
                    )
                    retry_question += (
                        "\n\nاصلاح اجباری خروجی قبلی: اعتبارسنجی برنامه این خطا را گزارش کرد: "
                        + validation_error
                        + ". تمام پروفایل ورزشکار را دوباره مبنا قرار بده."
                        + session_instruction
                        + " یک برنامه کامل و تازه تولید کن؛ فقط JSON معتبر با تمام فیلدهای اجباری. "
                        "خروجی قبلی را ادامه نده، تعداد جلسات را تغییر نده و متن ناقص را تکرار نکن. "
                        "فقط از کلیدها و مقادیر enum دقیق قرارداد استفاده کن؛ JSON باید از نظر نحوی معتبر باشد: "
                        "تمام کلیدها و رشته‌ها داخل دابل‌کوتیشن، بین اعضا و فیلدها کاما، بدون کامای انتهایی، "
                        "بدون توضیح یا Markdown."
                    )
                    if attempt > 0:
                        retry_question += (
                            " این تلاش اصلاحی است؛ ساختار را تا حد ممکن فشرده نگه دار: "
                            "در هر جلسه حداقل تعداد مجاز حرکت، نکته هر حرکت حداکثر ۶۰ نویسه، "
                            "گرم‌کردن و سردکردن کوتاه، حداکثر ۲ نکته عمومی و دقیقاً ۱ تا ۲ نکته تطبیق. "
                            "هیچ فیلد اجباری یا قاعده ایمنی را حذف نکن."
                        )

                provider_retry = 0
                while True:
                    try:
                        raw_answer = await run_ai_for_user(
                            uid, ask, p, retry_question, coach_id, serialize=True,
                            output_format="workout_json",
                            workout_output_tokens=6144,
                        )
                        break
                    except AIRateLimitError as exc:
                        if provider_retry >= 1:
                            logger.warning("Workout provider rate limit persisted after one wait; retry_after=%s", exc.retry_after)
                            return await m.answer(
                                "سرویس هوش مصنوعی هنوز به محدودیت موقت درخواست رسیده است. چند ثانیه صبر کن و دوباره تلاش کن؛ برنامه‌ای ذخیره نشده است."
                            )
                        provider_retry += 1
                        wait_seconds = max(1.0, min(float(exc.retry_after), 60.0))
                        logger.warning("Workout provider rate limited; waiting %.1f seconds before one retry", wait_seconds)
                        await asyncio.sleep(wait_seconds)
                    except AIRequestBusy:
                        return await m.answer("درخواست قبلی تو هنوز در حال پردازش است؛ لطفاً تا دریافت پاسخ صبر کن. سهمیه‌ای مصرف نشده است.")
                    except AIQueueFull:
                        return await m.answer("تعداد درخواست‌های هم‌زمان زیاد است و صف موقتاً پر شده؛ چند دقیقه بعد دوباره تلاش کن. سهمیه‌ای مصرف نشده است.")
                    except WorkoutOutputTruncatedError:
                        if attempt == 0:
                            validation_error = "خروجی قبلی به سقف طول سرویس رسید؛ نسخه فشرده‌تری با توضیحات کوتاه‌تر تولید کن."
                            continue
                        logger.warning("Workout generation stopped after repeated output truncation")
                        return await m.answer("ساخت برنامه به محدودیت طول سرویس رسید و برنامه‌ای ذخیره نشد. کمی بعد دوباره تلاش کن.")
                    except AIServiceError as exc:
                        logger.warning("Workout AI provider rejected request: error_type=%s", type(exc).__name__)
                        return await m.answer("سرویس هوش مصنوعی موقتاً نتوانست برنامه را بسازد. کمی بعد دوباره تلاش کن.")
                    except Exception as exc:
                        logger.error("Workout AI generation failed: error_type=%s", type(exc).__name__)
                        return await m.answer("سرویس هوش مصنوعی موقتاً پاسخ نداد. هیچ برنامه‌ای ذخیره نشد؛ چند دقیقه بعد دوباره تلاش کن.")
                try:
                    structured_workout = parse_workout_plan(raw_answer)
                    structured_workout = bind_workout_to_catalog(
                        structured_workout, p.get("_approved_exercise_catalog") or []
                    )
                    quality_warnings = validate_workout_plan(structured_workout, p)
                    answer = format_workout_plan(structured_workout, p)
                    validation_error = None
                    break
                except (WorkoutFormatError, ExerciseCatalogError) as exc:
                    validation_error = str(exc)
                    # Log only the validator's structural reason, never raw model output or profile data.
                    logger.warning(
                        "Workout validation failed: attempt=%s raw_chars=%s error_type=%s reason=%s",
                        attempt + 1, len(raw_answer or ""), type(exc).__name__, str(exc)[:240],
                    )

            if answer is None:
                return await m.answer(
                    "اعتبارسنجی برنامه ناموفق بود و برای جلوگیری از ارسال برنامه ناقص متوقف شد. "
                    "لطفاً دوباره تلاش کن؛ اگر تکرار شد، گزارش خطای Runtime Logs را برای بررسی بفرست."
                )
        else:
            try:
                answer=await run_ai_for_user(uid, ask, p, question, coach_id)
            except AIRequestBusy:
                return await m.answer("درخواست قبلی تو هنوز در حال پردازش است؛ لطفاً تا دریافت پاسخ صبر کن.")
            except AIQueueFull:
                return await m.answer("صف درخواست‌های هوش مصنوعی موقتاً پر است؛ چند دقیقه بعد دوباره تلاش کن.")
            except Exception as exc:
                print(f"AI provider failure: {type(exc).__name__}: {exc}")
                return await m.answer("سرویس هوش مصنوعی موقتاً پاسخ نداد. هیچ سهمیه‌ای مصرف نشد؛ چند دقیقه بعد دوباره تلاش کن.")
        # Persist the completed plan and consume quota in one DB transaction.
        # Any quality warning or declared health constraint requires human review.
        # Staff are generating a personal plan, not submitting work for their own approval.
        status = "approved" if staff_mode else (
            "pending" if (APPROVAL_MODE == "both" or (kind == "workout" and quality_warnings))
            else "approved"
        )
        pid, ok, msg = create_program_with_quota(
            m.from_user.id, coach_id, kind, question, answer, status,
            structured_content=structured_workout if kind == "workout" else None,
        )
        if not ok:
            return await m.answer(msg + "\nبرای فعال‌سازی، با مربی تماس بگیر.")
        if status=="pending":
            await m.answer(f"درخواست برنامه ثبت شد و برای تأیید مربی ارسال شد. کد پیگیری: {pid}")
            if coach_id:
                try: await bot.send_message(coach_id,f"درخواست جدید برنامه #{pid}\nورزشکار: {m.from_user.id}\nنوع: {kind}\nبرای بررسی: /pending")
                except: pass
        else:
            await send_long_text(m, answer)
            if kind == "workout" and status == "approved" and state is not None:
                await state.clear()
                await state.update_data(
                    pain_program_id=pid,
                    pain_original_plan=answer,
                    pain_coach_id=coach_id,
                    pain_original_request=question,
                )
                await state.set_state(PainFollowupForm.confirm)
                await send_pain_confirmation(bot, m.chat.id, pid)
    async def resume_pre_workout_generation(user, chat, answer, state: FSMContext):
        """Continue the exact workout request after the required safety clarification."""
        data = await state.get_data()
        question = str(data.get("pre_workout_question") or (
            "برنامه تمرینی هفتگی شخصی‌سازی‌شده با جزئیات روزها، حرکت، ست، تکرار، استراحت، RIR و نکات فرم اجرا طراحی کن. محدودیت‌های پزشکی را در نظر بگیر."
        ))
        await state.clear()
        proxy_message = SimpleNamespace(
            from_user=user,
            chat=chat,
            answer=answer,
        )
        await generate(proxy_message, "workout", question, state)

    @dp.message(F.text=="🏋️ برنامه تمرین")
    async def workout(m, state: FSMContext):
        await generate(m,"workout","برنامه تمرینی هفتگی شخصی‌سازی‌شده با جزئیات روزها، حرکت، ست، تکرار، استراحت، RIR و نکات فرم اجرا طراحی کن. محدودیت‌های پزشکی را در نظر بگیر.",state)
    @dp.message(F.text=="🥗 راهنمای تغذیه")
    async def food(m): await generate(m,"nutrition","راهنمای تغذیه عمومی و قابل اجرا برای هدف من بده؛ نمونه وعده و منابع پروتئین ارائه کن. رژیم افراطی نده.")


    @dp.callback_query(F.data.startswith("prepain:"))
    async def pre_workout_pain_choice(c: CallbackQuery, state: FSMContext):
        if not c.message or c.message.chat.id != c.from_user.id:
            return await c.answer("این گزینه فقط در گفت‌وگوی خصوصی با ربات معتبر است.", show_alert=True)
        choice = str(c.data or "").split(":", 1)[-1]
        if choice not in {"yes", "no"} or not profile(c.from_user.id):
            return await c.answer("این درخواست معتبر نیست؛ دوباره برنامه تمرین را باز کن.", show_alert=True)
        await c.answer()
        await c.message.edit_reply_markup(reply_markup=None)
        if choice == "no":
            # Historical pain is now explicitly resolved; resume the same request
            # without asking the athlete to press the workout button again.
            save_pain_status(c.from_user.id, "resolved", "")
            return await resume_pre_workout_generation(
                c.from_user, c.message.chat, c.message.answer, state
            )
        # Keep pre_workout_question in FSM data until the pain details are submitted.
        await state.set_state(PreWorkoutPainForm.details)
        await c.message.answer(
            "متوجه شدم. لطفاً محل درد، سمت بدن، شدت تقریبی از ۱ تا ۱۰، مدت شروع و حرکت یا فعالیت تشدیدکننده را بنویس. "
            "اگر درد شدید، ناگهانی یا همراه با بی‌حسی/تورم قابل‌توجه است، تمرین را متوقف کن و ارزیابی پزشکی بگیر."
        )

    @dp.message(PreWorkoutPainForm.confirm, F.text)
    async def pre_workout_pain_text_choice(m: Message, state: FSMContext):
        choice = normalize_pain_choice(m.text)
        if choice == "no":
            save_pain_status(m.from_user.id, "resolved", "")
            return await resume_pre_workout_generation(
                m.from_user, m.chat, m.answer, state
            )
        if choice == "yes":
            await state.set_state(PreWorkoutPainForm.details)
            return await m.answer(
                "لطفاً محل درد، سمت بدن، شدت تقریبی از ۱ تا ۱۰، مدت شروع و حرکت یا فعالیت تشدیدکننده را بنویس."
            )
        return await m.answer(
            "برای ادامه، «درد ندارم» یا «هنوز درد دارم» را انتخاب کن.",
            reply_markup=pre_workout_pain_kb(),
        )

    @dp.message(PreWorkoutPainForm.details, F.text)
    async def pre_workout_pain_details(m: Message, state: FSMContext):
        report = (m.text or "").strip()[:900]
        if len(report) < 4:
            return await m.answer("لطفاً محل و وضعیت درد را واضح‌تر توضیح بده.")
        data = await state.get_data()
        previous = str(data.get("pre_pain_report") or "").strip()
        combined = (previous + "\n" + report).strip() if previous else report
        p = profile(m.from_user.id)
        if not p:
            await state.clear()
            return await m.answer("پروفایل پیدا نشد؛ ابتدا آن را تکمیل کن.")
        safety = analyze_training_safety(
            p.get("limitations"), p.get("medication"), p.get("training_history"),
            current_pain_status="current", current_pain_details=combined,
        )
        if safety.get("needs_clarification"):
            await state.update_data(pre_pain_report=combined)
            return await m.answer(
                "محل درد را نتوانستم با اطمینان تشخیص بدهم. نام دقیق ناحیه را مشخص کن؛ "
                "مثلاً شانه، زانو، کمر، آرنج، مچ دست یا لگن."
            )
        save_pain_status(m.from_user.id, "current", combined)
        # Re-run the original request using the newly persisted active-pain
        # details. The safety engine will block affected patterns and route the
        # result for coach review; no safety rule is bypassed.
        return await resume_pre_workout_generation(
            m.from_user, m.chat, m.answer, state
        )

    @dp.callback_query(F.data.startswith("pain:"))
    async def pain_followup_choice(c: CallbackQuery, state: FSMContext):
        parsed = parse_pain_callback_data(c.data)
        if not parsed:
            return await c.answer("این گزینه معتبر نیست.", show_alert=True)
        choice, program_id = parsed
        program = get_program(program_id)
        if (
            not program
            or int(program.get("athlete_id") or 0) != c.from_user.id
            or program.get("kind") != "workout"
            or program.get("status") != "approved"
            or (c.message and c.message.chat.id != c.from_user.id)
        ):
            return await c.answer("این درخواست معتبر یا متعلق به حساب تو نیست.", show_alert=True)

        await c.answer()
        if choice == "no":
            await state.clear()
            if c.message:
                await c.message.edit_reply_markup(reply_markup=None)
                await c.message.answer(
                    "✅ ثبت شد؛ در حال حاضر دردی گزارش نکردی. هر زمان خواستی می‌توانی از منوی اصلی ادامه بدهی.",
                    reply_markup=kb(show_coach_entry=is_coach(c.from_user.id)),
                )
            return

        # The program ID in callback_data lets us recover after a process restart,
        # even though the configured FSM storage is in-memory.
        await restore_pain_followup_state(state, program)
        if c.message:
            await c.message.edit_reply_markup(reply_markup=None)
            await c.message.answer(PAIN_DETAILS_TEXT, reply_markup=ReplyKeyboardRemove())

    @dp.message(PainFollowupForm.confirm, F.text)
    async def pain_followup_text_choice(m: Message, state: FSMContext):
        choice = normalize_pain_choice(m.text)
        if not choice:
            data = await state.get_data()
            program_id = data.get("pain_program_id")
            await m.answer(
                "پاسخ را دقیقاً با «خیر» یا «بله» وارد کن؛ یا از دکمه‌های زیر سؤال استفاده کن.",
                reply_markup=pain_confirm_kb(program_id) if program_id else None,
            )
            return

        if choice == "no":
            await state.clear()
            await m.answer(
                "✅ ثبت شد؛ در حال حاضر دردی گزارش نکردی. هر زمان خواستی می‌توانی از منوی اصلی ادامه بدهی.",
                reply_markup=kb(show_coach_entry=is_coach(m.from_user.id)),
            )
            return

        data = await state.get_data()
        try:
            program_id = int(data.get("pain_program_id"))
        except (TypeError, ValueError):
            await state.clear()
            return await m.answer(
                "اطلاعات پیگیری این برنامه در دسترس نیست. لطفاً از مربی بخواه برنامه را دوباره بررسی کند.",
                reply_markup=kb(show_coach_entry=is_coach(m.from_user.id)),
            )
        program = get_program(program_id)
        if (
            not program
            or int(program.get("athlete_id") or 0) != m.from_user.id
            or program.get("kind") != "workout"
            or program.get("status") != "approved"
        ):
            await state.clear()
            return await m.answer(
                "برنامه مربوط به این پیگیری پیدا نشد؛ لطفاً با مربی تماس بگیر.",
                reply_markup=kb(show_coach_entry=is_coach(m.from_user.id)),
            )
        await restore_pain_followup_state(state, program)
        await m.answer(PAIN_DETAILS_TEXT, reply_markup=ReplyKeyboardRemove())

    @dp.message(PainFollowupForm.details, F.text)
    async def pain_followup_details(m: Message, state: FSMContext):
        pain_report = (m.text or "").strip()[:900]
        if len(pain_report) < 4:
            return await m.answer("لطفاً محل درد و وضعیت فعلی آن را با جزئیات بیشتری توضیح بده.")
        data = await state.get_data()
        uid = m.from_user.id
        p = profile(uid)
        if not p:
            await state.clear()
            return await m.answer("پروفایل پیدا نشد؛ ابتدا پروفایل ورزشی را تکمیل کن.", reply_markup=kb())
        data = await state.get_data()
        earlier_report = str(data.get("pain_report") or "").strip()
        if earlier_report:
            pain_report = earlier_report + "\nتوضیح تکمیلی ورزشکار: " + pain_report

        previous_limitations = str(p.get("limitations") or "").strip()
        p["limitations"] = (previous_limitations + "\nدرد فعلی گزارش‌شده پس از تولید برنامه: " + pain_report).strip()
        p["safety_context"] = analyze_training_safety(
            p.get("limitations"), p.get("medication"), p.get("training_history")
        )
        # Unknown pain location must be clarified before any exercise substitution.
        # Keep the original plan untouched and preserve the full report in FSM data.
        if p["safety_context"].get("pain_signal") and p["safety_context"].get("needs_clarification"):
            await state.update_data(pain_report=pain_report)
            return await m.answer(
                "برای اینکه حرکت نامناسب پیشنهاد ندهم، محل درد را دقیق‌تر مشخص کن: "
                "شانه، زانو، کمر، آرنج، مچ، لگن یا ناحیه دیگری؟ "
                "اگر چند ناحیه درگیر است، همه را بنویس."
            )
        try:
            approved_candidates = select_approved_exercises(p, limit=80)
        except Exception as exc:
            logger.error("Approved exercise catalog lookup failed during pain revision: error_type=%s", type(exc).__name__)
            await state.clear()
            return await m.answer("بانک حرکات تأییدشده در دسترس نیست؛ برنامه قبلی بدون تغییر حفظ شد.")
        if not approved_candidates:
            await state.clear()
            return await m.answer(
                "برای وضعیت فعلی، حرکت تأییدشده و سازگار در بانک پیدا نشد؛ "
                "برنامه قبلی را خودکار تغییر ندادم و باید مربی/متخصص آن را بررسی کند."
            )
        p["_approved_exercise_catalog"] = approved_candidates
        p["_approved_exercise_catalog_prompt"] = build_catalog_prompt(approved_candidates)
        await m.answer("اطلاعات درد دریافت شد؛ در حال بازبینی برنامه با حرکات تأییدشده... ⏳")
        original_plan = data.get("pain_original_plan") or ""
        coach_id = data.get("pain_coach_id")
        pid = data.get("pain_program_id")
        revision_request = (
            "برنامه تمرینی موجود را با توجه به گزارش درد جدید ورزشکار بازبینی و اصلاح کن.\n"
            "برنامه قبلی:\n" + original_plan + "\n\n"
            "گزارش جدید ورزشکار درباره درد:\n" + pain_report + "\n\n"
            "الزامات: ساختار هفتگی و تعداد جلسات برنامه قبلی را حفظ کن؛ "
            "حرکت‌ها یا الگوهایی را که ممکن است ناحیه دردناک را تحریک کنند حذف یا با گزینه مناسب‌تر جایگزین کن؛ "
            "برای حرکت جایگزین، ست، تکرار، استراحت و RIR مشخص کن؛ "
            "درد را تشخیص پزشکی نده و توصیه به تمرین از میان درد نکن. "
            "اگر اطلاعات برای انتخاب ایمن کافی نیست، به‌جای حدس‌زدن، در توضیحات برنامه محدودیت را روشن کن. "
            "خروجی باید برنامه کامل و معتبر در قالب JSON استاندارد برنامه تمرینی باشد."
        )
        revised = None
        revised_structured = None
        validation_error = None
        for attempt in range(2):
            prompt = revision_request
            if validation_error:
                prompt += "\nخروجی قبلی این خطای اعتبارسنجی را داشت: " + validation_error + ". کل برنامه را اصلاح و JSON معتبر تولید کن."
            try:
                raw = await run_ai_for_user(
                    uid, ask, p, prompt, coach_id, serialize=True, output_format="workout_json"
                )
                revised_structured = parse_workout_plan(raw)
                revised_structured = bind_workout_to_catalog(
                    revised_structured, p.get("_approved_exercise_catalog") or []
                )
                validate_workout_plan(revised_structured, p)
                revised = format_workout_plan(revised_structured, p)
                break
            except (WorkoutFormatError, ExerciseCatalogError) as exc:
                validation_error = str(exc)
            except Exception as exc:
                print(f"Pain-based workout revision provider failure: {type(exc).__name__}: {exc}")
                await state.clear()
                return await m.answer(
                    "بازبینی هوش مصنوعی انجام نشد؛ برنامه قبلی دست‌نخورده باقی ماند. "
                    "چند دقیقه بعد دوباره تلاش کن یا با مربی بررسی کن.",
                    reply_markup=kb(show_coach_entry=is_coach(uid)),
                )
        if revised is None:
            await state.clear()
            return await m.answer(
                "نسخه اصلاح‌شده از اعتبارسنجی برنامه عبور نکرد؛ برنامه قبلی تغییر نکرده است. "
                "گزارش خطا برای بررسی فنی لازم است.",
                reply_markup=kb(show_coach_entry=is_coach(uid)),
            )
        if not update_program_content(pid, uid, revised, pain_report, structured_content=revised_structured):
            await state.clear()
            return await m.answer(
                "نسخه اصلاح‌شده تولید شد اما ذخیره آن در پرونده برنامه انجام نشد؛ "
                "برنامه قبلی حفظ شده است. لطفاً با پشتیبانی تماس بگیر.",
                reply_markup=kb(show_coach_entry=is_coach(uid)),
            )
        await state.clear()
        await m.answer("✅ برنامه با توجه به درد گزارش‌شده بازبینی شد. نسخه اصلاح‌شده:")
        await send_long_text(m, revised)
        await m.answer(
            "اگر درد شدید، ناگهانی، رو به تشدید یا همراه با تورم/بی‌حسی است، تمرین را متوقف کن "
            "و برای ارزیابی به متخصص سلامت مراجعه کن. این بازبینی جایگزین تشخیص پزشکی نیست.",
            reply_markup=kb(show_coach_entry=is_coach(uid)),
        )


    async def process_coach_message(m: Message):
        uid = m.from_user.id
        p = profile(uid)
        if not p:
            end_conversation(uid)
            return await m.answer("ابتدا پروفایل را تکمیل کن.")
        question = (m.text or "").strip()
        if not question:
            return await m.answer("لطفاً پیام متنی بفرست.")
        question = question[:6000]
        # Staff accounts use their own coach scope for personal AI chat;
        # regular athletes must have an assigned coach.
        coach_id = uid if is_coach(uid) else athlete_coach(uid)
        if coach_id is None:
            return await m.answer("هنوز مربی به حساب تو اختصاص داده نشده است. مدیر باید اتصال مربی را انجام دهد.")
        visual_assessment = latest_body_assessment(uid)
        if visual_assessment:
            p["visual_assessment"] = visual_assessment
        training_context = build_athlete_training_context(uid)
        if training_context:
            p["training_history"] = training_context
        history = get_conversation_history(uid, limit=6)
        add_conversation_message(uid, "user", question)
        await m.answer("در حال بررسی سؤالت... ⏳")
        try:
            answer = await run_ai_for_user(uid, ask, p, question, coach_id, history=history)
        except Exception as exc:
            print(f"Coach chat AI provider failure: {type(exc).__name__}: {exc}")
            return await m.answer("سرویس هوش مصنوعی موقتاً در دسترس نیست؛ پیام تو ذخیره شد و می‌توانی دوباره تلاش کنی.")
        add_conversation_message(uid, "assistant", answer)
        await send_long_text(m, answer)

    @dp.message(F.text=="💬 سؤال از مربی")
    async def ask_start(m: Message, state: FSMContext):
        if not profile(m.from_user.id):
            return await m.answer("ابتدا پروفایل را تکمیل کن.")
        start_conversation(m.from_user.id)
        await state.set_state(QuestionForm.question)
        if get_conversation_history(m.from_user.id, limit=12):
            await m.answer("💬 گفت‌وگو فعال شد؛ تاریخچه قبلی هم در دسترس است. برای پایان /end_chat را بزن.")
        else:
            await m.answer("💬 گفت‌وگو فعال شد. پیام‌هایت را یکی‌یکی بفرست. برای پایان /end_chat یا دکمه «🔚 پایان گفتگو» را بزن.")

    @dp.message(Command("end_chat"))
    async def end_chat_command(m: Message, state: FSMContext):
        end_conversation(m.from_user.id)
        await state.clear()
        await m.answer("گفت‌وگو پایان یافت؛ تاریخچه محفوظ است.", reply_markup=kb(show_coach_entry=is_coach(m.from_user.id)))

    @dp.message(F.text=="🔚 پایان گفتگو")
    async def end_chat_button(m: Message, state: FSMContext):
        end_conversation(m.from_user.id)
        await state.clear()
        await m.answer("گفت‌وگو پایان یافت؛ تاریخچه محفوظ است.", reply_markup=kb())

    @dp.message(QuestionForm.question, F.text)
    async def ask_user(m: Message):
        if not is_conversation_active(m.from_user.id):
            return await m.answer("گفت‌وگوی فعالی نداری. برای شروع «💬 سؤال از مربی» را بزن.")
        await process_coach_message(m)

    @dp.message(F.text=="📈 ثبت پیشرفت")
    async def progress_start(m: Message, state: FSMContext): await state.set_state(ProgressForm.entry); await m.answer("وزن، رکوردها، تعداد تکرار، احساس تمرین یا تغییراتت را بنویس.")
    @dp.message(ProgressForm.entry)
    async def progress_save(m: Message, state: FSMContext):
        add_progress(m.from_user.id,(m.text or "")[:1000]); await state.clear(); await m.answer("پیشرفت ثبت شد.")
    @dp.message(F.text=="📚 برنامه‌های قبلی")
    async def old_programs(m):
        with db() as c:
            rows=c.execute("SELECT id,kind,status,created_at,content FROM programs WHERE athlete_id=? ORDER BY id DESC LIMIT 5",(m.from_user.id,)).fetchall()
        if not rows: return await m.answer("هنوز برنامه‌ای ثبت نشده.")
        for r in rows:
            await m.answer(f"برنامه #{r['id']} | {r['kind']} | {r['status']}\n{r['content'][:3500]}")

    # Structured workout logging
    @dp.message(F.text=="🏃 ثبت تمرین")
    async def workout_log_start(m: Message, state: FSMContext):
        if not profile(m.from_user.id):
            return await m.answer("ابتدا پروفایل را تکمیل کن.")
        await state.clear()
        programs = list_approved_workout_programs(m.from_user.id)
        if programs:
            await state.update_data(
                available_program_ids=[item["id"] for item in programs]
            )
            lines = [
                "برای اتصال عملکرد به نسخه دقیق برنامه، یکی از برنامه‌های تأییدشده را انتخاب کن:",
                "۰) ثبت آزاد (بدون اتصال به برنامه)",
            ]
            for index, item in enumerate(programs, start=1):
                lines.append(
                    f"{index}) برنامه #{item['id']} | {str(item.get('created_at') or '')[:10]}"
                )
            await state.set_state(WorkoutLogForm.program)
            return await m.answer("\n".join(lines))
        await state.set_state(WorkoutLogForm.exercise)
        await m.answer("برنامه ساختاریافته تأییدشده‌ای پیدا نشد؛ ثبت آزاد انجام می‌شود. نام حرکت؟")

    @dp.message(WorkoutLogForm.program, F.text)
    async def wl_program(m: Message, state: FSMContext):
        try:
            choice = int((m.text or "").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).strip())
        except ValueError:
            return await m.answer("شماره برنامه را وارد کن؛ برای ثبت آزاد عدد ۰.")
        data = await state.get_data()
        if choice == 0:
            await state.set_state(WorkoutLogForm.exercise)
            return await m.answer("نام حرکت؟")
        ids = data.get("available_program_ids", [])
        if not 1 <= choice <= len(ids):
            return await m.answer("شماره برنامه معتبر نیست؛ دوباره انتخاب کن.")
        selected = get_workout_program_exercises(m.from_user.id, ids[choice - 1])
        if not selected or not selected["exercises"]:
            return await m.answer("برنامه یا فهرست حرکات آن در دسترس نیست؛ دوباره از ثبت تمرین شروع کن.")
        exercises = selected["exercises"]
        await state.update_data(
            program_id=selected["program"]["id"],
            program_exercises=exercises,
        )
        lines = ["حرکتی را که انجام دادی انتخاب کن:"]
        for index, item in enumerate(exercises, start=1):
            exercise = item["exercise"]
            lines.append(
                f"{index}) {item.get('day') or 'روز برنامه'} — {exercise.get('name') or 'حرکت بدون نام'}"
            )
        await state.set_state(WorkoutLogForm.exercise_choice)
        await m.answer("\n".join(lines))

    @dp.message(WorkoutLogForm.exercise_choice, F.text)
    async def wl_exercise_choice(m: Message, state: FSMContext):
        try:
            choice = int((m.text or "").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).strip())
        except ValueError:
            return await m.answer("شماره حرکت را وارد کن.")
        data = await state.get_data()
        exercises = data.get("program_exercises", [])
        if not 1 <= choice <= len(exercises):
            return await m.answer("شماره حرکت معتبر نیست؛ دوباره انتخاب کن.")
        selected = exercises[choice - 1]
        exercise = selected["exercise"]
        await state.update_data(
            exercise_index=selected["exercise_index"],
            exercise=exercise.get("name") or "حرکت نامشخص",
            prescription=exercise,
        )
        target_sets = exercise.get("sets", "نامشخص")
        target_reps = exercise.get("reps", "نامشخص")
        await state.set_state(WorkoutLogForm.sets)
        await m.answer(
            f"حرکت: {exercise.get('name')}\n"
            f"تجویز برنامه: {target_sets} ست × {target_reps} تکرار\n"
            "چند ست واقعاً انجام دادی؟ عدد ۱ تا ۳۰."
        )

    @dp.message(WorkoutLogForm.exercise, F.text)
    async def wl1(m: Message, state: FSMContext):
        name = (m.text or "").strip()
        if not name:
            return await m.answer("نام حرکت را وارد کن.")
        await state.update_data(exercise=name[:100])
        await state.set_state(WorkoutLogForm.sets)
        await m.answer("چند ست؟")

    @dp.message(WorkoutLogForm.sets, F.text)
    async def wl2(m: Message, state: FSMContext):
        try:
            digits = (m.text or "").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
            count = int(digits.strip())
            assert 1 <= count <= 30
        except (ValueError, AssertionError):
            return await m.answer("تعداد ست باید عددی بین ۱ تا ۳۰ باشد.")
        data = await state.get_data()
        await state.update_data(set_count=count)
        if data.get("program_id"):
            await state.update_data(set_index=0, logged_sets=[])
            await state.set_state(WorkoutLogForm.set_entry)
            return await m.answer(
                "برای هر ست یک پیام با قالب «تکرار،وزنه،RIR» بفرست.\n"
                "مثال: ۱۰،۴۰،۲\n"
                "اگر RIR را نمی‌دانی، خط تیره بگذار: ۱۰،۴۰،-"
            )
        await state.set_state(WorkoutLogForm.reps)
        await m.answer("تکرار هر ست؟ مثلاً ۱۰،۱۰،۸")

    @dp.message(WorkoutLogForm.set_entry, F.text)
    async def wl_set_entry(m: Message, state: FSMContext):
        raw = (m.text or "").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
        parts = [part.strip() for part in raw.replace("،", ",").split(",")]
        if len(parts) != 3:
            return await m.answer("قالب هر ست باید دقیقاً «تکرار،وزنه،RIR» باشد؛ مثال: ۱۰،۴۰،۲")
        try:
            reps_value = int(parts[0])
            weight_value = float(parts[1])
            rir_value = None if parts[2] in {"-", "نامشخص", "?"} else float(parts[2])
            if not 1 <= reps_value <= 100 or not 0 <= weight_value <= 1000:
                raise ValueError
            if rir_value is not None and not 0 <= rir_value <= 5:
                raise ValueError
        except ValueError:
            return await m.answer("تکرار باید ۱ تا ۱۰۰، وزنه ۰ تا ۱۰۰۰ کیلو و RIR عدد ۰ تا ۵ یا خط تیره باشد.")
        data = await state.get_data()
        logged_sets = list(data.get("logged_sets", []))
        logged_sets.append({"reps": reps_value, "weight": weight_value, "rir": rir_value})
        set_index = len(logged_sets)
        await state.update_data(logged_sets=logged_sets, set_index=set_index)
        if set_index < int(data.get("set_count", 0)):
            return await m.answer(f"ست {set_index + 1}: تکرار،وزنه،RIR را وارد کن.")
        await state.set_state(WorkoutLogForm.notes)
        await m.answer("یادداشت اجرا یا درد/ناراحتی؟ اگر موردی نیست «خیر» بنویس.")

    @dp.message(WorkoutLogForm.reps, F.text)
    async def wl3(m: Message, state: FSMContext):
        await state.update_data(reps=(m.text or "")[:80])
        await state.set_state(WorkoutLogForm.weight)
        await m.answer("وزنه به کیلوگرم؟ برای وزن بدن ۰ بنویس.")

    @dp.message(WorkoutLogForm.weight, F.text)
    async def wl4(m: Message, state: FSMContext):
        try:
            value = float((m.text or "").replace(",", "."))
            assert 0 <= value <= 1000
        except (ValueError, AssertionError):
            return await m.answer("وزنه معتبر وارد کن.")
        await state.update_data(weight=value)
        await state.set_state(WorkoutLogForm.rir)
        await m.answer("RIR چند بود؟ عدد ۰ تا ۵ یا «نامشخص». اگر مطمئن نیستی، نامشخص را انتخاب کن.")

    @dp.message(WorkoutLogForm.rir, F.text)
    async def wl5(m: Message, state: FSMContext):
        try:
            value = None if "نامشخص" in (m.text or "") else float((m.text or "").replace(",", "."))
            assert value is None or 0 <= value <= 5
        except (ValueError, AssertionError):
            return await m.answer("RIR باید بین ۰ تا ۵ یا نامشخص باشد.")
        await state.update_data(rir=value)
        await state.set_state(WorkoutLogForm.notes)
        await m.answer("یادداشت یا میزان درد/ناراحتی؟ اگر نداری بنویس خیر.")

    @dp.message(WorkoutLogForm.notes, F.text)
    async def wl6(m: Message, state: FSMContext):
        data = await state.get_data()
        note = (m.text or "")[:500]
        if data.get("program_id"):
            log_id = add_structured_workout_log(
                m.from_user.id, data["program_id"], data["exercise_index"],
                data.get("logged_sets", []), notes=note,
            )
            summary = (
                f"حرکت: {data.get('exercise')}\n"
                f"ست‌های ثبت‌شده: {len(data.get('logged_sets', []))}\n"
                "هر ست با تکرار، وزنه و RIR جداگانه ذخیره شد و به نسخه دقیق برنامه متصل است."
            )
            try:
                history = get_exercise_progression_history(
                    m.from_user.id, data["program_id"], data["exercise_index"]
                )
                if history and history[0].get("prescription"):
                    progression = evaluate_double_progression(
                        data.get("exercise"),
                        history[0]["prescription"],
                        history,
                    )
                    summary += "\n\n" + format_progression_feedback(progression)
            except Exception:
                logger.exception("Progression evaluation failed after workout log %s", log_id)
                summary += (
                    "\n\nارزیابی روند این حرکت فعلاً در دسترس نیست؛ "
                    "ثبت تمرین با موفقیت ذخیره شده و اطلاعات آن از بین نرفته است."
                )
        else:
            add_workout(
                m.from_user.id, data["exercise"], data["set_count"],
                data["reps"], data["weight"], data["rir"], note,
            )
            summary = "ثبت آزاد تمرین انجام شد؛ این رکورد به برنامه خاصی متصل نیست."
        await state.clear()
        await m.answer("✅ تمرین ثبت شد.\n" + summary)

    # Nutrition log
    @dp.message(F.text=="🍽 ثبت غذا")
    async def food_log_start(m: Message, state: FSMContext):
        await state.clear(); await state.set_state(NutritionForm.meal); await m.answer("نام وعده یا غذا؟")
    @dp.message(NutritionForm.meal)
    async def nf1(m: Message, state: FSMContext): await state.update_data(meal=(m.text or "")[:100]); await state.set_state(NutritionForm.calories); await m.answer("کالری تقریبی؟")
    async def nutrition_number(m,s,key,next_state,prompt,maximum):
        try: v=float(m.text.replace(",",".")); assert 0<=v<=maximum
        except: return await m.answer(f"عدد معتبر بین صفر تا {maximum} وارد کن.")
        await s.update_data(**{key:v}); await s.set_state(next_state); await m.answer(prompt)
    @dp.message(NutritionForm.calories)
    async def nf2(m: Message, state: FSMContext): await nutrition_number(m,state,"calories",NutritionForm.protein,"پروتئین به گرم؟",10000)
    @dp.message(NutritionForm.protein)
    async def nf3(m: Message, state: FSMContext): await nutrition_number(m,state,"protein",NutritionForm.carbs,"کربوهیدرات به گرم؟",10000)
    @dp.message(NutritionForm.carbs)
    async def nf4(m: Message, state: FSMContext): await nutrition_number(m,state,"carbs",NutritionForm.fat,"چربی به گرم؟",10000)
    @dp.message(NutritionForm.fat)
    async def nf5(m: Message, state: FSMContext): await nutrition_number(m,state,"fat",NutritionForm.notes,"یادداشت اختیاری؟",10000)
    @dp.message(NutritionForm.notes)
    async def nf6(m: Message, state: FSMContext):
        d=await state.get_data(); add_nutrition(m.from_user.id,d["meal"],d["calories"],d["protein"],d["carbs"],d["fat"],(m.text or "")[:250]); await state.clear(); await m.answer("✅ وعده غذایی ثبت شد.")

    # Body measurements
    @dp.message(F.text=="⚖️ اندازه‌گیری بدن")
    async def measure_start(m: Message, state: FSMContext):
        await state.clear(); await state.set_state(MeasurementForm.weight); await m.answer("وزن فعلی به کیلوگرم؟")
    async def optional_measure(m,s,key,next_state,prompt,low,high):
        t=(m.text or "").strip()
        if t in ("-","ندارم","خالی"): v=None
        else:
            try: v=float(t.replace(",",".")); assert low<=v<=high
            except: return await m.answer(f"عدد بین {low} تا {high} یا «ندارم» وارد کن.")
        await s.update_data(**{key:v}); await s.set_state(next_state); await m.answer(prompt)
    @dp.message(MeasurementForm.weight)
    async def ms1(m: Message, state: FSMContext): await optional_measure(m,state,"weight",MeasurementForm.waist,"دور کمر به سانتی‌متر؟ یا ندارم",25,250)
    @dp.message(MeasurementForm.waist)
    async def ms2(m: Message, state: FSMContext): await optional_measure(m,state,"waist",MeasurementForm.chest,"دور سینه؟ یا ندارم",25,250)
    @dp.message(MeasurementForm.chest)
    async def ms3(m: Message, state: FSMContext): await optional_measure(m,state,"chest",MeasurementForm.arm,"دور بازو؟ یا ندارم",10,100)
    @dp.message(MeasurementForm.arm)
    async def ms4(m: Message, state: FSMContext): await optional_measure(m,state,"arm",MeasurementForm.thigh,"دور ران؟ یا ندارم",15,150)
    @dp.message(MeasurementForm.thigh)
    async def ms5(m: Message, state: FSMContext):
        d=await state.get_data(); t=(m.text or "").strip()
        try: thigh=None if t in ("-","ندارم","خالی") else float(t.replace(",",".")); assert thigh is None or 15<=thigh<=150
        except: return await m.answer("عدد معتبر یا «ندارم» وارد کن.")
        add_measurement(m.from_user.id,d["weight"],d.get("waist"),d.get("chest"),d.get("arm"),thigh); await state.clear(); await m.answer("✅ اندازه‌گیری ثبت شد.")

    # Daily check-in
    @dp.message(F.text=="🛌 چک‌این روزانه")
    async def ci_start(m: Message, state: FSMContext):
        await state.clear(); await state.set_state(CheckinForm.sleep); await m.answer("دیشب چند ساعت خوابیدی؟")
    @dp.message(CheckinForm.sleep)
    async def ci1(m: Message, state: FSMContext):
        try: v=float(m.text.replace(",",".")); assert 0<=v<=24
        except: return await m.answer("عدد ساعت خواب بین صفر تا ۲۴ وارد کن.")
        await state.update_data(sleep=v); await state.set_state(CheckinForm.energy); await m.answer("انرژی امروز از ۱ تا ۵؟")
    @dp.message(CheckinForm.energy)
    async def ci2(m: Message, state: FSMContext):
        try: v=int(m.text); assert 1<=v<=5
        except: return await m.answer("عدد ۱ تا ۵ وارد کن.")
        await state.update_data(energy=v); await state.set_state(CheckinForm.soreness); await m.answer("کوفتگی/درد عضلانی از ۱ تا ۵؟ اگر درد تیز یا غیرعادی داری توضیح بده.")
    @dp.message(CheckinForm.soreness)
    async def ci3(m: Message, state: FSMContext):
        try: v=int(m.text); assert 1<=v<=5
        except: return await m.answer("عدد ۱ تا ۵ وارد کن.")
        await state.update_data(soreness=v); await state.set_state(CheckinForm.adherence); await m.answer("پایبندی به برنامه امروز از ۱ تا ۵؟")
    @dp.message(CheckinForm.adherence)
    async def ci4(m: Message, state: FSMContext):
        try: v=int(m.text); assert 1<=v<=5
        except: return await m.answer("عدد ۱ تا ۵ وارد کن.")
        await state.update_data(adherence=v); await state.set_state(CheckinForm.notes); await m.answer("یادداشت اختیاری؛ اگر نداری بنویس خیر.")
    @dp.message(CheckinForm.notes)
    async def ci5(m: Message, state: FSMContext):
        d=await state.get_data(); add_checkin(m.from_user.id,d["sleep"],d["energy"],d["soreness"],d["adherence"],(m.text or "")[:250]); await state.clear()
        warning="\nاگر درد شدید، تیز، رو به افزایش یا همراه با تورم/بی‌حسی است، تمرین را متوقف و ارزیابی تخصصی دریافت کن." if d["soreness"]>=4 else ""
        await m.answer("✅ چک‌این ثبت شد."+warning)

    @dp.message(F.text=="📊 گزارش من")
    async def my_report(m):
        uid=m.from_user.id
        w=recent_rows("workout_logs",uid,7); n=recent_rows("nutrition_logs",uid,20); b=recent_rows("body_measurements",uid,2); c=recent_rows("daily_checkins",uid,7)
        lines=["📊 گزارش فعالیت تو",f"ثبت تمرین اخیر: {len(w)}",f"وعده‌های ثبت‌شده: {len(n)}",f"چک‌این‌ها: {len(c)}"]
        if b:
            lines.append(f"آخرین وزن ثبت‌شده: {b[0]['weight']} کیلوگرم")
            if len(b)>1 and b[1]['weight'] is not None: lines.append(f"تغییر نسبت به ثبت قبلی: {b[0]['weight']-b[1]['weight']:+.1f} کیلوگرم")
        if c:
            avg_sleep=sum(x['sleep_hours'] for x in c)/len(c); lines.append(f"میانگین خواب ثبت‌شده: {avg_sleep:.1f} ساعت")
        if n:
            lines.append(f"مجموع کالری وعده‌های ثبت‌شده اخیر: {sum(x['calories'] for x in n):.0f} kcal (فقط داده‌های ثبت‌شده، نه لزوماً کل روز)")
        lines.append("\nاین گزارش بر اساس ورودی‌های ثبت‌شده است و جایگزین ارزیابی متخصص نیست.")
        await m.answer("\n".join(lines))

    @dp.message(Command("privacy"))
    async def privacy(m):
        await m.answer("اطلاعات پروفایل و سوابق برای ارائه خدمات ذخیره می‌شوند. برای درخواست حذف داده‌های حساب، دستور /delete_my_data را بزن. فایل‌های ویدئو در پردازش موقت حذف می‌شوند.")
    @dp.message(Command("delete_my_data"))
    async def delete_data(m: Message, state: FSMContext):
        await state.set_state(DeleteForm.confirm)
        await m.answer("حذف اطلاعات قابل بازگشت نیست. برای تأیید دقیقاً بنویس: حذف اطلاعات من")
    @dp.message(DeleteForm.confirm)
    async def delete_confirm(m: Message, state: FSMContext):
        await state.clear()
        if (m.text or "").strip() != "حذف اطلاعات من":
            return await m.answer("حذف لغو شد.")
        delete_athlete_data(m.from_user.id)
        await m.answer("اطلاعات ورزشی ذخیره‌شده این حساب حذف شد. برای استفاده دوباره پروفایل را از نو بساز.")

    async def show_coach_panel(m: Message):
        if not is_coach(m.from_user.id):
            return await m.answer("⛔ این بخش فقط برای مربی مجاز است.")
        await m.answer("🧑‍🏫 پنل اختصاصی مربی\nاز دکمه‌های زیر برای مدیریت استفاده کن.", reply_markup=coach_kb())

    @dp.message(F.text == "🧑‍🏫 بازگشت به پنل مربی")
    async def return_coach_panel(m: Message):
        await show_coach_panel(m)

    @dp.message(F.text == "🏋️ امکانات ورزشی من")
    async def coach_athlete_mode(m: Message):
        if not is_coach(m.from_user.id):
            return await m.answer("⛔ دسترسی غیرمجاز است.")
        await m.answer("حالت ورزشکار برای حساب شخصی مربی فعال شد.", reply_markup=kb(show_coach_entry=True))

    @dp.message(F.text == "👥 ورزشکاران من")
    async def coach_athletes(m: Message):
        if not is_coach(m.from_user.id):
            return await m.answer("⛔ دسترسی غیرمجاز است.")
        rows = list_coach_athletes(m.from_user.id, limit=30)
        if not rows:
            return await m.answer("هنوز ورزشکاری در این ربات ثبت‌نام نکرده است.", reply_markup=coach_kb())
        lines = ["👥 فهرست ورزشکاران (حداکثر ۳۰ نفر):"]
        for row in rows:
            name = row["name"] or "پروفایل تکمیل نشده"
            username = f"@{row['username']}" if row["username"] else "بدون نام کاربری"
            goal = f" | هدف: {row['goal']}" if row["goal"] else ""
            lines.append(f"• {name} | {username} | ID: {row['telegram_id']}{goal}")
        await send_long_text(m, "\n".join(lines))

    @dp.message(F.text == "📥 درخواست‌های بررسی")
    async def coach_pending_button(m: Message):
        if not is_coach(m.from_user.id):
            return await m.answer("⛔ دسترسی غیرمجاز است.")
        items = pending(m.from_user.id)
        if not items:
            return await m.answer("درخواست معلقی وجود ندارد.")
        for item in items[-10:]:
            await send_long_text(m, f"درخواست #{item['id']}\nورزشکار: {item['athlete_id']} | نوع: {item['kind']}\n{item['content']}\nتأیید: /approve {item['id']}\nرد: /reject {item['id']} دلیل")

    @dp.message(F.text == "📚 دانش اختصاصی")
    async def coach_knowledge_button(m: Message):
        if not is_coach(m.from_user.id):
            return await m.answer("⛔ دسترسی غیرمجاز است.")
        with db() as c:
            count = c.execute("SELECT COUNT(*) FROM coach_knowledge WHERE coach_id=?", (m.from_user.id,)).fetchone()[0]
        await m.answer(f"📚 دانش اختصاصی شما\nتعداد ردیف‌های ثبت‌شده: {count}")

    @dp.message(F.text == "📤 راهنمای بارگذاری دانش")
    async def coach_upload_help(m: Message):
        if not is_coach(m.from_user.id):
            return await m.answer("⛔ دسترسی غیرمجاز است.")
        await m.answer("فایل Excel با پسوند xlsx یا xlsm را همین‌جا ارسال کن. حداکثر حجم ۸ مگابایت است.")

    @dp.message(Command("coach"))
    async def coach_panel(m):
        await show_coach_panel(m)

    @dp.message(Command("knowledge"))
    async def knowledge_count(m):
        if not is_coach(m.from_user.id): return await m.answer("⛔ این فرمان فقط برای مربی مجاز است.")
        with db() as c: n=c.execute("SELECT COUNT(*) FROM coach_knowledge WHERE coach_id=?",(m.from_user.id,)).fetchone()[0]
        await m.answer(f"ردیف‌های دانش واردشده: {n}")

    @dp.message(F.document)
    async def excel_upload(m):
        if not is_coach(m.from_user.id): return await m.answer("⛔ بارگذاری فایل فقط برای مربی مجاز است.")
        doc=m.document
        if not doc.file_name.lower().endswith((".xlsx",".xlsm")): return await m.answer("فقط فایل Excel با پسوند xlsx یا xlsm ارسال کن.")
        if doc.file_size and doc.file_size>8*1024*1024: return await m.answer("حداکثر حجم فایل ۸ مگابایت است.")
        suffix=Path(doc.file_name).suffix
        with tempfile.NamedTemporaryFile(delete=False,suffix=suffix) as tmp: path=Path(tmp.name)
        try:
            await bot.download(doc,path)
            count=await asyncio.to_thread(import_excel,path,m.from_user.id)
            await m.answer(f"✅ فایل وارد شد. {count} ردیف دانش از Excel ثبت شد.\nاز این پس پاسخ‌ها و برنامه‌ها می‌توانند از این محتوا استفاده کنند.")
        except Exception as e: await m.answer(f"خطا در خواندن فایل: {type(e).__name__}: {str(e)[:300]}")
        finally:
            try: path.unlink(missing_ok=True)
            except: pass

    @dp.message(Command("pending"))
    async def pending_cmd(m):
        if not is_coach(m.from_user.id): return await m.answer("⛔ این فرمان فقط برای مربی مجاز است.")
        items=pending(m.from_user.id)
        if not items: return await m.answer("درخواست معلقی وجود ندارد.")
        for x in items[-10:]:
            await send_long_text(m, f"#{x['id']} ورزشکار {x['athlete_id']} | {x['kind']}\n{x['content']}\nبرای تأیید: /approve {x['id']}\nبرای رد: /reject {x['id']} دلیل")

    @dp.message(Command("approve"))
    async def approve_cmd(m, state: FSMContext):
        if not is_coach(m.from_user.id): return await m.answer("⛔ این فرمان فقط برای مربی مجاز است.")
        try: pid=int(m.text.split()[1])
        except: return await m.answer("فرمت: /approve ID")
        x=get_program(pid)
        if not x or x["coach_id"]!=m.from_user.id: return await m.answer("درخواست پیدا نشد یا متعلق به شما نیست.")
        if not review(pid,"approved",coach_id=m.from_user.id):
            return await m.answer("این درخواست قبلاً بررسی شده یا دیگر در وضعیت انتظار نیست.")
        try:
            for chunk in split_telegram_text(f"✅ برنامه #{pid} توسط مربی تأیید شد:\n{x['content']}"):
                await bot.send_message(x["athlete_id"], chunk)
            if x.get("kind") == "workout":
                athlete_state = await dp.fsm.get_context(
                    bot=bot, chat_id=int(x["athlete_id"]), user_id=int(x["athlete_id"])
                )
                await athlete_state.clear()
                await athlete_state.update_data(
                    pain_program_id=pid,
                    pain_original_plan=x["content"],
                    pain_coach_id=x["coach_id"],
                    pain_original_request=x.get("request") or "",
                )
                await athlete_state.set_state(PainFollowupForm.confirm)
                await send_pain_confirmation(bot, int(x["athlete_id"]), pid)
        except Exception as exc:
            print(f"Post-approval athlete notification failed: {type(exc).__name__}: {exc}")
        await m.answer("برنامه تأیید شد.")

    @dp.message(Command("reject"))
    async def reject_cmd(m):
        if not is_coach(m.from_user.id): return await m.answer("⛔ این فرمان فقط برای مربی مجاز است.")
        parts=m.text.split(maxsplit=2)
        if len(parts)<2: return await m.answer("فرمت: /reject ID توضیح")
        try: pid=int(parts[1])
        except: return await m.answer("شناسه نامعتبر است.")
        x=get_program(pid)
        if not x or x["coach_id"]!=m.from_user.id: return await m.answer("درخواست پیدا نشد.")
        note=parts[2] if len(parts)>2 else "نیازمند اصلاح"
        if not review(pid,"rejected",note,coach_id=m.from_user.id):
            return await m.answer("این درخواست قبلاً بررسی شده یا دیگر در وضعیت انتظار نیست.")
        try: await bot.send_message(x["athlete_id"],f"برنامه #{pid} فعلاً تأیید نشد.\nتوضیح مربی: {note}")
        except: pass
        await m.answer("درخواست رد شد.")

    # Seed the curated exercise catalog only on explicit administrator request.
    @dp.message(Command("seed_exercises"))
    async def seed_exercises_cmd(m: Message):
        if m.from_user.id not in ADMIN_IDS:
            return await m.answer("⛔ ورود بانک حرکات فقط برای مدیر مجاز است.")
        try:
            seeded_count = seed_exercise_catalog()
            items, total = pending_exercises(page=0, page_size=1)
        except Exception:
            logger.exception("Exercise catalog seed failed")
            return await m.answer("❌ ورود بانک حرکات ناموفق بود. جزئیات خطا در لاگ سرور ثبت شد.")
        await m.answer(
            "✅ عملیات ورود بانک حرکات انجام شد.\\n"
            f"تعداد رکوردهای کاتالوگ: {seeded_count}\\n"
            f"پیش‌نویس‌های قابل بازبینی: {total}\\n"
            "هیچ حرکتی تأیید نشد. برای شروع بازبینی: /exercise_review 1"
        )

    # Exercise catalog review is restricted to configured administrators.
    @dp.message(Command("exercise_review"))
    async def exercise_review_cmd(m: Message):
        if m.from_user.id not in ADMIN_IDS:
            return await m.answer("⛔ بازبینی بانک حرکات فقط برای مدیر مجاز است.")
        parts = (m.text or "").split()
        try:
            page = max(0, int(parts[1]) - 1) if len(parts) > 1 else 0
        except ValueError:
            return await m.answer("فرمت: /exercise_review [شماره صفحه]")
        items, total = pending_exercises(page=page, page_size=5)
        if not items:
            return await m.answer("حرکت پیش‌نویسی برای بازبینی وجود ندارد.")
        for item in items:
            detail = exercise_review_detail(item["id"])
            if not detail:
                continue
            muscles = "، ".join(
                f"{x['name_fa']} ({x['role']})" for x in detail["muscles"]
            ) or "ثبت نشده"
            equipment = "، ".join(x["name_fa"] for x in detail["equipment"]) or "ثبت نشده"
            instructions = "\\n".join(
                f"{x['step_number']}. {x['instruction']}" for x in detail["instructions_fa"]
            ) or "دستور اجرای فارسی ثبت نشده"
            text = (
                f"🏋️ بازبینی حرکت #{detail['id']} | {detail['slug']}\\n"
                f"نام: {detail['name_fa']} / {detail['name_en']}\\n"
                f"الگو: {detail['movement_pattern']} | سطح: {detail['difficulty']}\\n"
                f"عضلات: {muscles}\\nتجهیزات: {equipment}\\n"
                f"توضیح: {detail['description_fa'] or 'ثبت نشده'}\\n"
                f"دستور اجرا:\\n{instructions}\\n\\n"
                "تأیید فقط پس از بررسی فنی حرکت، دامنه، خطاهای رایج و تناسب سطح انجام شود. "
                "رسانه‌ای برای این حرکت به‌صورت خودکار تأیید نمی‌شود."
            )
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="✅ تأیید حرکت", callback_data=f"exrev:approved:{detail['id']}"),
                InlineKeyboardButton(text="🗄 بایگانی", callback_data=f"exrev:archived:{detail['id']}"),
            ]])
            await m.answer(text, reply_markup=keyboard)
        pages = max(1, (total + 4) // 5)
        await m.answer(f"صفحه {page + 1} از {pages} | پیش‌نویس‌های باقی‌مانده: {total}")

    @dp.callback_query(F.data.startswith("exrev:"))
    async def exercise_review_callback(call: CallbackQuery):
        if call.from_user.id not in ADMIN_IDS:
            return await call.answer("دسترسی مدیر لازم است.", show_alert=True)
        try:
            _, decision, raw_id = call.data.split(":", 2)
            exercise_id = int(raw_id)
            updated = review_exercise(
                exercise_id, decision, reviewer_id=call.from_user.id,
                note="تصمیم ثبت‌شده از پنل بازبینی تلگرام",
            )
        except (ValueError, KeyError):
            return await call.answer("درخواست نامعتبر است.", show_alert=True)
        if not updated:
            return await call.answer("این حرکت قبلاً بررسی شده یا دیگر پیش‌نویس نیست.", show_alert=True)
        label = "تأیید شد" if decision == "approved" else "بایگانی شد"
        await call.message.edit_reply_markup(reply_markup=None)
        await call.answer(f"حرکت {label}.")
        await call.message.answer(
            f"وضعیت حرکت #{exercise_id}: {label}. تصمیم و شناسه بازبین در سابقه ثبت شد."
        )

    @dp.message(Command("assign"))
    async def assign_cmd(m: Message):
        if m.from_user.id not in ADMIN_IDS:
            return await m.answer("⛔ فقط مدیر می‌تواند مربی را به ورزشکار اختصاص دهد.")
        parts = (m.text or "").split()
        if len(parts) != 3:
            return await m.answer("فرمت: /assign ATHLETE_TELEGRAM_ID COACH_TELEGRAM_ID")
        try:
            assign_athlete(int(parts[1]), int(parts[2]))
        except (ValueError, TypeError) as exc:
            return await m.answer(f"اتصال انجام نشد: {str(exc)[:180]}")
        await m.answer(f"ورزشکار {parts[1]} به مربی {parts[2]} متصل شد.")

    @dp.message(Command("grant"))
    async def grant_cmd(m):
        if m.from_user.id not in ADMIN_IDS: return
        parts=m.text.split()
        if len(parts)<2: return await m.answer("فرمت: /grant TELEGRAM_ID [days]")
        try: uid=int(parts[1]); days=int(parts[2]) if len(parts)>2 else SUBSCRIPTION_DAYS
        except: return await m.answer("شناسه یا روز نامعتبر است.")
        grant(uid,days,SUBSCRIPTION_PLAN_LIMIT)
        await m.answer(f"دسترسی {days} روزه برای {uid} فعال شد.")

    @dp.message(Command("stats"))
    async def stats_cmd(m):
        if m.from_user.id not in ADMIN_IDS: return
        a,p,k=stats(); await m.answer(f"آمار\nورزشکاران: {a}\nبرنامه‌ها: {p}\nردیف دانش مربی: {k}")

    # Athlete photo record: explicit consent, temporary local processing, no raw image storage.
    @dp.message(F.text == "📸 پرونده تصویری")
    async def body_photo_start(m: Message, state: FSMContext):
        if not profile(m.from_user.id):
            return await m.answer("ابتدا پروفایل ورزشی را تکمیل کن.")
        await state.clear()
        await state.set_state(BodyPhotoForm.consent)
        await m.answer(
            "📸 پرونده تصویری بدن\n"
            "با ارسال عکس موافقت می‌کنی تصویر برای تحلیل غیرتشخیصی به سرویس هوش مصنوعی Groq ارسال شود؟\n"
            "تصویر فقط موقتاً روی سرور دریافت می‌شود؛ فایل خام در پایگاه داده ذخیره نمی‌شود. "
            "شناسه فایل تلگرام و خلاصه تحلیل در پرونده ورزشی ثبت می‌شوند. این فرایند نسخه عکس موجود در گفت‌وگوی تلگرام را حذف نمی‌کند.\n"
            "برای ادامه دقیقاً بنویس: موافقم"
        )

    @dp.message(BodyPhotoForm.consent, F.text)
    async def body_photo_consent(m: Message, state: FSMContext):
        if (m.text or "").strip() != "موافقم":
            await state.clear()
            return await m.answer("فرایند ثبت عکس لغو شد. هر زمان خواستی دوباره شروع کن.")
        await state.set_state(BodyPhotoForm.view)
        await m.answer("زاویه عکس را مشخص کن: روبه‌رو / نیم‌رخ / پشت")

    @dp.message(BodyPhotoForm.view, F.text)
    async def body_photo_view(m: Message, state: FSMContext):
        raw = (m.text or "").strip()
        views = {"روبه‌رو": "front", "نیم‌رخ": "side", "پشت": "back"}
        if raw not in views:
            return await m.answer("یکی از این سه مورد را بفرست: روبه‌رو، نیم‌رخ یا پشت")
        await state.update_data(view_type=views[raw])
        await state.set_state(BodyPhotoForm.photo)
        await m.answer("حالا عکس واضح و با نور مناسب را به‌صورت Photo ارسال کن. عکس باید متعلق به خودت باشد.")

    @dp.message(BodyPhotoForm.photo, F.photo)
    async def body_photo_receive(m: Message, state: FSMContext):
        data = await state.get_data()
        await m.answer("عکس دریافت شد؛ در حال تحلیل غیرتشخیصی... ⏳")
        photo = m.photo[-1]
        try:
            with tempfile.TemporaryDirectory() as td:
                path = Path(td) / "athlete_photo.jpg"
                telegram_file = await bot.get_file(photo.file_id)
                await bot.download_file(telegram_file.file_path, destination=path)
                image_bytes = path.read_bytes()
                analysis = await run_ai_for_user(
                    m.from_user.id, analyze_body_photo, image_bytes, "image/jpeg", profile(m.from_user.id)
                )
            photo_id = save_body_photo(
                m.from_user.id, photo.file_id, data["view_type"], analysis, now()
            )
            await state.clear()
            await send_long_text(
                m,
                f"✅ عکس با شناسه پرونده {photo_id} ثبت شد.\n"
                "فایل خام پس از پایان پردازش از فضای موقت حذف شد.\n\n"
                f"خلاصه تحلیل غیرتشخیصی:\n{analysis}\n\n"
                "این خلاصه در تولید برنامه‌های بعدی در کنار پروفایل و اندازه‌های واقعی لحاظ می‌شود."
            )
        except Exception as exc:
            await state.clear()
            print(f"Body photo processing failed: {type(exc).__name__}: {exc}")
            await m.answer(
                "تحلیل عکس انجام نشد و تصویری در پرونده ثبت نشد. "
                "کمی بعد دوباره تلاش کن یا از زاویه و نور مناسب‌تری عکس بفرست."
            )

    @dp.message(BodyPhotoForm.photo)
    async def body_photo_expect_image(m: Message):
        await m.answer("لطفاً عکس را به‌صورت Photo ارسال کن؛ ارسال فایل یا متن در این مرحله پشتیبانی نمی‌شود.")

    @dp.message(F.text == "📏 اندازه‌های تکمیلی")
    async def extended_measure_start(m: Message, state: FSMContext):
        if not profile(m.from_user.id):
            return await m.answer("ابتدا پروفایل ورزشی را تکمیل کن.")
        await state.clear()
        await state.set_state(ExtendedMeasurementForm.hip)
        await m.answer("اندازه‌های تکمیلی بر حسب سانتی‌متر. دور باسن؟ عدد وارد کن یا «ندارم».")

    async def save_optional_extended(m, state, key, next_state, prompt, low, high):
        raw = (m.text or "").strip()
        if raw in ("-", "ندارم", "خالی"):
            value = None
        else:
            try:
                value = float(raw.replace(",", "."))
                if not low <= value <= high:
                    raise ValueError()
            except (ValueError, TypeError):
                return await m.answer(f"عدد معتبر بین {low} تا {high} یا «ندارم» وارد کن.")
        await state.update_data(**{key: value})
        await state.set_state(next_state)
        await m.answer(prompt)

    @dp.message(ExtendedMeasurementForm.hip)
    async def em1(m: Message, state: FSMContext):
        await save_optional_extended(m, state, "hip", ExtendedMeasurementForm.shoulder,
                                     "دور سرشانه؟ یا «ندارم»", 30, 200)
    @dp.message(ExtendedMeasurementForm.shoulder)
    async def em2(m: Message, state: FSMContext):
        await save_optional_extended(m, state, "shoulder", ExtendedMeasurementForm.forearm,
                                     "دور ساعد؟ یا «ندارم»", 10, 70)
    @dp.message(ExtendedMeasurementForm.forearm)
    async def em3(m: Message, state: FSMContext):
        await save_optional_extended(m, state, "forearm", ExtendedMeasurementForm.calf,
                                     "دور ساق؟ یا «ندارم»", 15, 100)
    @dp.message(ExtendedMeasurementForm.calf)
    async def em4(m: Message, state: FSMContext):
        await save_optional_extended(m, state, "calf", ExtendedMeasurementForm.neck,
                                     "دور گردن؟ یا «ندارم»", 15, 80)
    @dp.message(ExtendedMeasurementForm.neck)
    async def em5(m: Message, state: FSMContext):
        raw = (m.text or "").strip()
        if raw in ("-", "ندارم", "خالی"):
            value = None
        else:
            try:
                value = float(raw.replace(",", "."))
                if not 15 <= value <= 80:
                    raise ValueError()
            except (ValueError, TypeError):
                return await m.answer("عدد معتبر بین ۱۵ تا ۸۰ یا «ندارم» وارد کن.")
        data = await state.get_data()
        add_extended_measurements(
            m.from_user.id, hip=data.get("hip"), shoulder=data.get("shoulder"),
            forearm=data.get("forearm"), calf=data.get("calf"), neck=value
        )
        await state.clear()
        await m.answer("✅ اندازه‌های تکمیلی در پرونده ورزشی ثبت شدند.")

    @dp.message(F.text=="🎥 تحلیل فرم حرکت")
    async def video_help(m):
        await m.answer(
            "🎥 تحلیل ویدئویی FitCoach AI\n"
            "یک ویدئوی کوتاه ۱ تا ۲۰ ثانیه‌ای از اجرای یک حرکت بفرست.\n"
            "برای نتیجه بهتر: تمام بدن و مفاصل موردنظر داخل کادر باشند، دوربین ثابت باشد و نور کافی وجود داشته باشد.\n"
            "در این نسخه، نقاط کلیدی بدن روی ویدئو نمایش داده می‌شوند؛ این خروجی تشخیص پزشکی یا تأیید قطعی صحیح‌بودن حرکت نیست."
        )

    @dp.message(F.video)
    async def analyze_uploaded_video(m:Message):
        if not m.video:
            return
        video = m.video
        if video.duration and video.duration > 20:
            return await m.answer("مدت ویدئو باید حداکثر ۲۰ ثانیه باشد.")
        if video.file_size and video.file_size > 18 * 1024 * 1024:
            return await m.answer("حجم ویدئو باید کمتر از ۱۸ مگابایت باشد.")
        if not profile(m.from_user.id):
            return await m.answer("ابتدا پروفایل ورزشکاری خود را تکمیل کن.")
        await m.answer("ویدئو دریافت شد. در حال استخراج نقاط کلیدی بدن و ساخت نسخه تصویری... ⏳")
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "input.mp4"
            out = Path(td) / "fitcoach_pose_overlay.mp4"
            try:
                file = await bot.get_file(video.file_id)
                await bot.download_file(file.file_path, destination=inp)
                async with video_semaphore:
                    metrics = await asyncio.to_thread(analyze_video, str(inp), str(out))
                caption = (
                    "✅ نسخه تصویری تحلیل آماده شد.\n"
                    f"مدت: {metrics['duration']} ثانیه\n"
                    f"فریم‌های پردازش‌شده: {metrics['frames']}\n"
                    f"نسبت فریم‌های دارای تشخیص بدن: {metrics['pose_detection_ratio']:.0%}\n\n"
                    "خطوط و نقاط روی ویدئو فقط تخمین وضعیت بدن هستند؛ "
                    "این نسخه هنوز خطای تکنیکی حرکت یا ایمنی پزشکی را تأیید نمی‌کند."
                )
                await m.answer_video(FSInputFile(out), caption=caption)
            except Exception as exc:
                msg = str(exc)
                if "نصب نیستند" in msg:
                    await m.answer("قابلیت تحلیل ویدئو روی سرور فعال نشده است. بسته‌های requirements-video.txt باید نصب شوند.")
                else:
                    await m.answer("پردازش ویدئو انجام نشد. ویدئوی کوتاه‌تر، واضح‌تر و با فرمت MP4 بفرست.\nجزئیات: " + msg[:500])

    @dp.message(F.photo)
    async def photo(m):
        await m.answer("برای ثبت عکس در پرونده، ابتدا دکمه «📸 پرونده تصویری» را بزن و رضایت و زاویه عکس را مشخص کن.")

    @dp.message(F.text=="ℹ️ راهنما")
    async def help_msg(m):
        if is_coach(m.from_user.id):
            await m.answer("راهنما: برای مدیریت از پنل مربی و برای تمرین شخصی از امکانات ورزشی من استفاده کن.\nلغو عملیات: /cancel", reply_markup=coach_kb())
        else:
            await m.answer("راهنما: پروفایل را تکمیل کن؛ سپس از برنامه تمرین، تغذیه، ثبت تمرین، غذا، اندازه‌گیری، چک‌این و گزارش استفاده کن.\nلغو عملیات: /cancel\nبرنامه‌های قبلی پس از پایان اشتراک نیز قابل مشاهده‌اند.", reply_markup=kb())

    @dp.message(F.text)
    async def active_chat_fallback(m: Message):
        # Recover an active chat after restart when in-memory FSM state is lost.
        if is_conversation_active(m.from_user.id):
            await process_coach_message(m)
            return
        await m.answer("برای شروع /start را بزن یا از منوی پایین استفاده کن.")

    @dp.message()
    async def fallback(m): await m.answer("برای شروع /start را بزن یا از منوی پایین استفاده کن.")

    try: await dp.start_polling(bot)
    finally: await bot.session.close()
