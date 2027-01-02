package ai.gms.fitcoach.preview;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/** Private preview history. One versioned value per completed session, newest first. */
public final class History {
    public enum Consent { ASK, ON, OFF }

    private static final String CHOICE = "history.consent";
    static final String PREFIX = "history.row.";
    public static final String DRAFT = "draft";

    public static final class Workout {
        public final long id, finishedAt;
        public final UUID uid;
        final String data;
        public final int totalReps;
        private final Session.Entry[] sets;

        Workout(long id, String encoded) {
            if (id <= 0 || encoded.length() > 96) throw new IllegalArgumentException();
            // Rows written by 0.1.8 have no portable identifier.
            int split = encoded.indexOf('|');
            uid = split < 0 ? null : UUID.fromString(encoded.substring(0, split));
            if (uid != null && (uid.version() != 4 || uid.variant() != 2 ||
                    !encoded.startsWith(uid.toString() + "|"))) throw new IllegalArgumentException();
            data = encoded.substring(split + 1);
            String[] fields = data.split(":", -1);
            if (fields.length != 2 + 2 * Session.SIZE || !fields[0].equals(Session.MOVEMENT))
                throw new IllegalArgumentException();
            this.id = id;
            finishedAt = Long.parseLong(fields[1]);
            if (finishedAt < 0 || finishedAt > 253402300799999L) throw new IllegalArgumentException();
            sets = new Session.Entry[Session.SIZE];
            StringBuilder canonical = new StringBuilder(Session.MOVEMENT).append(':').append(finishedAt);
            int sum = 0;
            for (int i = 0; i < sets.length; i++) {
                sets[i] = Session.Entry.checked(Integer.parseInt(fields[2 * i + 2]),
                        Integer.parseInt(fields[2 * i + 3]));
                sum += sets[i].reps;
                canonical.append(':').append(sets[i].reps).append(':').append(sets[i].halves);
            }
            if (!data.equals(canonical.toString())) throw new IllegalArgumentException();
            totalReps = sum;
        }

        public Session.Entry entry(int index) { return sets[index]; }
    }

    /** Apply a single editor transaction. Retry the same change on a failed write. */
    public static final class Change {
        private final Map<String, String> writes;
        public final boolean finish;
        public final long savedId;

        private Change(String key, String value, boolean finish, long savedId) {
            writes = new HashMap<>();
            if (finish && savedId != 0) writes.put(DRAFT, null);
            writes.put(key, value);
            this.finish = finish;
            this.savedId = savedId;
        }

        Change(Map<String, String> additions) {
            writes = new HashMap<>(additions);
            finish = false;
            savedId = 0;
        }

        public interface Editor {
            void put(String key, String value);
            boolean commit();
        }

        public boolean write(Editor editor) {
            // Include every row in one editor transaction. Null removes a key.
            writes.forEach(editor::put);
            return editor.commit();
        }

        public boolean matches(Map<String, ?> stored) {
            for (Map.Entry<String,String> entry : writes.entrySet()) {
                if (entry.getValue() == null ? stored.containsKey(entry.getKey()) :
                        !entry.getValue().equals(stored.get(entry.getKey()))) return false;
            }
            return true;
        }
    }

    public final Consent consent;
    public final List<Workout> rows;
    public final boolean unreadable;
    final long nextId;

    public History(Map<String, ?> stored) {
        Object choice = stored.get(CHOICE);
        consent = "on".equals(choice) ? Consent.ON : "off".equals(choice) ? Consent.OFF : Consent.ASK;
        List<Workout> valid = new ArrayList<>();
        HashSet<UUID> seen = new HashSet<>();
        long maxId = 0;
        boolean damaged = false;
        for (Map.Entry<String, ?> pair : stored.entrySet()) {
            String key = pair.getKey();
            if (!key.startsWith(PREFIX)) continue;
            try {
                long id = Long.parseLong(key.substring(PREFIX.length()));
                if (!key.equals(PREFIX + id) || id <= 0 || id >= Long.MAX_VALUE)
                    throw new IllegalArgumentException();
                // A malformed row must not be overwritten when adding a valid one.
                maxId = Math.max(maxId, id);
                if (!(pair.getValue() instanceof String)) throw new IllegalArgumentException();
                Workout row = new Workout(id, (String) pair.getValue());
                if (row.uid != null && !seen.add(row.uid)) damaged = true;
                valid.add(row);
            } catch (IllegalArgumentException invalid) {
                damaged = true;
            }
        }
        valid.sort((a, b) -> a.finishedAt == b.finishedAt ?
                Long.compare(b.id, a.id) : Long.compare(b.finishedAt, a.finishedAt));
        rows = Collections.unmodifiableList(valid);
        unreadable = damaged;
        nextId = maxId + 1;
    }

    /** One-time in-place upgrade. Keep the old keys, payload, draft and consent. */
    public Change upgrade() {
        Map<String, String> rowsToUpgrade = new HashMap<>();
        for (Workout row : rows) {
            if (row.uid == null) rowsToUpgrade.put(PREFIX + row.id, UUID.randomUUID() + "|" + row.data);
        }
        return rowsToUpgrade.isEmpty() ? null : new Change(rowsToUpgrade);
    }

    public boolean transferable() {
        if (unreadable) return false;
        for (Workout row : rows) if (row.uid == null) return false;
        return true;
    }

    public Workout latest() { return rows.isEmpty() ? null : rows.get(0); }

    public Session.Entry previous(int index) {
        if (consent != Consent.ON || latest() == null || index < 0 || index >= Session.SIZE) return null;
        return latest().entry(index);
    }

    /** Compare recorded sets only. Never change today's input or recommend a load. */
    public static Integer difference(Session.Entry before, Session.Entry after) {
        return before != null && after != null && before.halves == after.halves
                ? Integer.valueOf(after.reps - before.reps) : null;
    }

    public Change choose(boolean enabled) {
        return new Change(CHOICE, enabled ? "on" : "off", false, 0);
    }

    public Change remove(long id) {
        for (Workout row : rows) {
            if (row.id == id) return new Change(PREFIX + id, null, false, 0);
        }
        return null;
    }

    /** An edit is allowed only for the just-finished session, identified by its id. */
    public Change finish(Session session, long editingId, long wall) {
        if (session.screen != Session.Screen.FINISHED || session.count != Session.SIZE) return null;
        if (consent != Consent.ON) return new Change(DRAFT, null, true, 0);
        long id = nextId;
        UUID uid = UUID.randomUUID();
        if (editingId != 0) {
            // Insertion order and workout dates can differ after a clock change or an import.
            if (editingId != nextId - 1) return null;
            Workout current = null;
            for (Workout row : rows) if (row.id == editingId) current = row;
            if (current == null) return null;
            if (current.uid != null) uid = current.uid;
            id = editingId;
            wall = current.finishedAt;
        }
        if (id == Long.MAX_VALUE || wall < 0 || wall > 253402300799999L) return null;
        StringBuilder value = new StringBuilder(Session.MOVEMENT).append(':').append(wall);
        for (int i = 0; i < session.count; i++) {
            Session.Entry set = session.entry(i);
            value.append(':').append(set.reps).append(':').append(set.halves);
        }
        return new Change(PREFIX + id, uid + "|" + value, true, id);
    }
}
