package ai.gms.fitcoach.preview

import android.icu.text.SimpleDateFormat
import android.icu.util.ULocale
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.*
import androidx.compose.ui.unit.dp
import java.util.Date

@Composable
internal fun persianDate(time: Long): String = remember(time) {
    SimpleDateFormat("d MMMM y  •  HH:mm", ULocale("fa_IR@calendar=persian"))
        .format(Date(time)).fa()
}

@Composable
private fun ClockMark() {
    Canvas(Modifier.size(42.dp).background(Color(0xFF283A2E), CircleShape).padding(9.dp)) {
        val w = size.width
        val line = 2.dp.toPx()
        drawArc(Lime, -150f, 302f, false, style = Stroke(line, cap = StrokeCap.Round))
        drawLine(Lime, center, Offset(w * .50f, w * .24f), line, StrokeCap.Round)
        drawLine(Lime, center, Offset(w * .71f, w * .63f), line, StrokeCap.Round)
    }
}

@Composable
private fun HistorySwitch(history: History, busy: Boolean, choose: (Boolean) -> Unit) {
    val enabled = history.consent == History.Consent.ON
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Column(Modifier.weight(1f)) {
            Label("ذخیرهٔ جلسه‌های کامل", 15, Milk, true)
            Label(when {
                enabled -> "فقط روی این گوشی"
                history.rows.isEmpty() -> "خاموش است. فقط پیش‌نویس می‌ماند."
                else -> "خاموش است. سوابق قبلی می‌مانند."
            }, 13, Mist)
        }
        Switch(checked = enabled, onCheckedChange = choose, enabled = !busy,
            modifier = Modifier.semantics { contentDescription = "ذخیرهٔ جلسه‌های کامل" })
    }
}

