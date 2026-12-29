// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.app.Activity;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;

/**
 * The small player that pops up over whatever app the user was in when they
 * chose "Open with Srboli" on a sound. It is a translucent activity: the
 * other app stays visible behind it, and Srboli's main window is not started.
 * Tap outside the panel (or Back) to minimise: the sound keeps playing in
 * PlayerService. With "stays on screen" the panel becomes a window of its own.
 */
public class MiniPlayerActivity extends Activity {
    private PlayerPanel panel;

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }

    private String displayName(Uri u) {
        try {
            Cursor c = getContentResolver().query(u, null, null, null, null);
            if (c != null) {
                try {
                    int i = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                    if (i >= 0 && c.moveToFirst()) {
                        return c.getString(i);
                    }
                } finally {
                    c.close();
                }
            }
        } catch (Exception ignored) {
        }
        String last = u.getLastPathSegment();
        return last == null ? "Sound" : last;
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        handle(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handle(intent);
    }

    /** A new sound: ask the service to play it. A re-open (notification) just shows the panel. */
    private void handle(Intent in) {
        Uri u = in.getData();
        if (u != null && (PlayerService.player == null || !u.equals(PlayerService.current))) {
            String name = displayName(u);
            PlayerService.title = name;
            Intent svc = new Intent(this, PlayerService.class);
            svc.setAction(PlayerService.ACTION_PLAY);
            svc.setData(u);
            svc.putExtra("title", name);
            // the service keeps the right to read it after this window is gone
            svc.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            if (Build.VERSION.SDK_INT >= 26) {
                startForegroundService(svc);
            } else {
                startService(svc);
            }
        }
        if (PlayerPanel.stays(this) && Settings.canDrawOverlays(this)) {
            PlayerPanel.showOverlay(this);
            finish();
            return;
        }
        if (panel == null) {
            buildUi();
        }
        panel.refreshTexts();
    }

    private void buildUi() {
        FrameLayout root = new FrameLayout(this);
        root.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                finish();                      // tap outside = minimise
            }
        });
        panel = new PlayerPanel(this, new PlayerPanel.Host() {
            public void gone() {
                finish();
            }

            public void stay() {
                PlayerPanel.showOverlay(MiniPlayerActivity.this);
                finish();
            }
        }, false);
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM);
        lp.setMargins(dp(10), dp(10), dp(10), dp(14));
        root.addView(panel.view, lp);
        setContentView(root);
    }
}
