package ai.gms.fitcoach.preview;

/** Ephemeral demo. No medical data, user ID or network side effects. */
public final class Session {
    public enum Screen { HOME, SET, REST, FINISHED, STOPPED }
    public final Screen screen;
    public final int count, reps, halves, totalReps;
    public final long until;
    public static final int SIZE = 3;
    private static final long REST_MS = 45000;

    public Session() { this(Screen.HOME, 0, 10, 25, 0, 0); }

    private Session(Screen s, int count, int reps, int halves, int total, long end) {
        screen = s;
        this.count = count;
        this.reps = reps;
        this.halves = halves;
        totalReps = total;
        until = end;
    }

    public Session start(boolean clear) {
        if (screen != Screen.HOME) return this;
        return clear ? new Session(Screen.SET, 0, reps, halves, 0, 0) : stop();
    }

    public Session adjust(int dr, int dh) {
        if (screen != Screen.SET) return this;
        return new Session(screen, count, Math.max(1, Math.min(99, reps + dr)),
                Math.max(0, Math.min(1000, halves + dh)), totalReps, 0);
    }

    public Session log(long now) {
        if (screen != Screen.SET) return this;
        boolean last = count + 1 == SIZE;
        return new Session(last ? Screen.FINISHED : Screen.REST, count + 1,
                reps, halves, totalReps + reps, last ? 0 : now + REST_MS);
    }

    public int remaining(long now) {
        return screen == Screen.REST ? (int) (Math.max(0, until - now) + 999) / 1000 : 0;
    }

    public Session tick(long now) { return remaining(now) == 0 ? nextSet() : this; }

    public Session nextSet() {
        return screen == Screen.REST ? new Session(Screen.SET, count, reps, halves, totalReps, 0) : this;
    }

    public Session stop() {
        return new Session(Screen.STOPPED, 0, 0, 0, 0, 0);
    }
}
