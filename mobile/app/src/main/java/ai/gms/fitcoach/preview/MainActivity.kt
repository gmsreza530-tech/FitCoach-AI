package ai.gms.fitcoach.preview

import android.os.Bundle
import android.os.SystemClock
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.*
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.*
import androidx.lifecycle.ViewModelProvider
import ai.gms.fitcoach.preview.Session.Screen
import kotlinx.coroutines.delay

internal val Ink = Color(0xFF0C1114)
internal val Card = Color(0xFF192126)
internal val Mist = Color(0xFFB7C4C6)
internal val Milk = Color(0xFFF4F8F5)
internal val Lime = Color(0xFFC4FA68)
internal val Rose = Color(0xFFFFA89F)
internal val Edge = Color(0xFF2A373C)
internal val round = RoundedCornerShape(24.dp)

// Reference only, from fitcoach/config.py. No provider, credential or network client.
private const val COACH_MODEL = "openai/gpt-oss-120b"

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val demo = ViewModelProvider(this)[DemoModel::class.java]
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(primary = Lime, background = Ink,
                surface = Card, onSurface = Milk, onBackground = Milk, onPrimary = Ink)) {
                CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
                    FitCoach(demo)
                }
            }
        }
    }
}

internal fun Any.fa() = toString().map { if (it in '0'..'9') "۰۱۲۳۴۵۶۷۸۹"[it-'0'] else it }.joinToString("")
internal fun Session.Entry.weight() = (halves / 2).fa() + if (halves % 2 == 0) "" else "٫۵"

@Composable
internal fun Label(value: String, size: Int = 15, tint: Color = Milk, bold: Boolean = false,
                  mod: Modifier = Modifier, align: TextAlign = TextAlign.Start) {
    Text(value, mod, color = tint, fontSize = size.sp, lineHeight = (size * 1.55).sp,
        fontWeight = if (bold) FontWeight.Bold else FontWeight.Medium, textAlign = align)
}

@Composable
private fun Header() {
    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Image(painterResource(R.drawable.mark), null, Modifier.size(42.dp))
            Label("FitCoach", 19, Milk, true)
            Label(" AI", 19, Lime, true)
            Spacer(Modifier.weight(1f))
            Row(Modifier.background(Card, CircleShape).padding(horizontal = 13.dp, vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Label("آفلاین", 13, Mist)
                Spacer(Modifier.width(8.dp))
                Box(Modifier.size(7.dp).background(Lime, CircleShape))
            }
        }
    }
}

@Composable
internal fun Action(title: String, bg: Color = Lime, fg: Color = Ink, onTap: () -> Unit) {
    Button(onClick = onTap, shape = RoundedCornerShape(19.dp),
        colors = ButtonDefaults.buttonColors(containerColor = bg, contentColor = fg),
        modifier = Modifier.fillMaxWidth().heightIn(min = 58.dp),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 12.dp)) {
        Label(title, 17, fg, true, align = TextAlign.Center)
    }
}

