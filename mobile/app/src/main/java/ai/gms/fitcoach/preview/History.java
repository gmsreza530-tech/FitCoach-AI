package ai.gms.fitcoach.preview;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;

/** Private preview history. One versioned value per completed session, newest first. */
public final class History {
    public enum Consent { ASK, ON, OFF }

    private static final String CHOICE = "history.consent";
    private static final String PREFIX = "history.row.";
    public static final String DRAFT = "draft";

    public static final class Workout {
        public final long id, finishedAt;
        public final int totalReps;
        private final Session.Entry[] sets;

        private Workout(long id, String encoded) {
            if (id <= 0 || encoded.length() > 96) throw new IllegalArgumentException();
            String[] fields = encoded.split(":", -1);
            if (fields.length != 2 + 2 * Session.SIZE || !fields[0].equals(Session.MOVEMENT))
                throw new IllegalArgumentException();
            this.id = id;
            finishedAt = Long.parseLong(fields[1]);
            if (finishedAt < 0 || finishedAt > 253402300799999L) throw new IllegalArgumentException();
            sets = new Session.Entry[Session.SIZE];
            int sum = 0;
            for (int i = 0; i < sets.length; i++) {
                sets[i] = Session.Entry.checked(Integer.parseInt(fields[2 * i + 2]),
                        Integer.parseInt(fields[2 * i + 3]));
                sum += sets[i].reps;
            }
            totalReps = sum;
        }

        public Session.Entry entry(int index) { return sets[index]; }
    }

    /** Apply a single editor transaction. Retry the same change on a failed write. */
    public static final class Change {
        public final String key;
        public final String value;
        public final boolean finish;
        public final long savedId;

        private Change(String key, String value, boolean finish, long savedId) {
            this.key = key;
            this.value = value;
            this.finish = finish;
            this.savedId = savedId;
        }

        public interface Editor {
            void put(String key, String value);
            boolean commit();
        }

        public boolean write(Editor editor) {
            // Null removes a key. Completion and draft removal must be indivisible.
            if (finish && savedId != 0) editor.put(DRAFT, null);
            editor.put(key, value);
            return editor.commit();
        }
    }

    public final Consent consent;
    public final List<Workout> rows;
    public final boolean unreadable;
    private final long nextId;

    public History(Map<String, ?> stored) {
        Object choice = stored.get(CHOICE);
        consent = "on".equals(choice) ? Consent.ON : "off".equals(choice) ? Consent.OFF : Consent.ASK;
        List<Workout> valid = new ArrayList<>();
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
                valid.add(new Workout(id, (String) pair.getValue()));
            } catch (IllegalArgumentException invalid) {
                damaged = true;
            }
        }
        valid.sort((a, b) -> Long.compare(b.id, a.id));
        rows = Collections.unmodifiableList(valid);
        unreadable = damaged;
        nextId = maxId + 1;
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
        if (editingId != 0) {
            Workout current = latest();
            if (current == null || editingId != current.id) return null;
            id = editingId;
            wall = current.finishedAt;
        }
        if (id == Long.MAX_VALUE || wall < 0 || wall > 253402300799999L) return null;
        StringBuilder value = new StringBuilder(Session.MOVEMENT).append(':').append(wall);
        for (int i = 0; i < session.count; i++) {
            Session.Entry set = session.entry(i);
            value.append(':').append(set.reps).append(':').append(set.halves);
        }
        return new Change(PREFIX + id, value.toString(), true, id);
    }
}
