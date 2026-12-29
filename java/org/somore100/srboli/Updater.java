// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.Settings;

import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Locale;

/** Downloads a new APK and hands it to Android's installer. The user still confirms. */
public class Updater {
    private static final String APK = "application/vnd.android.package-archive";

    /** False when the user has not yet let Srboli install apps (Android 8 and later). */
    public static boolean allowed(Activity activity) {
        return Build.VERSION.SDK_INT < 26
                || activity.getPackageManager().canRequestPackageInstalls();
    }

    public static void askPermission(Activity activity) {
        Intent intent = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + activity.getPackageName()));
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        activity.startActivity(intent);
    }

    /** Hands the download to Android's download manager, which carries on when Srboli is in
     * the background or closed, and shows its own notification. Returns the download's id. */
    public static long start(Activity activity, String url, String name) throws IOException {
        if (Build.VERSION.SDK_INT < 29) {
            throw new IOException("this Android version is too old for updating from inside");
        }
        DownloadManager.Request request = new DownloadManager.Request(Uri.parse(url));
        request.setTitle(name);
        request.setMimeType(APK);
        request.setNotificationVisibility(
                DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
        request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
        return manager(activity).enqueue(request);
    }

    /** "running 123 456", "waiting 123 456", "done", "failed 1001" or "gone". */
    public static String status(Activity activity, long id) {
        DownloadManager.Query query = new DownloadManager.Query().setFilterById(id);
        try (Cursor c = manager(activity).query(query)) {
            if (c == null || !c.moveToFirst()) {
                return "gone";
            }
            int state = c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS));
            if (state == DownloadManager.STATUS_SUCCESSFUL) {
                return "done";
            }
            if (state == DownloadManager.STATUS_FAILED) {
                return "failed " + c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON));
            }
            long done = c.getLong(c.getColumnIndexOrThrow(
                    DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR));
            long total = c.getLong(c.getColumnIndexOrThrow(
                    DownloadManager.COLUMN_TOTAL_SIZE_BYTES));
            return (state == DownloadManager.STATUS_PAUSED ? "waiting " : "running ")
                    + done + " " + total;
        }
    }

    /** The finished file's address, or "" when it was deleted. */
    public static String address(Activity activity, long id) {
        Uri uri = manager(activity).getUriForDownloadedFile(id);
        return uri == null ? "" : uri.toString();
    }

    /** The finished file's SHA-256, to hold against the one GitHub publishes. */
    public static String sha256(Activity activity, long id)
            throws IOException, NoSuchAlgorithmException {
        Uri uri = manager(activity).getUriForDownloadedFile(id);
        if (uri == null) {
            throw new IOException("the downloaded file is gone");
        }
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream in = activity.getContentResolver().openInputStream(uri)) {
            byte[] block = new byte[1 << 16];
            for (int n = in.read(block); n > 0; n = in.read(block)) {
                digest.update(block, 0, n);
            }
        }
        StringBuilder out = new StringBuilder();
        for (byte b : digest.digest()) {
            out.append(String.format(Locale.ROOT, "%02x", b & 0xff));
        }
        return out.toString();
    }

    /** Stops a download and deletes its file. */
    public static void remove(Activity activity, long id) {
        manager(activity).remove(id);
    }

    private static DownloadManager manager(Context context) {
        return (DownloadManager) context.getSystemService(Context.DOWNLOAD_SERVICE);
    }

    public static void install(Activity activity, String address) {
        Intent intent = new Intent(Intent.ACTION_VIEW);
        intent.setDataAndType(Uri.parse(address), APK);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        activity.startActivity(intent);
    }
}