@Composable
private fun FitCoach(vm: DemoModel) {
    var browsing by rememberSaveable { mutableStateOf(false) }
    if (vm.writeFailed) AlertDialog(
        onDismissRequest = {},
        title = { Label("ذخیره انجام نشد", 21, Rose, true) },
        text = { Label("فضای آزاد گوشی را بررسی کن. برای از دست ندادن تغییرات، قبل از بستن اپ دوباره تلاش کن.") },
        confirmButton = { TextButton(onClick = vm::retry) { Label("تلاش دوباره", 16, Lime) } })
    if (browsing) {
        HistoryPage(vm) { browsing = false }
        return
    }
    val s = vm.session
    val canSave = vm.history.consent == History.Consent.ON
    val openHistory = { if (!vm.saving) browsing = true }
    val edit = vm.editing
    var info by remember { mutableStateOf(false) }
    var exit by remember { mutableStateOf(false) }
    val goHome = home@{
        if (vm.saving) return@home
        if (vm.session.screen == Screen.STOPPED) vm.locked = true
        vm.editing = null
        vm.session = Session()
        exit = false
    }
    val stop = {
        vm.editing = null
        vm.session = vm.session.stop()
        exit = false
    }
    BackHandler(s.screen != Screen.HOME) {
        when {
            vm.saving -> Unit
            edit != null -> vm.closeEditor(false)
            s.screen == Screen.SET || s.screen == Screen.REST || s.screen == Screen.RESUME -> exit = true
            else -> goHome()
        }
    }
    BoxWithConstraints(Modifier.fillMaxSize().background(Ink).safeDrawingPadding(), contentAlignment = Alignment.TopCenter) {
        val actionLimit = maxHeight * 0.47f
        val small = maxHeight < 570.dp || androidx.compose.ui.platform.LocalDensity.current.fontScale > 1.4f
        Column(Modifier.widthIn(max = 520.dp).fillMaxSize().padding(horizontal = 20.dp)) {
            if (!small) Header()
            key(s.screen, edit?.index) {
                Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(vertical = 10.dp),
                    verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    if (edit != null) {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Label("ویرایش ست ${(edit.index + 1).fa()}", 23, Milk, true, Modifier.weight(1f))
                            TextButton(onClick = { vm.closeEditor(false) }) { Label("انصراف", 16, Lime) }
                        }
                        val original = s.entry(edit.index)
                        Label("ثبت قبلی   •   ${original.reps.fa()} تکرار   •   ${original.weight()} کیلوگرم", 15, Mist)
                        EntryControls(edit.value) { dr, dh ->
                            vm.editing?.let { vm.editing = it.copy(value = it.value.adjust(dr, dh)) }
                        }
                        if (s.screen == Screen.REST) Label("زمان استراحت با ویرایش تغییر نمی‌کند.", 14, Mist)
                    } else {
                        when (s.screen) {
                            Screen.HOME -> Home(vm, openHistory) { info = true }
                            Screen.RESUME -> {
                                ResumePage(s) { exit = true }
                                HistoryTile(vm, openHistory)
                            }
                            Screen.SET -> SetPage(s, vm.comparison.previous(s.count), canSave) { reps, load ->
                                vm.session = vm.session.adjust(reps, load)
                            }
                            Screen.REST -> RestPage(s) {
                                if (vm.session === s && vm.editing == null) vm.session = s.nextSet()
                            }
                            Screen.FINISHED -> ResultPage(s, false, when {
                                vm.writeFailed -> "ذخیره انجام نشد."
                                vm.saving -> "در حال ذخیره…"
                                canSave -> "در سوابق این گوشی ذخیره شد."
                                else -> "ذخیره خاموش است. با بستن این صفحه، داده‌های نمونه پاک می‌شوند."
                            })
                            Screen.STOPPED -> ResultPage(s, true)
                        }
                        if (s.count > 0 && s.screen != Screen.RESUME) SetHistory(s, vm.comparison) { index ->
                            if (!vm.saving && vm.session === s) vm.editing = SetEdit(index, s.entry(index))
                        }
                    }
                }
            }
            Column(Modifier.fillMaxWidth().heightIn(max = actionLimit)
                .verticalScroll(rememberScrollState()).padding(vertical = 10.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                if (vm.saving) {
                    Label("در حال ذخیره…", 16, Mist, true, Modifier.fillMaxWidth().padding(15.dp), TextAlign.Center)
                } else if (edit != null) {
                    Action("ذخیرهٔ تغییرات") { vm.closeEditor(true) }
                    Action("توقف به دلیل درد یا خطر", Color(0xFF352328), Rose, stop)
                } else when (s.screen) {
                    Screen.HOME, Screen.RESUME -> if (vm.locked) {
                        Action("نمایش راهنمای توقف", Card, Rose, stop)
                    } else {
                        val verb = if (s.screen == Screen.RESUME) "ادامه" else "شروع"
                        Action("درد یا علامت خطر ندارم، $verb") {
                            if (!vm.locked) vm.session = vm.session.start(true, SystemClock.elapsedRealtime())
                        }
                        Action("درد یا علامت خطر دارم", Color(0xFF352328), Rose, stop)
                    }
                    Screen.SET, Screen.REST -> {
                        if (s.screen == Screen.SET) {
                            Action(if (s.count + 1 == Session.SIZE) "ثبت ست و پایان جلسه" else "ثبت ست و شروع استراحت") {
                                if (vm.session.screen == Screen.SET) vm.session = vm.session.log(SystemClock.elapsedRealtime())
                            }
                        } else Action("پایان استراحت") { vm.session = vm.session.nextSet() }
                        Action("توقف به دلیل درد یا خطر", Color(0xFF352328), Rose, stop)
                    }
                    Screen.STOPPED, Screen.FINISHED -> Action("بستن جلسه و بازگشت به خانه", Card, Milk, goHome)
                }
            }
        }
    }
    if (info) AlertDialog(onDismissRequest = { info = false },
        title = { Label("مربی هوشمند", 22, Milk, true) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Label("در نسخهٔ آفلاین اطلاعاتت جایی ارسال نمی‌شود و مربی پاسخ زنده نمی‌دهد.", 16, Mist)
                Label("مدل پیش‌فرض کد ربات در Groq", 14)
                CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                    Label(COACH_MODEL, 16, Lime, true)
                }
            }
        }, confirmButton = { TextButton(onClick = { info = false }) { Label("متوجه شدم", 16, Lime) } })
    if (exit) AlertDialog(onDismissRequest = { exit = false },
        title = { Label("جلسه را ببندم؟", 21, Milk, true) },
        text = { Label("پیش‌نویس این جلسه از گوشی پاک می‌شود و دیگر نمی‌توانی آن را ادامه بدهی.") },
        confirmButton = { TextButton(onClick = goHome) { Label("بستن جلسه", 16, Rose) } },
        dismissButton = { TextButton(onClick = { exit = false }) { Label("برگشت", 16, Lime) } })
}

