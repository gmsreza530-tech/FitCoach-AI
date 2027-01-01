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
        expect(home.start(false).screen == STOPPED);
        Session first = home.start(true);
        expect(first.screen == SET && first.count == 0);
        expect(first.adjust(-20,-30).reps == 1 && first.adjust(-20,-30).halves == 0);
        expect(first.adjust(100,1000).reps == 99 && first.adjust(100,1000).halves == 1000);
        Session rest = first.adjust(2,-1).log(5000);
        expect(rest.count == 1 && rest.totalReps == 12 && rest.halves == 24);
        expect(rest.log(5001) == rest && rest.adjust(1,1) == rest);
        expect(rest.remaining(5000) == 45 && rest.remaining(49999) == 1);
        expect(rest.tick(49999) == rest && rest.tick(50000).screen == SET);
        expect(rest.tick(100000).count == 1);
        for (Session s : new Session[]{home, first, rest}) {
            Session stopped = s.stop();
            expect(stopped.screen == STOPPED && stopped.remaining(100) == 0);
            expect(stopped.tick(50000).nextSet().log(1).start(true) == stopped);
            expect(stopped.count == 0 && stopped.totalReps == 0);
        }
        Session done = rest.nextSet().log(7000).nextSet().adjust(-2,0).log(9000);
        expect(done.screen == FINISHED && done.count == 3 && done.totalReps == 34);
        expect(done.log(1) == done && done.remaining(1) == 0);
        System.out.println(checks + " offline checks passed");
    }
}
