// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Bundle;
import android.widget.Toast;

/** See-through: it only asks Android's "start recording?" question and hands the answer to
 *  ScreenRecordService. Android asks it every time; no app can skip it. */
public class ScreenRecordActivity extends Activity {
    private static final int CAPTURE = 7;
    private static final int MICROPHONE = 8;
    private int sound;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        sound = getIntent().getIntExtra("sound", FloatingButton.SOUND_OFF);
        if (saved != null) return;                     // already asked
        // Android wants this permission for the phone's own sound as well as the microphone
        if (sound != FloatingButton.SOUND_OFF && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, MICROPHONE);
        } else {
            ask();
        }
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] names, int[] answers) {
        if (answers.length == 0 || answers[0] != PackageManager.PERMISSION_GRANTED) sound = FloatingButton.SOUND_OFF;
        if (sound == FloatingButton.SOUND_OFF) Toast.makeText(this, "Recording without sound", Toast.LENGTH_SHORT).show();
        ask();
    }

    private void ask() {
        MediaProjectionManager manager =
                (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        startActivityForResult(manager.createScreenCaptureIntent(), CAPTURE);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (request == CAPTURE && result == RESULT_OK && data != null) {
            Intent start = new Intent(this, ScreenRecordService.class)
                    .putExtra("code", result).putExtra("data", data).putExtra("sound", sound)
                    .putExtra("replay", getIntent().getIntExtra("replay", 0));
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(start);
            else startService(start);
        }
        finish();
    }
}