@Composable
private fun Home(vm: DemoModel, openHistory: () -> Unit, coach: () -> Unit) {
    Column {
        Label("تمرین امروز", 29, Milk, true)
        Label("نسخهٔ آزمایشی   /   بدون ثبت‌نام", 14, Mist)
    }
    Box(Modifier.fillMaxWidth().background(Brush.linearGradient(listOf(Color(0xFF324C39),
        Color(0xFF182E29), Color(0xFF132822))), round).border(1.dp, Color(0xFF395445), round)) {
        Row(Modifier.fillMaxWidth().heightIn(min = 138.dp).padding(14.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f).padding(start = 5.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                Label("آزمایشی", 13, Lime, true, Modifier.background(Color(0xFF334A32), CircleShape)
                    .padding(horizontal = 12.dp, vertical = 4.dp))
                Label("تمرین نمونه", 22, Milk, true)
                Label("یک حرکت نمونه\nسه ست نمایشی", 14, Color(0xFFD0E0D6))
            }
            Dumbbell(Modifier.weight(1f).heightIn(max = 132.dp).aspectRatio(1f))
        }
    }
    HistoryTile(vm, openHistory)
    Row(Modifier.fillMaxWidth().background(Card, round).clickable(role = Role.Button, onClick = coach)
        .padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
        Canvas(Modifier.size(36.dp)) {
            val w = size.width
            drawCircle(Color(0xFF303C34))
            fun star(x:Float, y:Float, r:Float) {
                drawPath(Path().apply {
                    moveTo(x,y-r)
                    quadraticBezierTo(x,y,x+r,y)
                    quadraticBezierTo(x,y,x,y+r)
                    quadraticBezierTo(x,y,x-r,y)
                    quadraticBezierTo(x,y,x,y-r)
                }, Lime)
            }
            star(w*.45f, w*.55f, w*.28f)
            star(w*.71f, w*.29f, w*.12f)
        }
        Column(Modifier.weight(1f).padding(horizontal = 12.dp)) {
            Label("مربی هوشمند", 16, Milk, true)
            Label("غیرفعال در این نسخه", 13, Mist)
        }
        Label("جزئیات", 14, Lime)
    }
    if (vm.locked) {
        Label("این جلسه متوقف شده است.", 18, Rose, true)
        Label("تمرین را ادامه نده و برای بررسی علائم با متخصص سلامت مشورت کن.", 15, Mist)
    } else {
        Label("جلسهٔ ناتمام فقط روی همین گوشی ذخیره می‌شود.", 14, Mist)
        Label("الان درد یا علامت خطر داری؟", 18, Milk, true)
        Label("اگر مطمئن نیستی، شروع نکن و از متخصص راهنمایی بگیر. اعداد نمونه‌اند و برنامهٔ ورزشی نیستند.", 14, Mist)
    }
}

