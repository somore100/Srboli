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
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.media.AudioAttributes;
import android.media.MediaMetadata;
import android.media.MediaPlayer;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.net.Uri;
import android.os.Build;
import android.os.IBinder;
import android.os.ParcelFileDescriptor;
import android.os.PowerManager;

import java.io.File;

/**
 * Plays sound in the background for both players:
 *  - the overlay mini player (one file opened with Srboli, ACTION_PLAY), and
 *  - the Music Player tool on Android (a playlist, ACTION_PLAY_QUEUE), which
 *    starts it through the static helpers playQueue() / send() from Python.
 * It shows a media notification (MediaSession + MediaStyle) with previous,
 * play / pause, next and stop, which also gives the lock-screen and quick
 * settings media controls. The queue, repeat mode and next track are handled
 * here, so playback keeps going while the app is in the background.
 * Python reads the static fields (queueIndex, paused, ended, player) to show
 * the state; MiniPlayerActivity uses them too.
 */
public class PlayerService extends Service {
    public static final String ACTION_PLAY = "org.somore100.srboli.PLAY";
    public static final String ACTION_STOP = "org.somore100.srboli.STOP";
    public static final String ACTION_PLAY_QUEUE = "org.somore100.srboli.PLAY_QUEUE";
    public static final String ACTION_TOGGLE = "org.somore100.srboli.TOGGLE";
    public static final String ACTION_NEXT = "org.somore100.srboli.NEXT";
    public static final String ACTION_PREV = "org.somore100.srboli.PREV";
    public static final String ACTION_SEEK = "org.somore100.srboli.SEEK";
    public static final String ACTION_VOLUME = "org.somore100.srboli.VOLUME";
    public static final String ACTION_SPEED = "org.somore100.srboli.SPEED";
    public static final String PREFS = "srboli_player";

    // the Music Player's playlist (null for a single file from the overlay player)
    public static String[] queue;
    public static volatile int queueIndex = 0;
    public static volatile String repeatMode = "all";   // all / one / off
    public static volatile boolean paused = false;
    public static volatile boolean ended = false;       // the playlist ran out (repeat off)
    public static volatile String lastError = "";

    public static MediaPlayer player;
    public static Uri current;
    public static Uri lastSingle;          // the last sound opened on its own
    public static String title = "";
    public static boolean looping = false;
    public static float volume = 0.8f;
    public static float speed = 1f;

    private static final String CHANNEL = "srboli_player";
    private static final int NOTIFICATION_ID = 4711;

    private MediaSession session;

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    // ---- called from Python (pyjnius) -------------------------------------------
    /** Play `paths` from `index` (the Music Player's list). */
    public static void playQueue(Context ctx, String[] paths, int index, String repeat, float vol) {
        queue = paths;
        queueIndex = index;
        repeatMode = repeat == null ? "all" : repeat;
        volume = vol;
        ended = false;
        Intent i = new Intent(ctx, PlayerService.class).setAction(ACTION_PLAY_QUEUE);
        if (Build.VERSION.SDK_INT >= 26) {
            ctx.startForegroundService(i);
        } else {
            ctx.startService(i);
        }
    }

    /** toggle / next / prev / stop / seek (value = ms) / volume (value = percent). */
    public static void send(Context ctx, String action, long value) {
        if (player == null && !ACTION_STOP.equals(action)) {
            return;                       // nothing playing: no service to talk to
        }
        Intent i = new Intent(ctx, PlayerService.class).setAction(action).putExtra("value", value);
        ctx.startService(i);
    }

    public static void setRepeat(String repeat) {
        repeatMode = repeat == null ? "all" : repeat;
        MediaPlayer p = player;
        if (p != null && queue != null) {
            try {
                p.setLooping("one".equals(repeatMode));
            } catch (Exception ignored) {
            }
        }
    }

