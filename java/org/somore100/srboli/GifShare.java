// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.media.MediaScannerConnection;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.widget.Toast;

/** Hands a picture in the gallery to another app: other apps may only read it through the
 *  gallery's own address, which the media scanner gives us. */
public class GifShare {
    public static void send(Context c, String path, final String mime, final boolean clipboard) {
        final Context app = c.getApplicationContext();
        MediaScannerConnection.scanFile(app, new String[] {path}, new String[] {mime},
                new MediaScannerConnection.OnScanCompletedListener() {
            public void onScanCompleted(String p, final Uri uri) {
                new Handler(Looper.getMainLooper()).post(new Runnable() {
                    public void run() { hand(app, uri, mime, clipboard); }
                });
            }
        });
    }

    private static void hand(Context c, Uri uri, String mime, boolean clipboard) {
        if (uri == null) {
            say(c, "The phone did not accept that picture");
            return;
        }
        if (clipboard) {
            ClipboardManager board = (ClipboardManager) c.getSystemService(Context.CLIPBOARD_SERVICE);
            board.setPrimaryClip(ClipData.newUri(c.getContentResolver(), "Sticker", uri));
            say(c, "Copied. If the chat will not paste it, use Share.");
        } else {
            Intent send = new Intent(Intent.ACTION_SEND).setType(mime)
                    .putExtra(Intent.EXTRA_STREAM, uri)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            send.setClipData(ClipData.newRawUri("Sticker", uri));
            c.startActivity(Intent.createChooser(send, "Send with")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION));
        }
    }

    private static void say(Context c, String words) {
        Toast.makeText(c, words, Toast.LENGTH_LONG).show();
    }
}
