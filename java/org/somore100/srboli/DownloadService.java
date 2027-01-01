// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/**
 * Keeps Srboli alive while a video downloads: the download itself runs in Python, this
 * only shows the notification and holds the processor and Wi-Fi awake.
 */
public class DownloadService extends Service {
    private static final String CHANNEL = "srboli_downloads";
    private static final int NOTIFICATION_ID = 4711;
    private static final long LONGEST = 6L * 60 * 60 * 1000;

    private PowerManager.WakeLock wake;
    private WifiManager.WifiLock wifi;

    public static void start(Context ctx) {
        Intent i = new Intent(ctx, DownloadService.class);
        if (Build.VERSION.SDK_INT >= 26) {
            ctx.startForegroundService(i);
        } else {
            ctx.startService(i);
        }
    }

    public static void stop(Context ctx) {
        ctx.stopService(new Intent(ctx, DownloadService.class));
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        show();
        try {
            if (wake == null) {
                PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
                wake = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "srboli:download");
                wake.setReferenceCounted(false);
                wake.acquire(LONGEST);
                WifiManager wm = (WifiManager) getApplicationContext()
                        .getSystemService(WIFI_SERVICE);
                wifi = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "srboli:download");
                wifi.setReferenceCounted(false);
                wifi.acquire();
            }
        } catch (Exception ignored) {
        }
        return START_NOT_STICKY;
    }

    private void show() {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(new NotificationChannel(
                    CHANNEL, "Downloads", NotificationManager.IMPORTANCE_LOW));
            b = new Notification.Builder(this, CHANNEL);
        } else {
            b = new Notification.Builder(this);
        }
        b.setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle("Srboli")
                .setContentText("Downloading")
                .setOngoing(true);
        Intent open = getPackageManager().getLaunchIntentForPackage(getPackageName());
        if (open != null) {
            b.setContentIntent(PendingIntent.getActivity(this, 0, open,
                    PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        }
        Notification n = b.build();
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(NOTIFICATION_ID, n,
                        ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
            } else {
                startForeground(NOTIFICATION_ID, n);
            }
        } catch (Exception e) {
            stopSelf();
        }
    }

    // Android 15 limits how long this kind of service may run each day.
    public void onTimeout(int startId, int type) {
        stopSelf();
    }

    @Override
    public void onDestroy() {
        try {
            if (wake != null && wake.isHeld()) {
                wake.release();
            }
            if (wifi != null && wifi.isHeld()) {
                wifi.release();
            }
        } catch (Exception ignored) {
        }
        super.onDestroy();
    }
}
