package ai.gms.fitcoach.preview

import android.app.Application
import android.content.Context
import android.os.SystemClock
import androidx.compose.runtime.*
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class SetEdit(val index: Int, val value: Session.Entry)

class DemoModel(application: Application) : AndroidViewModel(application) {
    // Same private store and draft format as 0.1.6. No account or network needed.
    private val prefs = application.getSharedPreferences("workout_preview", Context.MODE_PRIVATE)
    var history by mutableStateOf(History(prefs.all))
        private set
    var saving by mutableStateOf(false)
        private set
    private var failed by mutableStateOf<History.Change?>(null)
    val writeFailed get() = failed != null
    private var currentId = 0L
    var comparison by mutableStateOf(history)
        private set
    private var state by mutableStateOf(Session.restore(prefs.getString(History.DRAFT, null),
        SystemClock.elapsedRealtime(), System.currentTimeMillis()))
    var session: Session
        get() = state
        set(value) {
            if (state === value || saving || writeFailed) return
            if (value.screen == Session.Screen.FINISHED) {
                val change = history.finish(value, currentId, System.currentTimeMillis()) ?: return
                state = value
                persist(change)
                return
            }
            if (state.screen == Session.Screen.HOME || state.screen == Session.Screen.RESUME) {
                // Freeze the comparison, including while correcting the final summary.
                comparison = history
                currentId = 0L
            }
            if (value.screen == Session.Screen.HOME || value.screen == Session.Screen.STOPPED) {
                currentId = 0L
                comparison = history
            }
            state = value
            prefs.edit().putString(History.DRAFT,
                value.draft(SystemClock.elapsedRealtime(), System.currentTimeMillis())).apply()
        }
    var locked by mutableStateOf(false)
    var editing by mutableStateOf<SetEdit?>(null)
    internal val backups = BackupModel(application.contentResolver, viewModelScope, this)
    private var restoredCount = 0

    init {
        history.upgrade()?.let { persist(it) }
    }

    internal fun restore(change: History.Change, count: Int) {
        check(canManage() && count > 0)
        restoredCount = count
        persist(change)
    }

    fun choose(enabled: Boolean) {
        if (canManage()) persist(history.choose(enabled))
    }

    fun delete(id: Long) {
        if (canManage()) history.remove(id)?.let { persist(it) }
    }

    internal fun canManage() = !saving && !writeFailed &&
        (session.screen == Session.Screen.HOME || session.screen == Session.Screen.RESUME)

    fun retry() { failed?.let { persist(it) } }

    private fun persist(change: History.Change) {
        if (saving) return
        saving = true
        failed = null
        viewModelScope.launch {
            val updated = withContext(Dispatchers.IO) {
                try {
                    val edit = prefs.edit()
                    val ok = change.write(object : History.Change.Editor {
                        override fun put(key: String, value: String?) {
                            edit.putString(key, value)
                        }
                        override fun commit() = edit.commit()
                    })
                    val stored = prefs.all
                    if (ok && change.matches(stored)) History(stored) else null
                } catch (_: RuntimeException) {
                    null
                }
            }
            if (updated == null) {
                failed = change
            } else {
                history = updated
                if (change.finish) currentId = change.savedId else comparison = updated
                if (restoredCount > 0) {
                    backups.saved(restoredCount)
                    restoredCount = 0
                }
            }
            saving = false
        }
    }

    fun closeEditor(save: Boolean) {
        val edit = editing ?: return
        editing = null
        val revised = if (save) session.correct(edit.index, edit.value.reps, edit.value.halves) else session
        session = revised.tick(SystemClock.elapsedRealtime())
    }
}