    // ---- service ------------------------------------------------------------------
    @Override
    public void onCreate() {
        super.onCreate();
        try {
            session = new MediaSession(this, "SrboliPlayer");
            session.setCallback(new MediaSession.Callback() {
                @Override public void onPlay() { if (paused) toggle(); }
                @Override public void onPause() { if (!paused) toggle(); }
                @Override public void onSkipToNext() { advance(1, false); }
                @Override public void onSkipToPrevious() { advance(-1, false); }
                @Override public void onStop() { stopAll(); }
                @Override public void onSeekTo(long pos) { seek(pos); }
            });
            session.setActive(true);
        } catch (Exception e) {
            session = null;
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String a = intent == null ? null : intent.getAction();
        long value = intent == null ? 0 : intent.getLongExtra("value", 0);
        if (ACTION_STOP.equals(a)) {
            stopAll();
            return START_NOT_STICKY;
        }
        if (ACTION_PLAY.equals(a) && intent.getData() != null) {
            String t = intent.getStringExtra("title");
            title = (t == null) ? "" : t;
            queue = null;                                  // a single file
            speed = 1f;
            lastSingle = intent.getData();
            SharedPreferences sp = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            volume = sp.getFloat("volume", 0.8f);
            refresh();
            play(intent.getData());
            refresh();
        } else if (ACTION_PLAY_QUEUE.equals(a)) {
            refresh();                                     // foreground within 5 s
            playIndex();
        } else if (player == null) {
            stopSelf();
        } else if (ACTION_TOGGLE.equals(a)) {
            toggle();
        } else if (ACTION_NEXT.equals(a)) {
            advance(1, false);
        } else if (ACTION_PREV.equals(a)) {
            advance(-1, false);
        } else if (ACTION_SEEK.equals(a)) {
            seek(value);
        } else if (ACTION_SPEED.equals(a)) {
            speed = Math.max(0.5f, Math.min(2f, value / 100f));
            if (!paused) {
                applySpeed(player);                        // setting it on a paused one starts it
            }
            refresh();
        } else if (ACTION_VOLUME.equals(a)) {
            volume = Math.max(0f, Math.min(1f, value / 100f));
            try {
                player.setVolume(volume, volume);
            } catch (Exception ignored) {
            }
        }
        return START_NOT_STICKY;
    }

    private void playIndex() {
        String[] q = queue;
        if (q == null || q.length == 0) {
            stopAll();
            return;
        }
        queueIndex = Math.max(0, Math.min(queueIndex, q.length - 1));
        File f = new File(q[queueIndex]);
        title = f.getName();
        looping = "one".equals(repeatMode);
        play(Uri.fromFile(f));
        refresh();
    }

    /** Next / previous track; auto = the track ended by itself. */
    private void advance(int step, boolean auto) {
        String[] q = queue;
        if (q == null || q.length == 0) {
            if (auto) {
                rewind();
            } else if (player != null) {
                seek(0);
            }
            return;
        }
        int i = queueIndex + step;
        if (i >= q.length) {
            if (auto && "off".equals(repeatMode)) {
                finished();
                return;
            }
            i = 0;
        }
        if (i < 0) {
            i = q.length - 1;
        }
        queueIndex = i;
        playIndex();
    }

    private static void applySpeed(MediaPlayer p) {
        if (p == null || Build.VERSION.SDK_INT < 23) {
            return;
        }
        try {
            p.setPlaybackParams(p.getPlaybackParams().setSpeed(speed));
        } catch (Exception ignored) {                      // some formats refuse; play as is
        }
    }

    private void toggle() {
        MediaPlayer p = player;
        if (p == null) {
            return;
        }
        try {
            if (paused) {
                p.start();
                applySpeed(p);
                paused = false;
            } else {
                p.pause();
                paused = true;
            }
        } catch (Exception ignored) {
        }
        refresh();
    }

    private void seek(long ms) {
        MediaPlayer p = player;
        if (p == null) {
            return;
        }
        try {
            p.seekTo((int) Math.max(0, ms));
        } catch (Exception ignored) {
        }
        refresh();
    }

    /** A single sound ended: back to the start, paused, ready to be played again. */
    private void rewind() {
        try {
            player.seekTo(0);
            paused = true;
            refresh();
        } catch (Exception e) {
            finished();
        }
    }

    /** The playlist ran out (repeat off). */
    private void finished() {
        ended = true;
        stopAll();
    }

    private void stopAll() {
        PlayerPanel.hideOverlay(this);
        release();
        paused = false;
        if (session != null) {
            try {
                session.setActive(false);
            } catch (Exception ignored) {
            }
        }
        stopForeground(true);
        stopSelf();
    }

    private PendingIntent servicePi(String action, int code) {
        Intent i = new Intent(this, PlayerService.class).setAction(action);
        int f = PendingIntent.FLAG_UPDATE_CURRENT
                | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        return PendingIntent.getService(this, code, i, f);
    }

    /** Post (or update) the media notification and the session state. */
    private void refresh() {
        MediaPlayer p = player;
        boolean playing = p != null && !paused;
        long pos = 0;
        long dur = 0;
        if (p != null) {
            try {
                pos = p.getCurrentPosition();
                dur = p.getDuration();
            } catch (Exception ignored) {
            }
        }
        String name = title.length() > 0 ? title : "Srboli player";
        if (session != null) {
            try {
                session.setMetadata(new MediaMetadata.Builder()
                        .putString(MediaMetadata.METADATA_KEY_TITLE, name)
                        .putString(MediaMetadata.METADATA_KEY_ARTIST, "Srboli")
                        .putLong(MediaMetadata.METADATA_KEY_DURATION, Math.max(0, dur))
                        .build());
                session.setPlaybackState(new PlaybackState.Builder()
                        .setActions(PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE
                                | PlaybackState.ACTION_PLAY_PAUSE | PlaybackState.ACTION_STOP
                                | PlaybackState.ACTION_SKIP_TO_NEXT
                                | PlaybackState.ACTION_SKIP_TO_PREVIOUS
                                | PlaybackState.ACTION_SEEK_TO)
                        .setState(playing ? PlaybackState.STATE_PLAYING : PlaybackState.STATE_PAUSED,
                                pos, playing ? 1f : 0f)
                        .build());
                session.setActive(true);
            } catch (Exception ignored) {
            }
        }

        NotificationManager nm =
                (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            if (nm.getNotificationChannel(CHANNEL) == null) {
                nm.createNotificationChannel(new NotificationChannel(
                        CHANNEL, "Srboli player", NotificationManager.IMPORTANCE_LOW));
            }
            b = new Notification.Builder(this, CHANNEL);
        } else {
            b = new Notification.Builder(this);
        }
        int piFlags = PendingIntent.FLAG_UPDATE_CURRENT
                | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        Intent open;
        if (queue != null) {
            open = getPackageManager().getLaunchIntentForPackage(getPackageName());
        } else {
            open = new Intent(this, MiniPlayerActivity.class);
            open.setAction("org.somore100.srboli.SHOW");
            open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        }
        if (open != null) {
            b.setContentIntent(PendingIntent.getActivity(this, 0, open, piFlags));
        }
        b.setContentTitle(name)
                .setContentText(queue != null
                        ? "Srboli Music  -  " + (queueIndex + 1) + " / " + queue.length
                        : "Srboli player")
                .setSmallIcon(android.R.drawable.ic_media_play)
                .setOngoing(playing)
                .setShowWhen(false)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .addAction(new Notification.Action.Builder(android.R.drawable.ic_media_previous,
                        "Previous", servicePi(ACTION_PREV, 10)).build())
                .addAction(new Notification.Action.Builder(
                        playing ? android.R.drawable.ic_media_pause : android.R.drawable.ic_media_play,
                        playing ? "Pause" : "Play", servicePi(ACTION_TOGGLE, 11)).build())
                .addAction(new Notification.Action.Builder(android.R.drawable.ic_media_next,
                        "Next", servicePi(ACTION_NEXT, 12)).build())
                .addAction(new Notification.Action.Builder(
                        android.R.drawable.ic_menu_close_clear_cancel, "Stop",
                        servicePi(ACTION_STOP, 13)).build());
        Notification.MediaStyle style = new Notification.MediaStyle()
                .setShowActionsInCompactView(0, 1, 2);
        if (session != null) {
            style.setMediaSession(session.getSessionToken());
        }
        b.setStyle(style);
        Notification n = b.build();
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(NOTIFICATION_ID, n,
                        ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
            } else {
                startForeground(NOTIFICATION_ID, n);
            }
        } catch (Exception e) {
            try {
                nm.notify(NOTIFICATION_ID, n);
            } catch (Exception ignored) {
            }
        }
    }

