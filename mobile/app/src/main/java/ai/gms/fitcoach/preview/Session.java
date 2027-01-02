package ai.gms.fitcoach.preview;

import java.util.Arrays;

/** A sample session. All transitions return immutable snapshots. */
public final class Session {
    public enum Screen { HOME, RESUME, SET, REST, FINISHED, STOPPED }
    public static final int SIZE = 3;
    // Never compare this sample with a real catalog exercise.
    static final String MOVEMENT = "demo1";
    public static final int REST_SECONDS = 45;
    private static final long REST_MS = REST_SECONDS * 1000L;
    private static final Entry SAMPLE = new Entry(10, 25);

    /** Load is stored in half kilos, never in floating point. */
    public static final class Entry {
        public final int reps, halves;

        private Entry(int reps, int halves) {
            this.reps = reps;
            this.halves = halves;
        }

        private static boolean valid(int reps, int halves) {
            return reps >= 1 && reps <= 99 && halves >= 0 && halves <= 1000;
        }

        static Entry checked(int reps, int halves) {
            if (!valid(reps, halves)) throw new IllegalArgumentException();
            return new Entry(reps, halves);
        }

        public Entry adjust(int dr, int dh) {
            int r = (int) Math.max(1, Math.min(99, (long) reps + dr));
            int h = (int) Math.max(0, Math.min(1000, (long) halves + dh));
            return new Entry(r, h);
        }
    }

    public final Screen screen;
    public final int count, totalReps;
    public final Entry current;
    private final Entry[] entries;
    private final long until;

    public Session() { this(Screen.HOME, new Entry[0], SAMPLE, 0); }

    private Session(Screen screen, Entry[] entries, Entry current, long until) {
        this.screen = screen;
        this.entries = entries;
        this.current = current;
        this.until = until;
        count = entries.length;
        int sum = 0;
        for (Entry entry : entries) sum += entry.reps;
        totalReps = sum;
    }

    public Entry entry(int index) { return entries[index]; }

    public Session start(boolean clear, long now) {
        if (screen != Screen.HOME && screen != Screen.RESUME) return this;
        if (!clear) return stop();
        boolean resting = screen == Screen.RESUME && until > now;
        return new Session(resting ? Screen.REST : Screen.SET, entries, current, resting ? until : 0);
    }

    public Session adjust(int dr, int dh) {
        return screen == Screen.SET ?
                new Session(screen, entries, current.adjust(dr, dh), 0) : this;
    }

    public Session log(long now) {
        if (screen != Screen.SET || count >= SIZE) return this;
        Entry[] copy = Arrays.copyOf(entries, count + 1);
        copy[count] = current;
        boolean last = copy.length == SIZE;
        return new Session(last ? Screen.FINISHED : Screen.REST, copy,
                current, last ? 0 : now + REST_MS);
    }

    public Session correct(int index, int reps, int halves) {
        if (screen != Screen.SET && screen != Screen.REST && screen != Screen.FINISHED) return this;
        if (index < 0 || index >= count || !Entry.valid(reps, halves)) return this;
        Entry[] copy = entries.clone();
        copy[index] = new Entry(reps, halves);
        // The next set's input and the original rest deadline are independent of edits.
        return new Session(screen, copy, current, until);
    }

    public int remaining(long now) {
        return screen == Screen.REST ? (int) ((Math.max(0, until - now) + 999) / 1000) : 0;
    }

    public Session tick(long now) { return remaining(now) == 0 ? nextSet() : this; }

    public Session nextSet() {
        return screen == Screen.REST ? new Session(Screen.SET, entries, current, 0) : this;
    }

    public Session stop() {
        return new Session(Screen.STOPPED, new Entry[0], new Entry(0, 0), 0);
    }

    // Only an unfinished demo can be recovered. No account, pain details or history.
    // Use elapsed time while open and a bounded wall-clock deadline across a restart.
    public String draft(long now, long wall) {
        if (screen != Screen.SET && screen != Screen.REST && screen != Screen.RESUME) return null;
        long deadline = until > now ? wall + (until - now) : 0;
        StringBuilder value = new StringBuilder("v1:").append(deadline)
                .append(':').append(current.reps).append(':').append(current.halves)
                .append(':').append(count);
        for (Entry entry : entries) value.append(':').append(entry.reps).append(':').append(entry.halves);
        return value.toString();
    }

    public static Session restore(String raw, long now, long wall) {
        if (raw == null || raw.length() > 96) return new Session();
        String[] fields = raw.split(":", -1);
        if (fields.length < 5 || !fields[0].equals("v1")) return new Session();
        try {
            long deadline = Long.parseLong(fields[1]);
            int reps = Integer.parseInt(fields[2]);
            int halves = Integer.parseInt(fields[3]);
            int n = Integer.parseInt(fields[4]);
            if (!Entry.valid(reps, halves) || n < 0 || n >= SIZE || fields.length != 5 + n * 2 ||
                    deadline < 0 || (n == 0 && deadline != 0)) return new Session();
            Entry[] entries = new Entry[n];
            for (int i = 0; i < n; i++) {
                int r = Integer.parseInt(fields[5 + 2 * i]);
                int h = Integer.parseInt(fields[6 + 2 * i]);
                if (!Entry.valid(r, h)) return new Session();
                entries[i] = new Entry(r, h);
            }
            long left = deadline - wall;
            long until = left > 0 && left <= REST_MS ? now + left : 0;
            return new Session(Screen.RESUME, entries, new Entry(reps, halves), until);
        } catch (NumberFormatException invalid) {
            return new Session();
        }
    }
}
