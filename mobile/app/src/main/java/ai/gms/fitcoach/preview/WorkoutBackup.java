package ai.gms.fitcoach.preview;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.zip.CRC32;

/** Offline demo history only. No preferences dump, arbitrary keys, draft or personal profile. */
public final class WorkoutBackup {
    private WorkoutBackup() {}

    public static final int LIMIT = 4096;
    private static final int MAX_BYTES = 512 * 1024;
    private static final String HEADER = "FitCoachAI/1 preview demo1 sets=3 half-kg utc-ms\n";

    // Accidental damage detection only. The archive is not encrypted or authenticated.
    private static String checksum(String text) {
        CRC32 crc = new CRC32();
        crc.update(text.getBytes(StandardCharsets.US_ASCII));
        return Long.toHexString(crc.getValue());
    }

    public static byte[] export(History history) {
        require(history.transferable() && !history.rows.isEmpty() && history.rows.size() <= LIMIT);
        StringBuilder body = new StringBuilder(HEADER).append(history.rows.size()).append('\n');
        for (History.Workout row : history.rows)
            body.append(row.uid).append('|').append(row.data).append('\n');
        String crc = checksum(body.toString());
        return body.append(crc).append('\n').toString().getBytes(StandardCharsets.US_ASCII);
    }

    public static byte[] read(InputStream in) throws IOException {
        ByteArrayOutputStream data = new ByteArrayOutputStream();
        byte[] block = new byte[8192];
        int n;
        while ((n = in.read(block)) != -1) {
            if (n == 0 || data.size() + n > MAX_BYTES) throw new IOException("Invalid file size");
            data.write(block, 0, n);
        }
        return data.toByteArray();
    }

    private static void require(boolean ok) {
        if (!ok) throw new IllegalArgumentException("Invalid or incompatible workout data");
    }

    private static List<History.Workout> parse(byte[] bytes) {
        require(bytes.length <= MAX_BYTES);
        String text = new String(bytes, StandardCharsets.US_ASCII);
        require(text.startsWith(HEADER) && text.endsWith("\n"));
        // Bound the number of records before allocating any arrays from external content.
        int first = text.indexOf('\n', HEADER.length());
        require(first > HEADER.length() && first <= HEADER.length() + 4);
        int size = Integer.parseInt(text.substring(HEADER.length(), first));
        require(size > 0 && size <= LIMIT && text.startsWith(size + "\n", HEADER.length()));
        List<History.Workout> rows = new ArrayList<>(size);
        Set<UUID> ids = new HashSet<>();
        int start = first + 1;
        for (int i = 0; i < size; i++) {
            int end = text.indexOf('\n', start);
            require(end > start && end - start <= 96);
            History.Workout row = new History.Workout(i + 1L, text.substring(start, end));
            require(row.uid != null && ids.add(row.uid));
            rows.add(row);
            start = end + 1;
        }
        require(text.substring(start).equals(checksum(text.substring(0, start)) + "\n"));
        return rows;
    }

    public static Preview inspect(History local, byte[] file) {
        require(local.transferable());
        return new Preview(local, file);
    }

    public static final class Conflict {
        public final History.Workout local, incoming;
        private Conflict(History.Workout local, History.Workout incoming) {
            this.local = local;
            this.incoming = incoming;
        }
    }

    public static final class Preview {
        public final List<History.Workout> fresh;
        public final List<Conflict> conflicts;
        public final int duplicates;
        private final byte[] snapshot;
        private final byte[] baseline;

        private Preview(History local, byte[] bytes) {
            require(bytes.length <= MAX_BYTES);
            snapshot = bytes.clone();
            List<History.Workout> incoming = parse(snapshot);
            baseline = local.rows.isEmpty() ? new byte[0] : export(local);
            Map<UUID, History.Workout> byId = new HashMap<>();
            for (History.Workout row : local.rows) byId.put(row.uid, row);
            List<History.Workout> add = new ArrayList<>();
            List<Conflict> skipped = new ArrayList<>();
            int repeat = 0;
            for (History.Workout row : incoming) {
                History.Workout previous = byId.get(row.uid);
                if (previous == null) add.add(row);
                else if (previous.data.equals(row.data)) repeat++;
                else skipped.add(new Conflict(previous, row));
            }
            fresh = Collections.unmodifiableList(add);
            duplicates = repeat;
            conflicts = Collections.unmodifiableList(skipped);
        }

        public boolean fits(History local, int count) {
            return count > 0 && count <= LIMIT - local.rows.size() && count <= Long.MAX_VALUE - local.nextId;
        }

        /** Recheck both sides after consent. Only generate new local keys, in oldest-first order. */
        public History.Change plan(History current, byte[] reread, Set<UUID> selected) {
            require(current.transferable() && Arrays.equals(snapshot, reread));
            require(Arrays.equals(baseline, current.rows.isEmpty() ? new byte[0] : export(current)));
            require(fits(current, selected.size()));
            long next = current.nextId;
            Map<String, String> additions = new HashMap<>();
            for (int i = fresh.size() - 1; i >= 0; i--) {
                History.Workout row = fresh.get(i);
                if (selected.contains(row.uid))
                    additions.put(History.PREFIX + next++, row.uid + "|" + row.data);
            }
            require(additions.size() == selected.size());
            return new History.Change(additions);
        }
    }
}
