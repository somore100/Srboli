// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.content.Context;
import android.net.Uri;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

/**
 * Copies what another app shared with Srboli into its cache, on a thread of its own:
 * done on the screen's thread, a long video froze the app. Python polls state()
 * (core/android_intent.py).
 */
public class SharedCopy {
    private static volatile String state = "";      // "copying", "done", "stopped" or why not
    private static volatile long copied;
    private static volatile int ticket;             // a newer copy or stop() ends the old one

    public static void start(final Context c, final Uri uri, final String dest, final long max) {
        final int mine = ++ticket;
        copied = 0;
        state = "copying";
        new Thread(new Runnable() {
            public void run() {
                String result = copy(c, uri, new File(dest), max, mine);
                if (mine == ticket) {
                    state = result;
                }
            }
        }).start();
    }

    private static String copy(Context c, Uri uri, File dest, long max, int mine) {
        String why = null;
        try (InputStream in = c.getContentResolver().openInputStream(uri);
             OutputStream out = new FileOutputStream(dest)) {
            byte[] block = new byte[1 << 16];
            long total = 0;
            int n;
            while (why == null && (n = in.read(block)) >= 0) {
                total += n;
                if (mine != ticket) {
                    why = "stopped";
                } else if (total > max) {
                    why = "That file is too big to open this way.";
                } else {
                    out.write(block, 0, n);
                    copied = total;
                }
            }
        } catch (Exception e) {
            why = e.getMessage() != null ? e.getMessage() : "The file could not be read.";
        }
        if (why == null) {
            return "done";
        }
        dest.delete();
        return why;
    }

    public static void stop() {
        ticket++;
        state = "stopped";
    }

    public static String state() {
        return state;
    }

    public static long copied() {
        return copied;
    }
}
