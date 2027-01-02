import ai.gms.fitcoach.preview.Session;
import static ai.gms.fitcoach.preview.Session.Screen.*;

public class SessionTest {
    static int checks;
    static void expect(boolean ok) {
        if (!ok) throw new AssertionError("check " + (checks + 1));
        checks++;
    }
    public static void main(String[] args) {
        Session home = new Session();
        expect(home.screen == HOME && home.log(1) == home);
        expect(home.start(false, 0).screen == STOPPED);
        Session first = home.start(true, 0);
        expect(first.screen == SET && first.count == 0);
        expect(first.adjust(-20,-30).current.reps == 1 && first.adjust(-20,-30).current.halves == 0);
        expect(first.adjust(100,1000).current.reps == 99 && first.adjust(100,1000).current.halves == 1000);
        Session rest = first.adjust(2,-1).log(5000);
        expect(rest.count == 1 && rest.totalReps == 12 && rest.current.halves == 24);
        expect(rest.log(5001) == rest && rest.adjust(1,1) == rest);
        expect(rest.remaining(5000) == 45 && rest.remaining(49999) == 1);
        expect(rest.tick(49999) == rest && rest.tick(50000).screen == SET);
        expect(rest.tick(100000).count == 1);
        for (Session s : new Session[]{home, first, rest}) {
            Session stopped = s.stop();
            expect(stopped.screen == STOPPED && stopped.remaining(100) == 0);
            expect(stopped.tick(50000).nextSet().log(1).start(true, 0) == stopped);
            expect(stopped.count == 0 && stopped.totalReps == 0);
        }
        Session done = rest.nextSet().log(7000).nextSet().adjust(-2,0).log(9000);
        expect(done.screen == FINISHED && done.count == 3 && done.totalReps == 34);
        expect(done.log(1) == done && done.remaining(1) == 0);
        Session changed = rest.correct(0, 7, 31);
        expect(changed.count == 1 && changed.entry(0).reps == 7 && changed.entry(0).halves == 31);
        expect(changed.totalReps == 7 && rest.totalReps == 12 && rest.entry(0).halves == 24);
        expect(changed.remaining(21000) == 29 && changed.tick(50000).screen == SET);
        expect(changed.current.reps == 12 && changed.current.halves == 24);
        expect(changed.correct(0, 7, 31).totalReps == 7);
        expect(changed.correct(-1, 7, 1) == changed && changed.correct(1, 7, 1) == changed);
        expect(changed.correct(0, 0, 20) == changed && changed.correct(0, 100, 20) == changed);
        expect(changed.correct(0, 1, -1) == changed && changed.correct(0, 1, 1001) == changed);
        Session next = rest.nextSet().adjust(2, 4).correct(0, 2, 0);
        expect(next.current.reps == 14 && next.current.halves == 28);
        expect(next.log(100).totalReps == 16 && next.log(100).entry(0).halves == 0);
        Session fixed = done.correct(1, 1, 1000).correct(2, 2, 0);
        expect(fixed.totalReps == 15 && fixed.count == 3 && fixed.screen == FINISHED);
        expect(fixed.entry(0).reps == 12 && fixed.entry(1).halves == 1000 && fixed.entry(2).halves == 0);
        expect(fixed.log(100) == fixed && fixed.draft(100, 90000) == null);
        expect(first.adjust(Integer.MAX_VALUE, Integer.MAX_VALUE).current.halves == 1000);

        String draft = changed.draft(21000, 100000);
        Session prompt = Session.restore(draft, 1000, 110000);
        expect(prompt.screen == RESUME && prompt.remaining(1000) == 0);
        expect(prompt.tick(20000) == prompt && prompt.log(0) == prompt);
        expect(prompt.correct(0, 3, 0) == prompt && prompt.adjust(-1, -1) == prompt);
        expect(prompt.start(false, 1000).screen == STOPPED);
        Session resumed = prompt.start(true, 2000);
        expect(resumed.screen == REST && resumed.remaining(2000) == 18);
        expect(resumed.totalReps == 7 && resumed.entry(0).halves == 31);
        expect(resumed.current.reps == 12 && resumed.current.halves == 24);
        expect(prompt.start(true, 25000).screen == SET);
        expect(Session.restore(draft, 0, 140000).start(true, 0).screen == SET);
        expect(Session.restore(draft, 0, 50000).start(true, 0).screen == SET);
        Session pending = Session.restore(first.adjust(5, 1).draft(5, 6), 10, 11);
        expect(pending.screen == RESUME && pending.count == 0 && pending.current.reps == 15);
        expect(pending.start(true, 10).screen == SET && pending.current.halves == 26);
        for (Session s : new Session[]{home, rest, next, done, prompt}) {
            Session stopped = s.stop();
            expect(stopped.draft(0, 1) == null && stopped.correct(0, 3, 3) == stopped);
            expect(Session.restore(stopped.draft(0, 1), 0, 1).screen == HOME);
        }
        for (String bad : new String[]{null, "", "v2:0:1:1:0", "v1:0:1:1:3", "v1:0:1:1:-1",
                "v1:1:1:1:0", "v1:0:0:1:0", "v1:0:10:1001:0", "v1:0:10:5:1:12",
                "v1:0:10:5:1:12:0:", "v1:0:1:5:1:0:1", "v1:0:1:1:1:1:-1", "v1:0:x:1:0",
                "v1:999999999999999999999:1:1:0", "v1:-1:2:2:1:1:0", "v1:0:1:1:0".repeat(20)}) {
            expect(Session.restore(bad, 1, 2).screen == HOME);
        }
        // Exercise both edits and restart after each intermediate set.
        for (int i = 1; i <= 99; i++) {
            Session current = first.adjust(i - 10, i - 25);
            for (int j = 0; j < 2; j++) {
                Session saved = current.log(1000).correct(j, 100 - i, i * 10);
                current = Session.restore(saved.draft(1001, 2000), 2000, 2100)
                        .start(true, 2000).nextSet();
                if (current.count != j + 1 || current.totalReps != (j + 1) * (100 - i)
                        || current.current.reps != i || current.entry(j).halves != 10 * i)
                    throw new AssertionError("round trip at " + i);
            }
        }
        System.out.println("198 draft round trips passed");
        System.out.println(checks + " offline checks passed");
    }
}
