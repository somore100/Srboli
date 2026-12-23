package org.somore100.srboli;

import android.app.Activity;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.provider.MediaStore;
import android.provider.Settings;

import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

/** Hands a downloaded, already checked APK to Android's installer. The user still confirms. */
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

    /** Copies the file to Downloads (the installer can read it there). Returns its address. */
    public static String toDownloads(Activity activity, String path, String name) throws IOException {
        if (Build.VERSION.SDK_INT < 29) {
            throw new IOException("this Android version is too old for updating from inside");
        }
        ContentResolver resolver = activity.getContentResolver();
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
        values.put(MediaStore.MediaColumns.MIME_TYPE, APK);
        Uri uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
        if (uri == null) {
            throw new IOException("Downloads did not accept the file");
        }
        try (InputStream in = new FileInputStream(path);
             OutputStream out = resolver.openOutputStream(uri)) {
            byte[] block = new byte[1 << 16];
            for (int n = in.read(block); n > 0; n = in.read(block)) {
                out.write(block, 0, n);
            }
        } catch (IOException e) {
            resolver.delete(uri, null, null);
            throw e;
        }
        return uri.toString();
    }

    public static void install(Activity activity, String address) {
        Intent intent = new Intent(Intent.ACTION_VIEW);
        intent.setDataAndType(Uri.parse(address), APK);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        activity.startActivity(intent);
    }
}
