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
import java.io.RandomAccessFile;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Records the screen into Movies/Srboli while showing a notification with a Stop button.
 *  In replay mode (ScreenReplay) nothing is saved until the user asks for the last seconds. */
public class ScreenRecordService extends Service {
    private static final String STOP = "org.somore100.srboli.STOP_RECORDING";
    private static final String CHANNEL = "srboli_record";
    private static final String SAVE = "org.somore100.srboli.SAVE_REPLAY";
    private static volatile boolean recording;
    private static volatile boolean replaying;
    private static volatile String last = "";

    private MediaProjection projection;
    private VirtualDisplay display;
    private MediaRecorder recorder;
    private ParcelFileDescriptor file;
    private ScreenReplay replay;
    private int keep;                    // seconds of replay; 0 for an ordinary recording
    private Uri uri;                     // Android 10 and up
    private String path = "";            // before that

    public static boolean recording() {
        return recording;
    }

    /** Where the last recording went, in words. */
    public static String last() {
        return last;
    }

    public static boolean replaying() {
        return replaying;
    }

    /** Asks Android's question, then records. */
    public static void start(Context c, int sound) {
        ask(c, sound, 0);
    }

    /** Asks Android's question, then keeps the last `seconds` of the screen ready. */
    public static void startReplay(Context c, int sound, int seconds) {
        if (Build.VERSION.SDK_INT < 26) {
            Toast.makeText(c, "Replay needs Android 8 or newer", Toast.LENGTH_LONG).show();
            return;
        }
        ask(c, sound, seconds);
    }

    private static void ask(Context c, int sound, int replay) {
        if (recording || replaying) {
            Toast.makeText(c, "Stop the " + (recording ? "recording" : "replay") + " first",
                    Toast.LENGTH_SHORT).show();
            return;
        }
        c.startActivity(new Intent(c, ScreenRecordActivity.class).putExtra("sound", sound)
                .putExtra("replay", replay).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    /** Save the last `seconds` of the running replay. */
    public static void save(Context c, int seconds) {
        if (replaying) c.startService(new Intent(c, ScreenRecordService.class)
                .setAction(SAVE).putExtra("seconds", seconds));
    }

    public static void stop(Context c) {
        if (recording || replaying) {
            c.startService(new Intent(c, ScreenRecordService.class).setAction(STOP));
        }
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
        if (SAVE.equals(intent.getAction())) {
            saveClip(intent.getIntExtra("seconds", keep));
            return START_NOT_STICKY;
        }
        if (recording || replaying) return START_NOT_STICKY;
        keep = intent.getIntExtra("replay", 0);
        int sound = intent.getIntExtra("sound", FloatingButton.SOUND_OFF);
        try {
            // Android 14 wants the notification up, with its types, before the capture starts
            if (Build.VERSION.SDK_INT >= 29) {
                int types = ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION;
                if ((sound == FloatingButton.SOUND_MIC || sound == FloatingButton.SOUND_BOTH)
                        && Build.VERSION.SDK_INT >= 30) types |= ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE;
                startForeground(73, notification(), types);
            } else {
                startForeground(73, notification());
            }
            begin(intent.getIntExtra("code", 0), (Intent) intent.getParcelableExtra("data"), sound);
            if (keep > 0) replaying = true;
            else recording = true;
            FloatingButton.recordingChanged(this);
            say(keep > 0 ? "Replay is on. Save a clip from the notification or the SRB button."
                    : FloatingButton.hiddenInRecording(this)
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
        if (keep > 0) {
            return b.setSmallIcon(android.R.drawable.presence_video_online)
                    .setContentTitle("Replay is on")
                    .setContentText("Keeping the last " + length(keep) + " of the screen")
                    .setOngoing(true)
                    .addAction(action("Last 30 s", saveIntent(1, 30)))
                    .addAction(action("Save " + length(keep), saveIntent(2, keep)))
                    .addAction(action("Stop", stop))
                    .build();
        }
        return b.setSmallIcon(android.R.drawable.presence_video_online)
                .setContentTitle("Recording the screen")
                .setContentText("Tap Stop to finish")
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(
                        android.R.drawable.ic_media_pause, "Stop", stop).build())
                .build();
    }

    public static String length(int seconds) {
        return seconds < 60 ? seconds + " s" : seconds / 60 + " min";
    }

    private Notification.Action action(String text, PendingIntent what) {
        return new Notification.Action.Builder(android.R.drawable.ic_menu_save, text, what).build();
    }

    private PendingIntent saveIntent(int request, int seconds) {
        return PendingIntent.getService(this, request,
                new Intent(this, ScreenRecordService.class).setAction(SAVE).putExtra("seconds", seconds),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private void saveClip(final int seconds) {
        final ScreenReplay from = replay;
        if (from == null) {
            stopSelf();
            return;
        }
        final Handler main = new Handler(Looper.getMainLooper());
        new Thread() {
            public void run() {
                String words = write(from, seconds);
                final String told = words;
                main.post(new Runnable() { public void run() { say(told); } });
            }
        }.start();
    }

    /** Makes the clip's file and fills it; returns what to tell the user. */
    private String write(ScreenReplay from, int seconds) {
        String name = "Srboli replay " + new SimpleDateFormat("yyyy-MM-dd HH.mm.ss", Locale.US)
                .format(new Date()) + ".mp4";
        Uri made = null;
        File plain = null;
        boolean good = false;
        String words = "There is nothing to save yet";
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                made = insert(name);
                try (ParcelFileDescriptor to = getContentResolver().openFileDescriptor(made, "rw")) {
                    good = from.save(to.getFileDescriptor(), seconds);
                }
            } else {
                plain = new File(movies(), name);
                try (RandomAccessFile to = new RandomAccessFile(plain, "rw")) {
                    good = from.save(to.getFD(), seconds);
                }
            }
            if (good) {
                last = "Movies/Srboli/" + name;
                words = "Saved: " + last;
            }
        } catch (Exception e) {
            words = "The clip could not be saved: " + e.getMessage();
        }
        if (made != null) {
            if (good) publish(made);
            else getContentResolver().delete(made, null, null);
        } else if (plain != null) {
            if (good) MediaScannerConnection.scanFile(this, new String[] {plain.getPath()}, null, null);
            else plain.delete();
        }
        return words;
    }

    private Uri insert(String name) {
        ContentValues v = new ContentValues();
        v.put(MediaStore.Video.Media.DISPLAY_NAME, name);
        v.put(MediaStore.Video.Media.MIME_TYPE, "video/mp4");
        v.put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/Srboli");
        v.put(MediaStore.Video.Media.IS_PENDING, 1);
        return getContentResolver().insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, v);
    }

    private void publish(Uri made) {
        ContentValues v = new ContentValues();
        v.put(MediaStore.Video.Media.IS_PENDING, 0);
        getContentResolver().update(made, v, null, null);
    }

    private static File movies() {
        File folder = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES), "Srboli");
        folder.mkdirs();
        return folder;
    }

