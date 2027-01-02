import ai.gms.fitcoach.preview.History;
import ai.gms.fitcoach.preview.Session;
import ai.gms.fitcoach.preview.WorkoutBackup;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.*;
import java.util.zip.CRC32;
import static java.nio.charset.StandardCharsets.US_ASCII;
import static ai.gms.fitcoach.preview.WorkoutBackup.*;

public class BackupTest {
    static int checks;
    static void check(boolean ok) {
        if (!ok) throw new AssertionError("backup check " + (checks + 1));
        checks++;
    }

    interface Attempt { void run() throws IOException; }
    static void reject(Attempt attempt) {
        try { attempt.run(); } catch (IllegalArgumentException | IOException e) { checks++; return; }
        throw new AssertionError("accepted invalid data at " + (checks + 1));
    }

    static class Phone extends HistoryTest.Store {
        void add(int reps, long time) {
            if (read().consent != History.Consent.ON) apply(read().choose(true));
            apply(read().finish(session(reps), 0, time));
        }
        byte[] backup() { return WorkoutBackup.export(read()); }
    }

    static Session session(int reps) {
        return new Session().start(true, 0).log(0).tick(46000).log(47000)
                .tick(93000).log(94000).correct(0, reps, 25);
    }

    // Recalculate the integrity check to test validation independently of accidental corruption.
    static byte[] pack(String body) {
        CRC32 crc = new CRC32();
        crc.update(body.getBytes(US_ASCII));
        return (body + Long.toHexString(crc.getValue()) + "\n").getBytes(US_ASCII);
    }

