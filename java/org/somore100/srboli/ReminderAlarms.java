// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;
import java.util.Map;

/**
 * Reminders that ring with Srboli closed. The app hands over the next time of each
 * reminder (sync), Android wakes this receiver at that time, and it shows the
 * notification itself: no Python runs. It is also the one place a reminder's
 * notification is posted from, so the open app and the alarm never show it twice.
 */
public class ReminderAlarms extends BroadcastReceiver {
    private static final String PREFS = "srboli_reminders";
    private static final String CHANNEL = "srboli_reminders";
    private static final String RING = "org.somore100.srboli.REMINDER";

    /** Replace every alarm. json: [{"id", "title", "text", "at" (ms), "days" (Mon = 1, 0 = once)}] */
    public static synchronized void sync(Context c, String json) throws JSONException {
        JSONArray next = new JSONArray(json);
        AlarmManager alarms = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        for (JSONObject old : stored(c)) {
            alarms.cancel(ring(c, old.getString("id")));
        }
        prefs(c).edit().putString("list", next.toString()).apply();
        for (int i = 0; i < next.length(); i++) {
            arm(c, next.getJSONObject(i));
        }
    }

    /**
     * Show reminder id for its time `at`, unless that was done already.
     * False when notifications are switched off for Srboli.
     */
    public static synchronized boolean show(Context c, String id, long at, String title, String text) {
        SharedPreferences p = prefs(c);
        if (p.getLong("shown:" + id, -1) == at) {
            return true;
        }
        NotificationManager manager = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 24 && !manager.areNotificationsEnabled()) {
            return false;
        }
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            manager.createNotificationChannel(new NotificationChannel(
                    CHANNEL, "Reminders", NotificationManager.IMPORTANCE_HIGH));
            b = new Notification.Builder(c, CHANNEL);
        } else {
            b = new Notification.Builder(c)
                    .setPriority(Notification.PRIORITY_HIGH)
                    .setDefaults(Notification.DEFAULT_ALL);
        }
        b.setContentTitle(title)
                .setContentText(text)
                .setSmallIcon(c.getApplicationInfo().icon)
                .setAutoCancel(true);
        Intent open = c.getPackageManager().getLaunchIntentForPackage(c.getPackageName());
        if (open != null) {
            b.setContentIntent(PendingIntent.getActivity(c, 0, open, PendingIntent.FLAG_IMMUTABLE));
        }
        manager.notify(id, 1, b.build());
        p.edit().putLong("shown:" + id, at).apply();
        return true;
    }

    @Override
    public void onReceive(Context c, Intent intent) {
        synchronized (ReminderAlarms.class) {
            // a ring names its reminder; anything else (restart, update) sets all again
            Uri data = intent.getData();
            String rang = RING.equals(intent.getAction()) && data != null
                    ? data.getSchemeSpecificPart() : null;
            long now = System.currentTimeMillis();
            JSONArray keep = new JSONArray();
            try {
                for (JSONObject entry : stored(c)) {
                    String id = entry.getString("id");
                    long at = entry.getLong("at");
                    boolean mine = rang == null || rang.equals(id);
                    if (mine && at <= now + 1000) {             // due, or missed while off
                        show(c, id, at, entry.getString("title"), entry.getString("text"));
                        int days = entry.getInt("days") & 127;
                        if (days == 0) {
                            continue;
                        }
                        entry.put("at", after(at, days, now + 1000));
                    }
                    keep.put(entry);
                    if (mine) {
                        arm(c, entry);
                    }
                }
            } catch (JSONException e) {
                return;
            }
            prefs(c).edit().putString("list", keep.toString()).apply();
        }
    }

    /** The first time after `now` on one of `days`, at the same clock time as `at`. */
    static long after(long at, int days, long now) {
        Calendar day = Calendar.getInstance();
        day.setTimeInMillis(at);
        int step = 0;
        Calendar next;
        do {
            next = (Calendar) day.clone();
            next.add(Calendar.DAY_OF_MONTH, ++step);        // keeps the hour across a clock change
        } while (next.getTimeInMillis() <= now
                || (days & 1 << (next.get(Calendar.DAY_OF_WEEK) + 5) % 7) == 0);
        return next.getTimeInMillis();
    }

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    private static List<JSONObject> stored(Context c) {
        List<JSONObject> out = new ArrayList<JSONObject>();
        try {
            JSONArray list = new JSONArray(prefs(c).getString("list", "[]"));
            for (int i = 0; i < list.length(); i++) {
                out.add(list.getJSONObject(i));
            }
        } catch (JSONException ignored) {
        }
        return out;
    }

    private static PendingIntent ring(Context c, String id) {
        Intent i = new Intent(c, ReminderAlarms.class)
                .setAction(RING)
                .setData(Uri.fromParts("srboli-reminder", id, null));
        return PendingIntent.getBroadcast(c, 0, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static void arm(Context c, JSONObject entry) throws JSONException {
        AlarmManager alarms = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        PendingIntent ring = ring(c, entry.getString("id"));
        long at = entry.getLong("at");
        boolean exact = Build.VERSION.SDK_INT < 31 || alarms.canScheduleExactAlarms();
        if (exact) {
            alarms.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, ring);
        } else {                                            // a few minutes late at worst
            alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, ring);
        }
    }
}