@Composable
internal fun HistoryTile(vm: DemoModel, open: () -> Unit) {
    val history = vm.history
    val last = history.latest()
    Column(Modifier.fillMaxWidth().background(Card, round)) {
        Row(Modifier.fillMaxWidth().clickable(enabled = !vm.saving, role = Role.Button, onClick = open)
            .padding(16.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            ClockMark()
            Column(Modifier.weight(1f)) {
                Label(if (last == null) "سوابق من" else "آخرین جلسه", 16, Milk, true)
                Label(if (last == null) "هنوز جلسه‌ای ثبت نشده"
                    else "${Session.SIZE.fa()} ست  •  ${last.totalReps.fa()} تکرار", 14, Mist)
                if (last != null) Label(persianDate(last.finishedAt), 12, Mist)
            }
            Label("همهٔ جلسه‌ها", 14, Lime, true)
        }
        HorizontalDivider(Modifier.padding(horizontal = 16.dp), color = Edge)
        HistorySwitch(history, vm.saving, vm::choose)
    }
}

@Composable
internal fun HistoryPage(vm: DemoModel, close: () -> Unit) {
    if (vm.backups.visible) {
        BackupPage(vm)
        return
    }
    val history = vm.history
    var selected by remember { mutableStateOf<Long?>(null) }
    var confirm by remember { mutableStateOf(false) }
    val workout = history.rows.find { it.id == selected }
    val list = rememberLazyListState()
    val back = {
        if (!vm.saving) {
            if (workout == null) close() else selected = null
        }
    }
    BackHandler { back() }
    Column(Modifier.fillMaxSize().background(Ink).safeDrawingPadding(), horizontalAlignment = Alignment.CenterHorizontally) {
        Column(Modifier.widthIn(max = 520.dp).fillMaxSize().padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Label(if (workout == null) "سوابق من" else "جزئیات جلسه", 25, Milk, true, Modifier.weight(1f))
                Label("آزمایشی", 13, Lime, true, Modifier.background(Edge, CircleShape)
                    .padding(horizontal = 12.dp, vertical = 5.dp))
            }
            if (workout == null) {
                LazyColumn(Modifier.weight(1f).fillMaxWidth(), state = list,
                    verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    item {
                        Box(Modifier.background(Card, round)) {
                            HistorySwitch(history, vm.saving, vm::choose)
                        }
                    }
                    if (history.unreadable) item {
                        Label("بعضی از سوابق خوانده نشدند. داده‌های آن‌ها تغییری نکرده‌اند.", 14, Rose)
                    }
                    if (history.rows.isEmpty()) {
                        item {
                            Column(Modifier.fillMaxWidth().padding(vertical = 30.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                ClockMark()
                                Label("هنوز سابقه‌ای نداری", 19, Milk, true)
                                Label(if (history.consent == History.Consent.ON)
                                    "پس از ثبت ست آخر، اولین جلسه اینجا می‌آید."
                                else "برای نگهداری جلسات، ذخیره را روشن کن.", 14, Mist)
                            }
                        }
                    } else {
                        item { Label("${history.rows.size.fa()} جلسه  •  از تازه‌ترین", 14, Mist) }
                        items(history.rows, key = { it.id }) { entry ->
                            Column(Modifier.fillMaxWidth().background(Card, round)
                                .clickable(role = Role.Button, onClickLabel = "جزئیات جلسه") { selected = entry.id }
                                .padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Label(persianDate(entry.finishedAt), 14, Mist)
                                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                    Label("${Session.SIZE.fa()} ست  •  ${entry.totalReps.fa()} تکرار", 18, Milk, true, Modifier.weight(1f))
                                    Label("جزئیات", 14, Lime, true)
                                }
                            }
                        }
                    }
                }
            } else {
                Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    Label(persianDate(workout.finishedAt), 15, Mist)
                    Column(Modifier.fillMaxWidth().background(Card, round).padding(18.dp),
                        verticalArrangement = Arrangement.spacedBy(14.dp)) {
                        Label("حرکت نمونه", 16, Mist)
                        Label("${workout.totalReps.fa()} تکرار در ${Session.SIZE.fa()} ست", 22, Lime, true)
                        repeat(Session.SIZE) { index ->
                            val set = workout.entry(index)
                            HorizontalDivider(color = Edge)
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                                Label("ست ${(index + 1).fa()}", 15, Mist)
                                Label("${set.reps.fa()} تکرار  •  ${set.weight()} کیلوگرم", 16, Milk, true, Modifier.weight(1f))
                            }
                        }
                    }
                    TextButton(onClick = { confirm = true }, enabled = !vm.saving, modifier = Modifier.fillMaxWidth()) {
                        Label("حذف این جلسه", 16, Rose)
                    }
                }
            }
            if (workout == null) {
                Action(if (history.rows.isEmpty()) "بازیابی از فایل" else "پشتیبان و بازیابی") {
                    vm.backups.open()
                }
            }
            Action(if (workout == null) "بازگشت" else "همهٔ جلسه‌ها", Card, Milk, back)
        }
    }
    if (confirm && workout != null) AlertDialog(
        onDismissRequest = { confirm = false },
        title = { Label("این جلسه حذف شود؟", 21, Milk, true) },
        text = { Label("جلسهٔ ${persianDate(workout.finishedAt)} از سوابق این گوشی حذف می‌شود. فایل‌های پشتیبان قبلی تغییری نمی‌کنند.") },
        confirmButton = { TextButton(onClick = {
            confirm = false
            vm.delete(workout.id)
        }) { Label("حذف جلسه", 16, Rose) } },
        dismissButton = { TextButton(onClick = { confirm = false }) { Label("انصراف", 16, Lime) } })
}

@Composable
internal fun PreviousSet(item: Session.Entry, index: Int) {
    Column(Modifier.fillMaxWidth().background(Color(0xFF152622), RoundedCornerShape(16.dp))
        .border(1.dp, Color(0xFF2B473C), RoundedCornerShape(16.dp))
        .padding(horizontal = 16.dp, vertical = 10.dp)) {
        Label("دفعهٔ قبل  •  ست ${(index + 1).fa()}", 13, Mist)
        Label("${item.reps.fa()} تکرار  •  ${item.weight()} کیلوگرم", 16, Lime, true)
    }
}
