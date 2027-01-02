package ai.gms.fitcoach.preview

import android.content.ContentResolver
import android.net.Uri
import androidx.compose.runtime.*
import java.io.IOException
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** One transfer at a time. File permissions and selections live only in the current UI flow. */
internal class BackupModel(
    private val resolver: ContentResolver,
    private val scope: CoroutineScope,
    private val vm: DemoModel
) {
    var visible by mutableStateOf(false)
        private set
    var working by mutableStateOf(false)
        private set
    var preview by mutableStateOf<WorkoutBackup.Preview?>(null)
        private set
    var selected by mutableStateOf(emptySet<UUID>())
        private set
    var notice by mutableStateOf<String?>(null)
        private set
    var error by mutableStateOf(false)
        private set
    private var source: Uri? = null

    private fun ready() = visible && vm.canManage() && !working

    fun open() {
        if (vm.canManage()) visible = true
    }

    private fun clearPreview() {
        selected = emptySet()
        preview = null
        source = null
    }

    fun back() {
        if (!ready()) return
        if (preview == null) visible = false
        clearPreview()
        notice = null
        error = false
    }

    fun pickerError() {
        notice = "انتخاب فایل ممکن نشد. دوباره تلاش کن."
        error = true
    }

    fun choose(ids: Set<UUID>) {
        if (ready()) selected = ids
    }

    private fun readFile(uri: Uri): ByteArray {
        require(uri.scheme == ContentResolver.SCHEME_CONTENT)
        return resolver.openInputStream(uri)?.use { WorkoutBackup.read(it) }
            ?: throw IOException()
    }

    // Only file I/O and parsing run on the worker. All UI and consent state stays on main.
    private fun <T> transfer(message: String, io: () -> T, success: (T) -> Unit) {
        if (!ready()) return
        working = true
        error = false
        notice = null
        scope.launch {
            try {
                val result = withContext(Dispatchers.IO) { io() }
                success(result)
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                clearPreview()
                error = true
                notice = message
            } finally {
                working = false
            }
        }
    }

    fun exportTo(uri: Uri) {
        if (preview != null) return
        val local = vm.history
        transfer("ذخیره یا بررسی فایل کامل نشد. به این نسخه تکیه نکن. فضای خالی و محل ذخیره را بررسی کن.", {
            require(uri.scheme == ContentResolver.SCHEME_CONTENT)
            val data = WorkoutBackup.export(local)
            resolver.openOutputStream(uri, "wt")?.use { it.write(data) } ?: throw IOException()
            if (!data.contentEquals(readFile(uri))) throw IOException()
        }) {
            notice = "فایل پشتیبان با ${local.rows.size.fa()} جلسه ذخیره و بررسی شد."
        }
    }

    fun inspect(uri: Uri) {
        if (preview != null) return
        val local = vm.history
        transfer("فایل خوانده نشد یا با این نسخه سازگار نیست. سوابق تغییری نکردند.", {
            WorkoutBackup.inspect(local, readFile(uri))
        }) { checked ->
            source = uri
            preview = checked
            selected = checked.fresh.map { it.uid }.toSet()
        }
    }

    fun confirm() {
        val uri = source ?: return
        val plan = preview ?: return
        val ids = selected
        val local = vm.history
        if (!plan.fits(local, ids.size)) return
        transfer("فایل تغییر کرده یا قابل بررسی نیست. برای تأیید دوباره فایل را انتخاب کن.", {
            plan.plan(local, readFile(uri), ids)
        }) { change ->
            check(vm.history === local)
            vm.restore(change, ids.size)
        }
    }

    fun saved(count: Int) {
        clearPreview()
        error = false
        notice = "${count.fa()} جلسه اضافه شد. اکنون ${vm.history.rows.size.fa()} جلسه داری."
    }
}
