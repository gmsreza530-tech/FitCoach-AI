package ai.gms.fitcoach.preview

import android.app.Activity
import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.Checkbox
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp

private fun picker(create: Boolean) =
    Intent(if (create) Intent.ACTION_CREATE_DOCUMENT else Intent.ACTION_OPEN_DOCUMENT).apply {
        addCategory(Intent.CATEGORY_OPENABLE)
        putExtra(Intent.EXTRA_LOCAL_ONLY, true)
        type = if (create) "application/octet-stream" else "*/*"
        if (create) putExtra(Intent.EXTRA_TITLE, "FitCoach-${System.currentTimeMillis()}.fitcoach")
    }

@Composable
internal fun BackupPage(vm: DemoModel) {
    val model = vm.backups
    val history = vm.history
    val plan = model.preview
    val busy = model.working || vm.saving || vm.writeFailed
    val chooseFile = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (it.resultCode == Activity.RESULT_OK)
            it.data?.data?.let(model::inspect) ?: model.pickerError()
    }
    val saveFile = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (it.resultCode == Activity.RESULT_OK)
            it.data?.data?.let(model::exportTo) ?: model.pickerError()
    }
    fun pick(create: Boolean) {
        try {
            if (create) saveFile.launch(picker(true)) else chooseFile.launch(picker(false))
        } catch (_: RuntimeException) {
            model.pickerError()
        }
    }

    BackHandler { model.back() }
    BoxWithConstraints(Modifier.fillMaxSize().background(Ink).safeDrawingPadding(),
        contentAlignment = Alignment.TopCenter) {
        val actionHeight = maxHeight * 0.45f
        Column(Modifier.widthIn(max = 520.dp).fillMaxSize().padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            if (plan == null) {
                BackupOptions(history, model, Modifier.weight(1f))
            } else {
                RestorePreview(plan, model, Modifier.weight(1f), busy)
            }
            if (busy) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth(), color = Lime)
                Label(if (vm.saving) "در حال ذخیرهٔ سوابق…" else "در حال بررسی فایل…", 15, Mist)
            } else {
                // Keep actions reachable with large text and in landscape.
                LazyColumn(Modifier.fillMaxWidth().heightIn(max = actionHeight),
                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (plan != null) {
                        val count = model.selected.size
                        if (plan.fits(history, count)) {
                            item { Action("افزودن ${count.fa()} جلسه") { model.confirm() } }
                        } else if (count > 0) {
                            item { Label("تعداد جلسه‌ها زیاد است. چند مورد را از انتخاب بردار.", 14, Rose) }
                        }
                    } else if (history.transferable() && history.rows.size <= WorkoutBackup.LIMIT) {
                        if (history.rows.isNotEmpty()) {
                            item { Action("ذخیرهٔ نسخهٔ پشتیبان") { pick(true) } }
                        }
                        item { Action("بازیابی از فایل", Edge, Milk) { pick(false) } }
                    }
                    item {
                        Action(if (plan == null) "بازگشت به سوابق" else "انصراف", Card, Milk, model::back)
                    }
                }
            }
        }
    }
}

@Composable
private fun BackupOptions(history: History, model: BackupModel, modifier: Modifier) {
    LazyColumn(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        item { Label("پشتیبان و بازیابی", 24, Milk, true) }
        model.notice?.let { message ->
            item { Label(message, 16, if (model.error) Rose else Lime, true) }
        }
        item {
            Column(Modifier.fillMaxWidth().background(Card, round).padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Label("سوابق آزمایشی این گوشی", 14, Mist)
                Label("${history.rows.size.fa()} جلسهٔ کامل", 23, Lime, true)
                history.latest()?.let { Label("آخرین جلسه  •  ${persianDate(it.finishedAt)}", 14, Milk) }
                HorizontalDivider(color = Edge)
                Label("فقط تاریخ، حرکت و ست‌های ثبت‌شده در فایل می‌آیند. جلسهٔ ناتمام و تنظیمات روی گوشی می‌مانند.", 14, Mist)
            }
        }
        if (!history.transferable() || history.rows.size > WorkoutBackup.LIMIT) {
            item { Label("سوابق کامل خوانده نشدند یا تعداد از سقف ${WorkoutBackup.LIMIT.fa()} جلسه بیشتر است. انتقال انجام نمی‌شود.", 15, Rose) }
        } else {
            item { Label("روی گوشی جدید، فایل را انتخاب کن. قبل از افزودن، جلسه‌ها را می‌بینی. تنظیم ذخیرهٔ خودکار تغییر نمی‌کند.", 15, Milk) }
            item { Label("فایل رمز ندارد. فقط برای دادهٔ آزمایشی استفاده کن و در محل خصوصی نگه دار. حذف جلسه از اپ فایل‌های قبلی را تغییر نمی‌دهد.", 14, Mist) }
        }
    }
}

@Composable
private fun RestorePreview(plan: WorkoutBackup.Preview, model: BackupModel, modifier: Modifier, busy: Boolean) {
    val selected = model.selected
    LazyColumn(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item { Label("مرور پیش از بازیابی", 23, Milk, true) }
        item {
            Column(Modifier.fillMaxWidth().background(Card, round).padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Label("${plan.fresh.size.fa()} تازه   •   ${plan.duplicates.fa()} تکراری   •   ${plan.conflicts.size.fa()} متفاوت", 16, Lime, true)
                Label(if (plan.fresh.isEmpty()) "جلسهٔ تازه‌ای برای افزودن وجود ندارد."
                    else "فقط جلسه‌های انتخاب‌شده اضافه می‌شوند. سوابق فعلی باقی می‌مانند.", 14, Mist)
            }
        }
        if (plan.conflicts.isNotEmpty()) {
            item { Label("نسخه‌های متفاوت • اطلاعات گوشی حفظ می‌شود", 14, Rose, true) }
            items(plan.conflicts, key = { it.incoming.uid.toString() }) { conflict ->
                Column(Modifier.fillMaxWidth().background(Card, round).padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Label("روی گوشی", 14, Lime, true)
                    SetSummary(conflict.local)
                    HorizontalDivider(color = Edge)
                    Label("در فایل", 14, Mist, true)
                    SetSummary(conflict.incoming)
                }
            }
        }
        if (plan.fresh.isNotEmpty()) {
            item {
                val all = selected.size == plan.fresh.size
                TextButton(onClick = {
                    model.choose(if (all) emptySet() else plan.fresh.map { it.uid }.toSet())
                }, enabled = !busy) {
                    Label(if (all) "لغو انتخاب همه" else "انتخاب همه", 15, Lime, true)
                }
            }
            items(plan.fresh, key = { it.uid.toString() }) { row ->
                val checked = row.uid in selected
                Row(Modifier.fillMaxWidth().background(if (checked) Edge else Card, round)
                    .toggleable(checked, enabled = !busy, role = Role.Checkbox) {
                        model.choose(if (it) selected + row.uid else selected - row.uid)
                    }.padding(14.dp), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Checkbox(checked, onCheckedChange = null, enabled = !busy)
                    Column(Modifier.weight(1f)) { SetSummary(row) }
                }
            }
        }
    }
}

@Composable
private fun SetSummary(workout: History.Workout) {
    Label(persianDate(workout.finishedAt), 15, Milk, true)
    repeat(Session.SIZE) { i ->
        val entry = workout.entry(i)
        Label("ست ${(i + 1).fa()}   •   ${entry.reps.fa()} تکرار   •   ${entry.weight()} کیلوگرم", 14, Mist)
    }
}