@Composable
private fun Dumbbell(modifier: Modifier) {
    Canvas(modifier) {
        val k = size.minDimension / 160f
        scale(k, k, Offset.Zero) {
            rotate(-36f, Offset(80f,80f)) {
                repeat(7) {
                    val w = 75f + it * 7f
                    drawOval(Color(0x4432C778), Offset(80-w/2, 108-w/2), Size(w,w-56), style = Stroke(1f))
                }
                drawRoundRect(Brush.verticalGradient(listOf(Mist,Milk,Color(0xFF698579)),73f,87f),
                    Offset(4f,73f),Size(152f,14f),CornerRadius(5f))
                repeat(12) { drawLine(Color(0xFF6D8275),Offset(55f+it*4,77f),Offset(52f+it*4,84f),1f) }
                fun plate(x:Float,h:Float,w:Float) {
                    val radius = CornerRadius(6f)
                    drawRoundRect(Color(0xFF668B36),Offset(x+4,83-h/2),Size(w,h),radius)
                    drawRoundRect(Brush.verticalGradient(listOf(Color(0xFFEEFFBA),Lime,Color(0xFF9EDC38)),
                        80-h/2,80+h/2),Offset(x,80-h/2),Size(w,h),radius)
                    drawLine(Color.White.copy(alpha=.65f), Offset(x+4,86-h/2),Offset(x+4,80-h*.2f),2f,StrokeCap.Round)
                }
                plate(29f,86f,17f); plate(109f,86f,17f)
                plate(12f,56f,12f); plate(131f,56f,12f)
            }
        }
    }
}

@Composable
private fun SetPage(s: Session, previous: Session.Entry?, save: Boolean, adjust: (Int, Int) -> Unit) {
    Label("حرکت نمونه    /    آزمایشی", 14, Lime, true)
    Label("ست ${(s.count + 1).fa()} از ${Session.SIZE.fa()}", 26, Milk, true)
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        repeat(Session.SIZE) { i ->
            Box(Modifier.weight(1f).height(6.dp).background(when {
                i < s.count -> Lime
                i == s.count -> Color(0xFF749F48)
                else -> Edge
            }, CircleShape))
        }
    }
    if (previous != null) PreviousSet(previous, s.count)
    EntryControls(s.current, adjust)
    Label(if (s.count == 0) "عددهای نمونه را تغییر بده و ثبت ست را امتحان کن."
        else "تا اینجا   •   ${s.count.fa()} ست و ${s.totalReps.fa()} تکرار ثبت شده", 15, Mist)
    Label(if (save) "جلسهٔ کامل در سوابق همین گوشی ذخیره می‌شود." else "ذخیرهٔ جلسهٔ کامل خاموش است.", 13, Mist)
}

@Composable
private fun ResumePage(s: Session, discard: () -> Unit) {
    Label("جلسهٔ ناتمام", 28, Milk, true)
    Column(Modifier.fillMaxWidth().background(Card, round).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Label("حرکت نمونه    /    آزمایشی", 14, Lime, true)
        Label("${s.count.fa()} ست از ${Session.SIZE.fa()} ثبت شده", 21, Milk, true)
        Label("مجموع تکرارها   •   ${s.totalReps.fa()}", 15, Mist)
        TextButton(onClick = discard) { Label("حذف پیش‌نویس جلسه", 15, Rose) }
    }
    Label("الان درد یا علامت خطر داری؟", 19, Milk, true)
    Label("اگر مطمئن نیستی، ادامه نده و از متخصص راهنمایی بگیر.", 15, Mist)
}

@Composable
private fun SetHistory(s: Session, comparison: History, onEdit: (Int) -> Unit) {
    Column(Modifier.fillMaxWidth().background(Card, round).padding(vertical = 6.dp)) {
        repeat(s.count) { i ->
            val item = s.entry(i)
            if (i > 0) HorizontalDivider(Modifier.padding(horizontal = 16.dp), color = Edge)
            Row(Modifier.fillMaxWidth().heightIn(min = 64.dp)
                .clickable(role = Role.Button, onClickLabel = "ویرایش ست ${(i + 1).fa()}") { onEdit(i) }
                .padding(horizontal = 14.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Label((i + 1).fa(), 15, Lime, true, Modifier.background(Edge, CircleShape)
                    .padding(horizontal = 12.dp, vertical = 5.dp))
                Column(Modifier.weight(1f)) {
                    Label("${item.reps.fa()} تکرار  •  ${item.weight()} کیلوگرم", 15, Milk, true)
                    History.difference(comparison.previous(i), item)?.let { delta ->
                        Label(when {
                            delta > 0 -> "${delta.fa()} تکرار بیشتر از دفعهٔ قبل"
                            delta < 0 -> "${(-delta).fa()} تکرار کمتر از دفعهٔ قبل"
                            else -> "مثل دفعهٔ قبل"
                        }, 13, Mist)
                    }
                }
                Label("ویرایش", 14, Lime, true)
            }
        }
    }
}

@Composable
private fun EntryControls(item: Session.Entry, adjust: (Int, Int) -> Unit) {
    Column(Modifier.fillMaxWidth().background(Card, round).padding(18.dp),
        verticalArrangement = Arrangement.spacedBy(15.dp)) {
        Counter("تکرار", item.reps.fa(), item.reps > 1, item.reps < 99) { adjust(it, 0) }
        HorizontalDivider(color = Edge)
        Counter("وزنه (کیلوگرم)", item.weight(), item.halves > 0, item.halves < 1000) { adjust(0, it) }
    }
}

@Composable
private fun Counter(title: String, value: String, down: Boolean, up: Boolean, step: (Int) -> Unit) {
    Label(title, 15, Mist, true, Modifier.fillMaxWidth(), TextAlign.Center)
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        for (delta in listOf(1, -1)) {
            val plus = delta == 1
            val enabled = if (plus) up else down
            val name = (if (plus) "افزایش " else "کاهش ") + title
            IconButton(onClick = { step(delta) }, enabled = enabled,
                modifier = Modifier.size(54.dp).background(Edge, RoundedCornerShape(18.dp))
                    .semantics { contentDescription = name }) {
                Canvas(Modifier.size(20.dp)) {
                    val color = if (enabled) Lime else Mist.copy(alpha = .4f)
                    drawLine(color, Offset(0f,center.y),Offset(size.width,center.y),2.dp.toPx(),StrokeCap.Round)
                    if (plus) drawLine(color, Offset(center.x,0f),Offset(center.x,size.height),2.dp.toPx(),StrokeCap.Round)
                }
            }
            if (plus) Label(value, if (value.length > 3) 28 else 36, Milk, true,
                Modifier.weight(1f).semantics { liveRegion = LiveRegionMode.Polite }, TextAlign.Center)
        }
    }
}