    private void begin(int code, Intent data, int sound) throws Exception {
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
        if (keep > 0) {
            replay = new ScreenReplay(new File(getCacheDir(), "replay"), keep);
            replay.start(projection, screen.widthPixels, screen.heightPixels, screen.densityDpi, sound);
            return;
        }
        String name = "Srboli " + new SimpleDateFormat("yyyy-MM-dd HH.mm.ss", Locale.US).format(new Date()) + ".mp4";
        open(name);
        if (sound == FloatingButton.SOUND_DEVICE || sound == FloatingButton.SOUND_BOTH) {
            replay = new ScreenReplay(file.getFileDescriptor());     // Android 10 and up only
            replay.start(projection, screen.widthPixels, screen.heightPixels, screen.densityDpi, sound);
            return;
        }
        Exception failed = null;
        for (int longest : new int[] {1920, 1280}) {       // some phones' encoders refuse big sizes
            float scale = Math.min(1f, (float) longest / Math.max(screen.widthPixels, screen.heightPixels));
            int width = Math.round(screen.widthPixels * scale) / 16 * 16;
            int height = Math.round(screen.heightPixels * scale) / 16 * 16;
            try {
                prepare(width, height, sound == FloatingButton.SOUND_MIC);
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
            uri = insert(name);
            file = getContentResolver().openFileDescriptor(uri, "rw");
            last = "Movies/Srboli/" + name;
        } else {
            path = new File(movies(), name).getAbsolutePath();
            last = path;
        }
    }

    private void finish() {
        if (recording) {
            recording = false;
            boolean good = true;
            if (replay != null) {                      // recorded with the phone's own sound
                good = replay.stop();
                replay = null;
            } else {
                try {
                    recorder.stop();
                } catch (RuntimeException e) {         // nothing was recorded yet
                    good = false;
                }
            }
            release(good);
            say(good ? "Saved: " + last : "Nothing was recorded");
            FloatingButton.recordingChanged(this);
        }
        if (replaying) {
            replaying = false;
            release(false);
            say("Replay is off");
            FloatingButton.recordingChanged(this);
        }
        stopForeground(true);
        stopSelf();
    }

    /** Lets everything go; a recording that failed is deleted. */
    private void release(boolean good) {
        if (replay != null) replay.stop();
        replay = null;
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
            if (good) {
                publish(uri);
            } else {
                getContentResolver().delete(uri, null, null);
                last = "";
            }
            uri = null;
        } else if (path.length() > 0) {
            if (good) MediaScannerConnection.scanFile(this, new String[] {path}, null, null);
            else new File(path).delete();
            path = "";
        }
    }

    private void say(String words) {
        Toast.makeText(this, words, Toast.LENGTH_LONG).show();
    }

    @Override
    public void onDestroy() {
        if (recording || replaying) finish();
        super.onDestroy();
    }
}
