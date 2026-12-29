// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.MediaRecorder;
import android.media.MediaScannerConnection;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.provider.MediaStore;
import android.util.DisplayMetrics;
import android.view.WindowManager;
import android.widget.Toast;

import java.io.File;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Records the screen into Movies/Srboli while showing a notification with a Stop button. */
public class ScreenRecordService extends Service {
    private static final String STOP = "org.somore100.srboli.STOP_RECORDING";
    private static final String CHANNEL = "srboli_record";
    private static volatile boolean recording;
    private static volatile String last = "";

    private MediaProjection projection;
    private VirtualDisplay display;
    private MediaRecorder recorder;
    private ParcelFileDescriptor file;
    private Uri uri;                     // Android 10 and up
    private String path = "";            // before that

    public static boolean recording() {
        return recording;
    }

    /** Where the last recording went, in words. */
    public static String last() {
        return last;
    }

    /** Asks Android's question, then records. */
    public static void start(Context c, boolean sound) {
        c.startActivity(new Intent(c, ScreenRecordActivity.class)
                .putExtra("sound", sound).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    public static void stop(Context c) {
        if (recording) c.startService(new Intent(c, ScreenRecordService.class).setAction(STOP));
    }

    @Override
    public IBinder onBind(Intent i) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        if (intent == null || STOP.equals(intent.getAction())) {
            finish();
            return START_NOT_STICKY;
        }
        if (recording) return START_NOT_STICKY;
        boolean sound = intent.getBooleanExtra("sound", false);
        try {
            // Android 14 wants the notification up, with its types, before the capture starts
            if (Build.VERSION.SDK_INT >= 29) {
                int types = ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION;
                if (sound && Build.VERSION.SDK_INT >= 30) types |= ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE;
                startForeground(73, notification(), types);
            } else {
                startForeground(73, notification());
            }
            begin(intent.getIntExtra("code", 0), (Intent) intent.getParcelableExtra("data"), sound);
            recording = true;
            FloatingButton.recordingChanged(this);
            say(FloatingButton.hiddenInRecording(this)
                    ? "Recording. Stop it from the notification."
                    : "Recording. Stop it from the SRB button or the notification.");
        } catch (Exception e) {
            say("Screen recording could not start: " + e.getMessage());
            release(false);
            stopSelf();
        }
        return START_NOT_STICKY;
    }

    private Notification notification() {
        NotificationManager all = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            all.createNotificationChannel(new NotificationChannel(CHANNEL, "Screen recording",
                    NotificationManager.IMPORTANCE_LOW));
            b = new Notification.Builder(this, CHANNEL);
        } else {
            b = new Notification.Builder(this);
        }
        PendingIntent stop = PendingIntent.getService(this, 0,
                new Intent(this, ScreenRecordService.class).setAction(STOP),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        return b.setSmallIcon(android.R.drawable.presence_video_online)
                .setContentTitle("Recording the screen")
                .setContentText("Tap Stop to finish")
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(
                        android.R.drawable.ic_media_pause, "Stop", stop).build())
                .build();
    }

    private void begin(int code, Intent data, boolean sound) throws Exception {
        MediaProjectionManager manager =
                (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        projection = manager.getMediaProjection(code, data);
        projection.registerCallback(new MediaProjection.Callback() {
            @Override
            public void onStop() {                 // stopped from Android's own chip
                finish();
            }
        }, new Handler(Looper.getMainLooper()));

        DisplayMetrics screen = new DisplayMetrics();
        ((WindowManager) getSystemService(WINDOW_SERVICE)).getDefaultDisplay().getRealMetrics(screen);
        String name = "Srboli " + new SimpleDateFormat("yyyy-MM-dd HH.mm.ss", Locale.US).format(new Date()) + ".mp4";
        open(name);
        Exception failed = null;
        for (int longest : new int[] {1920, 1280}) {       // some phones' encoders refuse big sizes
            float scale = Math.min(1f, (float) longest / Math.max(screen.widthPixels, screen.heightPixels));
            int width = Math.round(screen.widthPixels * scale) / 16 * 16;
            int height = Math.round(screen.heightPixels * scale) / 16 * 16;
            try {
                prepare(width, height, sound);
                display = projection.createVirtualDisplay("Srboli", width, height, screen.densityDpi,
                        DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, recorder.getSurface(), null, null);
                recorder.start();
                return;
            } catch (Exception e) {
                failed = e;
                if (display != null) break;                // only one capture per permission
                recorder.release();
                recorder = null;
            }
        }
        throw failed;
    }

    private void prepare(int width, int height, boolean sound) throws Exception {
        recorder = new MediaRecorder();
        if (sound) recorder.setAudioSource(MediaRecorder.AudioSource.MIC);
        recorder.setVideoSource(MediaRecorder.VideoSource.SURFACE);
        recorder.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
        recorder.setVideoEncoder(MediaRecorder.VideoEncoder.H264);
        recorder.setVideoSize(width, height);
        recorder.setVideoFrameRate(30);
        recorder.setVideoEncodingBitRate(8000000);
        if (sound) {
            recorder.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
            recorder.setAudioEncodingBitRate(128000);
            recorder.setAudioSamplingRate(44100);
        }
        if (file != null) recorder.setOutputFile(file.getFileDescriptor());
        else recorder.setOutputFile(path);
        recorder.prepare();
    }

    private void open(String name) throws Exception {
        if (Build.VERSION.SDK_INT >= 29) {
            ContentValues v = new ContentValues();
            v.put(MediaStore.Video.Media.DISPLAY_NAME, name);
            v.put(MediaStore.Video.Media.MIME_TYPE, "video/mp4");
            v.put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/Srboli");
            v.put(MediaStore.Video.Media.IS_PENDING, 1);
            uri = getContentResolver().insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, v);
            file = getContentResolver().openFileDescriptor(uri, "rw");
            last = "Movies/Srboli/" + name;
        } else {
            File folder = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES), "Srboli");
            folder.mkdirs();
            path = new File(folder, name).getAbsolutePath();
            last = path;
        }
    }

    private void finish() {
        if (recording) {
            recording = false;
            boolean good = true;
            try {
                recorder.stop();
            } catch (RuntimeException e) {             // nothing was recorded yet
                good = false;
            }
            release(good);
            say(good ? "Saved: " + last : "Nothing was recorded");
            FloatingButton.recordingChanged(this);
        }
        stopForeground(true);
        stopSelf();
    }

    /** Lets everything go; a recording that failed is deleted. */
    private void release(boolean keep) {
        if (display != null) display.release();
        if (recorder != null) recorder.release();
        MediaProjection p = projection;
        projection = null;
        if (p != null) p.stop();
        display = null;
        recorder = null;
        try {
            if (file != null) file.close();
        } catch (java.io.IOException e) {
            // already closed
        }
        file = null;
        if (uri != null) {
            if (keep) {
                ContentValues v = new ContentValues();
                v.put(MediaStore.Video.Media.IS_PENDING, 0);
                getContentResolver().update(uri, v, null, null);
            } else {
                getContentResolver().delete(uri, null, null);
                last = "";
            }
            uri = null;
        } else if (path.length() > 0) {
            if (keep) MediaScannerConnection.scanFile(this, new String[] {path}, null, null);
            else new File(path).delete();
            path = "";
        }
    }

    private void say(String words) {
        Toast.makeText(this, words, Toast.LENGTH_LONG).show();
    }

    @Override
    public void onDestroy() {
        if (recording) finish();
        super.onDestroy();
    }
}