    private void play(Uri uri) {
        release();
        MediaPlayer mp = new MediaPlayer();
        try {
            mp.setAudioAttributes(new AudioAttributes.Builder()
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                    .setUsage(AudioAttributes.USAGE_MEDIA).build());
            mp.setWakeMode(this, PowerManager.PARTIAL_WAKE_LOCK);
            if ("file".equals(uri.getScheme())) {
                mp.setDataSource(uri.getPath());
            } else {
                ParcelFileDescriptor pfd = getContentResolver().openFileDescriptor(uri, "r");
                mp.setDataSource(pfd.getFileDescriptor());
                pfd.close();
            }
            mp.setLooping(looping);
            mp.setVolume(volume, volume);
            mp.setOnCompletionListener(new MediaPlayer.OnCompletionListener() {
                @Override
                public void onCompletion(MediaPlayer m) {
                    if (m == player) {
                        advance(1, true);
                    }
                }
            });
            mp.prepare();
            mp.start();
            applySpeed(mp);
            player = mp;
            current = uri;
            paused = false;
            lastError = "";
        } catch (Exception e) {
            try {
                mp.release();
            } catch (Exception ignored) {
            }
            player = null;
            current = null;
            lastError = "Could not play " + title + ": " + e;
            stopAll();
        }
    }

    public static void release() {
        if (player != null) {
            try {
                player.stop();
            } catch (Exception ignored) {
            }
            try {
                player.release();
            } catch (Exception ignored) {
            }
            player = null;
            current = null;
        }
    }

    @Override
    public void onDestroy() {
        release();
        if (session != null) {
            try {
                session.release();
            } catch (Exception ignored) {
            }
            session = null;
        }
        super.onDestroy();
    }
}
