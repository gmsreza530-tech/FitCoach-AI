import ai.gms.fitcoach.preview.History;
import ai.gms.fitcoach.preview.Session;
import java.util.HashMap;
import java.util.Map;
import static ai.gms.fitcoach.preview.History.Consent.*;
import static ai.gms.fitcoach.preview.Session.Screen.*;

public class HistoryTest {
    static int checks;
    static void expect(boolean value) {
        if (!value) throw new AssertionError("history check " + (checks + 1));
        checks++;
    }

    // Each commit publishes all staged changes together, just like one preferences editor.
    static class Store implements History.Change.Editor {
        Map<String, String> disk = new HashMap<>(), pending = new HashMap<>();
        boolean fail;
        public void put(String key, String value) { pending.put(key, value); }
        public boolean commit() {
            if (!fail) pending.forEach((k, v) -> {
                if (v == null) disk.remove(k); else disk.put(k, v);
            });
            pending.clear();
            return !fail;
        }
        History read() { return new History(disk); }
        History apply(History.Change change) {
            if (!change.write(this)) throw new AssertionError("unexpected failure");
            return read();
        }
    }

    public static void main(String[] args) {
        Store store = new Store();
        String legacy = "v1:0:9:25:2:8:20:10:22";
        store.disk.put("draft", legacy);
        Session resume = Session.restore(legacy, 0, 10);
        expect(resume.screen == RESUME && resume.totalReps == 18);
        Session last = resume.start(true, 100);
        Session done = last.log(123);
        expect(done.screen == FINISHED && done.totalReps == 27);
        History history = store.read();
        expect(history.consent == ASK && history.rows.isEmpty() && history.previous(0) == null);
        Store disabled = new Store();
        disabled.disk.put("draft", legacy);
        disabled.apply(history.finish(done, 0, 200));
        expect(disabled.disk.isEmpty());
        history = store.apply(history.choose(true));
        expect(history.consent == ON && legacy.equals(store.disk.get("draft")));
        for (Session invalid : new Session[]{new Session(), resume, last, last.stop(),
                new Session().start(true, 0).log(10), resume.start(false, 0)}) {
            expect(history.finish(invalid, 0, 200) == null);
        }
        History.Change add = history.finish(done, 0, 200);
        store.fail = true;
        expect(!add.write(store) && store.read().rows.isEmpty() && legacy.equals(store.disk.get("draft")));
        store.fail = false;
        history = store.apply(add);
        expect(!store.disk.containsKey("draft") && history.rows.size() == 1);
        history = store.apply(add);
        expect(history.rows.size() == 1 && history.latest().totalReps == 27);
        expect(history.latest().finishedAt == 200 && history.latest().id == add.savedId);
        expect(history.previous(0).reps == 8 && history.previous(1).halves == 22);
        expect(history.previous(2).reps == 9 && history.previous(2).halves == 25);
        expect(history.previous(3) == null && history.previous(-1) == null);
        expect(history.finish(done, 80, 202) == null);
        History snapshot = history;
        Session corrected = done.correct(2, 8, 25);
        history = store.apply(history.finish(corrected, add.savedId, 450));
        expect(history.rows.size() == 1 && history.latest().totalReps == 26);
        expect(history.latest().finishedAt == 200 && history.latest().entry(2).reps == 8);
        expect(snapshot.latest().totalReps == 27);
        expect(History.difference(snapshot.previous(2), history.previous(2)) == -1);
        expect(History.difference(history.previous(2), snapshot.previous(2)) == 1);
        expect(History.difference(history.previous(1), snapshot.previous(1)) == 0);
        expect(History.difference(history.previous(0), snapshot.previous(1)) == null);
        expect(History.difference(null, snapshot.previous(1)) == null);
        // Ties use local creation order. A backdated entry stays editable, but must not
        // replace a more recent comparison when importing or after a phone clock reset.
        history = store.apply(history.finish(done, 0, 200));
        long tied = history.latest().id;
        History.Change backdated = history.finish(done.correct(0, 20, 0), 0, 100);
        history = store.apply(backdated);
        expect(history.rows.size() == 3 && history.latest().finishedAt == 200);
        expect(history.latest().id == tied && history.previous(0).reps == 8);
        expect(history.rows.get(2).entry(0).reps == 20 && history.rows.get(2).entry(0).halves == 0);
        history = store.apply(history.finish(corrected, backdated.savedId, 999));
        expect(history.rows.get(2).finishedAt == 100 && history.rows.get(2).totalReps == 26);
        expect(history.finish(done, add.savedId, 300) == null);
        long newest = backdated.savedId;
        expect(history.remove(9000) == null);
        History.Change deletion = history.remove(newest);
        expect(store.read().rows.size() == 3); // no commit when cancelled
        store.fail = true;
        expect(!deletion.write(store) && store.read().rows.size() == 3);
        store.fail = false;
        store.disk.put("draft", legacy);
        history = store.apply(deletion);
        expect(history.rows.size() == 2 && history.previous(0).reps == 8);
        expect(legacy.equals(store.disk.get("draft")));
        history = store.apply(history.choose(false));
        expect(history.consent == OFF && history.previous(0) == null && history.rows.size() == 2);
        history = store.apply(history.finish(done, 0, 800));
        expect(!store.disk.containsKey("draft") && history.rows.size() == 2);
        history = store.apply(history.choose(true));
        expect(history.previous(2).reps == 9);
        while (!history.rows.isEmpty()) history = store.apply(history.remove(history.latest().id));
        expect(history.latest() == null && history.previous(0) == null);
        expect(store.disk.size() == 1);
        for (String bad : new String[]{"demo1:1:8:1", "other:1:8:20:10:22:9:25",
                "demo1:-1:8:20:10:22:9:25", "demo1:1:8:20:0:22:9:25", "demo1:1:8:20:10:22:9:1001",
                "demo1:1:8:20:10:22:100:2", "demo1:1:8:20:10:22:9:x", "x".repeat(150)}) {
            store.disk.put("history.row.1", bad);
            history = store.read();
            expect(history.unreadable && history.latest() == null);
        }
        store.disk.put("history.row.invalid", "bad");
        history = store.apply(history.finish(done, 0, 999));
        expect(history.unreadable && history.latest().id == 2 && history.rows.size() == 1);
        expect(store.disk.containsKey("history.row.1"));
        expect(new History(Map.of("history.consent", "unknown")).consent == ASK);
        expect(new History(Map.of("history.row.2", false)).unreadable);
        for (int i = 0; i < 300; i++) {
            Session s = done.correct(1, i % 99 + 1, i % 1001);
            History.Change c = history.finish(s, 0, 1000L + i);
            history = store.apply(c);
            history = store.apply(history.finish(s.correct(0, 1, 1000), c.savedId, 1500L + i));
            if (history.rows.size() != 2 + i || history.latest().totalReps != 11 + i % 99 ||
                    history.previous(1).halves != i || history.previous(0).halves != 1000)
                throw new AssertionError("history cycle " + i);
        }
        System.out.println(checks + " history checks and 300 save/edit/reopen cycles passed");
    }
}