@Composable
private fun RestPage(s: Session, finish: () -> Unit) {
    var left by remember(s) { mutableIntStateOf(s.remaining(SystemClock.elapsedRealtime())) }
    LaunchedEffect(s) {
        while (true) {
            left = s.remaining(SystemClock.elapsedRealtime())
            if (left <= 0) { finish(); break }
            delay(200)
        }
    }
    Label("استراحت بین ست‌ها", 25, Milk, true)
    Label("ست ${s.count.fa()} ثبت شد    •    آزمایشی", 15, Lime)
    Box(Modifier.fillMaxWidth().padding(vertical = 12.dp), contentAlignment = Alignment.Center) {
        Canvas(Modifier.size(222.dp)) {
            val ring = Stroke(width = 10.dp.toPx(), cap = StrokeCap.Round)
            drawCircle(Edge, style = ring)
            drawArc(Lime, -90f, left * 360f / Session.REST_SECONDS, false, style = ring)
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                Label("۰۰:" + left.toString().padStart(2,'0').fa(), 38, Milk, true)
            }
            Label("ثانیه تا ست بعد", 14, Mist)
        }
    }
}

@Composable
private fun ResultPage(s: Session, stopped: Boolean, status: String = "") {
    val accent = if (stopped) Rose else Lime
    Column(Modifier.fillMaxWidth().padding(top = 24.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Canvas(Modifier.size(if (stopped) 136.dp else 84.dp)) {
            drawCircle(accent.copy(alpha = .055f))
            drawCircle(accent.copy(alpha = .13f), radius = size.width * .35f)
            if (stopped) {
                drawRoundRect(accent, Offset(size.width*.36f,size.height*.36f),
                    Size(size.width*.28f,size.height*.28f),CornerRadius(9.dp.toPx()))
            } else {
                val w = size.width
                drawPath(Path().apply {
                    moveTo(.34f*w,.50f*w); lineTo(.46f*w,.62f*w); lineTo(.68f*w,.39f*w)
                }, accent, style = Stroke(6.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
            }
        }
        Label(if (stopped) "جلسه متوقف شد" else "جلسهٔ نمونه تمام شد", 25, Milk, true)
        Label(if (stopped) "تایمر خاموش است." else "خلاصهٔ آزمایشی", 15, Mist)
    }
    Column(Modifier.fillMaxWidth().background(Card, round).padding(22.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (stopped) {
            Label("تمرین را ادامه نده.", 19, Rose, true)
            Label("برای بررسی علائم با متخصص سلامت مشورت کن. در وضعیت اورژانسی با اورژانس محل تماس بگیر.", 16)
            Label("این اپ تشخیص پزشکی نمی‌دهد.", 14, Mist)
        } else {
            Label("${s.count.fa()} ست    /    ${s.totalReps.fa()} تکرار", 22, Lime, true)
            Label(status, 15, Mist)
        }
    }
}