    public static void main(String[] args) throws Exception {
        String draft = "v1:0:9:25:2:8:20:10:22";
        Phone old = new Phone();
        old.disk.put("history.row.1", "demo1:100:8:25:10:25:10:25");
        old.disk.put("draft", draft);
        old.disk.put("test.unrelated", "never-export");
        reject(old::backup);
        History.Change upgrade = old.read().upgrade();
        old.fail = true;
        check(!upgrade.write(old));
        old.fail = false;
        check(old.read().rows.get(0).totalReps == 28);
        old.apply(upgrade);
        check(old.read().upgrade() == null && draft.equals(old.disk.get("draft")));
        check(old.read().consent == History.Consent.ASK && old.read().latest().id == 1);
        byte[] first = old.backup();
        String contents = new String(first, US_ASCII);
        check(!contents.contains("draft") && !contents.contains(draft) &&
                !contents.contains("never-export") && !contents.contains("consent"));
        check(Arrays.equals(first, read(new ByteArrayInputStream(first))));
        check(Arrays.equals(first, old.backup()));

        Phone empty = new Phone();
        reject(empty::backup);
        Preview clean = inspect(empty.read(), first);
        check(clean.fresh.size() == 1 && clean.duplicates == 0 && clean.conflicts.isEmpty());
        UUID uid = clean.fresh.get(0).uid;
        check(uid.equals(old.read().latest().uid));
        reject(() -> clean.plan(empty.read(), first, Set.of()));
        reject(() -> clean.plan(empty.read(), first, Set.of(UUID.randomUUID())));
        empty.apply(clean.plan(empty.read(), first, Set.of(uid)));
        check(Arrays.equals(empty.backup(), first) && empty.read().consent == History.Consent.ASK);
        check(empty.read().latest().entry(0).halves == 25 && empty.read().previous(0) == null);
        reject(() -> clean.plan(empty.read(), first, Set.of(uid)));
        check(inspect(empty.read(), first).duplicates == 1);

        // Same local number, two different devices. The older record cannot become "previous".
        Phone other = new Phone();
        other.add(11, 300);
        check(other.read().latest().id == old.read().latest().id);
        Preview mixed = inspect(other.read(), first);
        other.apply(mixed.plan(other.read(), first, Set.of(uid)));
        check(other.read().rows.size() == 2 && other.read().previous(0).reps == 11);
        check(other.read().rows.get(1).entry(0).reps == 8);

        // Four local sessions vs six in the file: 2 new, 3 identical and 1 conflicting edit.
        Phone from = new Phone(), to = new Phone();
        for (int i = 0; i < 4; i++) from.add(10, 100 + i);
        to.disk.putAll(from.disk);
        UUID edited = to.read().latest().uid;
        to.apply(to.read().finish(session(17), to.read().latest().id, 555));
        check(edited.equals(to.read().latest().uid));
        to.apply(to.read().choose(false));
        to.disk.put("draft", draft);
        from.add(15, 104);
        from.add(16, 105);
        byte[] six = from.backup();
        Map<String, String> before = new HashMap<>(to.disk);
        Preview p = inspect(to.read(), six);
        check(p.duplicates == 3 && p.fresh.size() == 2 && p.conflicts.size() == 1);
        check(p.conflicts.get(0).local.totalReps == 37 && p.conflicts.get(0).incoming.totalReps == 30);
        Set<UUID> both = Set.of(p.fresh.get(0).uid, p.fresh.get(1).uid);
        reject(() -> p.plan(to.read(), first, both));
        reject(() -> p.plan(to.read(), six, Set.of(edited)));
        History.Change change = p.plan(to.read(), six, both);
        check(to.disk.equals(before)); // cancel or back before confirmation
        to.fail = true;
        check(!change.write(to) && to.disk.equals(before));
        to.fail = false;
        to.apply(change);
        check(change.matches(to.disk));
        check(to.read().rows.size() == 6 && to.read().consent == History.Consent.OFF);
        check(to.read().previous(0) == null && to.disk.entrySet().containsAll(before.entrySet()));
        check(to.read().latest().entry(0).reps == 16);
        Preview repeat = inspect(to.read(), six);
        check(repeat.fresh.isEmpty() && repeat.duplicates == 5 && repeat.conflicts.size() == 1);
        reject(() -> p.plan(to.read(), six, both));

        Phone partial = new Phone();
        Preview options = inspect(partial.read(), six);
        partial.apply(options.plan(partial.read(), six, Set.of(options.fresh.get(4).uid)));
        check(partial.read().rows.size() == 1 && inspect(partial.read(), six).fresh.size() == 5);
        check(!options.fits(partial.read(), LIMIT) && !options.fits(partial.read(), 0));

        Phone damaged = new Phone();
        damaged.disk.put("history.row.1", "bad");
        reject(damaged::backup);
        reject(() -> inspect(damaged.read(), six));
        damaged.disk.put("history.row.1", old.disk.get("history.row.1"));
        damaged.disk.put("history.row.2", old.disk.get("history.row.1"));
        check(damaged.read().unreadable);
        reject(damaged::backup);
        reject(() -> read(new ByteArrayInputStream(new byte[524289])));
        reject(() -> inspect(to.read(), new byte[0]));
        reject(() -> inspect(to.read(), Arrays.copyOf(first, first.length - 2)));
        reject(() -> inspect(to.read(), Arrays.copyOf(first, first.length + 1)));
        reject(() -> inspect(to.read(), contents.replace(":8:", ":9:").getBytes(US_ASCII)));
        String[] lines = contents.split("\n");
        String head = lines[0] + "\n1\n";
        String row = lines[2];
        reject(() -> inspect(to.read(), pack(lines[0] + "\n2\n" + row + "\n" + row + "\n")));
        reject(() -> inspect(to.read(), pack(head.replace("/1", "/2") + row + "\n")));
        reject(() -> inspect(to.read(), pack(head.replace("half-kg", "kg") + row + "\n")));
        for (String bad : new String[]{row.replace("demo1", "real"), row.replace(":8:", ":0:"),
                row.replace(":25:", ":1001:"), row.replace(":8:", ":100:"), row.replace(":8:", ":+8:"),
                row.replace(":100:", ":-1:"), row.substring(37), row + ":0", "draft", "X".repeat(97)})
            reject(() -> inspect(to.read(), pack(head + bad + "\n")));
        check(to.read().rows.size() == 6 && draft.equals(to.disk.get("draft")));
        System.out.println(checks + " backup checks passed");
    }
}
