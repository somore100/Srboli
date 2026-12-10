package org.somore100.srboli;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.media.MediaMetadata;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;

/**
 * The media notification (shade / lock-screen controls) for the Music Player.
 * Python (core/android_media.py) calls start(), update() and stop(); button
 * presses and lock-screen controls come back through Listener.onAction() as
 * "play", "pause", "next", "prev", "stop" or "seek:<ms>". The music itself is
 * played by the Python side; this class only shows and reports controls.
 */
public class MediaBridge {
    public interface Listener {
        void onAction(String action);
    }

    private static final String CHANNEL = "srboli_music";
    private static final int NOTIFICATION_ID = 4712;
    private static final String PREFIX = "org.somore100.srboli.MEDIA_";
    private static final String[] NAMES = {"play", "pause", "next", "prev", "stop"};

    private static MediaSession session;
    private static Listener listener;
    private static BroadcastReceiver receiver;
    private static Context app;

    private static void send(String action) {
        Listener l = listener;
        if (l == null) {
            return;
        }
        try {
            l.onAction(action);
        } catch (Throwable ignored) {
        }
    }

    public static synchronized void start(Context ctx, Listener l) {
        listener = l;
        if (session != null) {
            return;
        }
        app = ctx.getApplicationContext();
        session = new MediaSession(app, "SrboliMusic");
        session.setCallback(new MediaSession.Callback() {
            @Override public void onPlay() { send("play"); }
            @Override public void onPause() { send("pause"); }
            @Override public void onSkipToNext() { send("next"); }
            @Override public void onSkipToPrevious() { send("prev"); }
            @Override public void onStop() { send("stop"); }
            @Override public void onSeekTo(long pos) { send("seek:" + pos); }
        }, new Handler(Looper.getMainLooper()));

        receiver = new BroadcastReceiver() {
            @Override
            public void onReceive(Context c, Intent intent) {
                String a = intent.getAction();
                if (a != null && a.startsWith(PREFIX)) {
                    send(a.substring(PREFIX.length()));
                }
            }
        };
        IntentFilter filter = new IntentFilter();
        for (String n : NAMES) {
            filter.addAction(PREFIX + n);
        }
        if (Build.VERSION.SDK_INT >= 33) {
            app.registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            app.registerReceiver(receiver, filter);
        }
    }

    private static Notification.Action action(String name, int icon, String label) {
        Intent i = new Intent(PREFIX + name).setPackage(app.getPackageName());
        int flags = PendingIntent.FLAG_UPDATE_CURRENT
                | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        PendingIntent pi = PendingIntent.getBroadcast(app, name.hashCode(), i, flags);
        return new Notification.Action.Builder(icon, label, pi).build();
    }

    public static synchronized void update(String title, boolean playing, long posMs, long durMs) {
        if (session == null) {
            return;
        }
        session.setMetadata(new MediaMetadata.Builder()
                .putString(MediaMetadata.METADATA_KEY_TITLE, title)
                .putString(MediaMetadata.METADATA_KEY_ARTIST, "Srboli Music")
                .putLong(MediaMetadata.METADATA_KEY_DURATION, durMs)
                .build());
        long actions = PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE
                | PlaybackState.ACTION_PLAY_PAUSE | PlaybackState.ACTION_SKIP_TO_NEXT
                | PlaybackState.ACTION_SKIP_TO_PREVIOUS | PlaybackState.ACTION_STOP
                | PlaybackState.ACTION_SEEK_TO;
        session.setPlaybackState(new PlaybackState.Builder()
                .setActions(actions)
                .setState(playing ? PlaybackState.STATE_PLAYING : PlaybackState.STATE_PAUSED,
                        posMs, playing ? 1f : 0f)
                .build());
        session.setActive(true);

        NotificationManager nm =
                (NotificationManager) app.getSystemService(Context.NOTIFICATION_SERVICE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            if (nm.getNotificationChannel(CHANNEL) == null) {
                nm.createNotificationChannel(new NotificationChannel(
                        CHANNEL, "Music controls", NotificationManager.IMPORTANCE_LOW));
            }
            b = new Notification.Builder(app, CHANNEL);
        } else {
            b = new Notification.Builder(app);
        }
        Intent open = app.getPackageManager().getLaunchIntentForPackage(app.getPackageName());
        int piFlags = PendingIntent.FLAG_UPDATE_CURRENT
                | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        if (open != null) {
            b.setContentIntent(PendingIntent.getActivity(app, 0, open, piFlags));
        }
        b.setContentTitle(title)
                .setContentText("Srboli Music")
                .setSmallIcon(app.getApplicationInfo().icon)
                .setOngoing(playing)
                .setShowWhen(false)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .addAction(action("prev", android.R.drawable.ic_media_previous, "Previous"))
                .addAction(playing
                        ? action("pause", android.R.drawable.ic_media_pause, "Pause")
                        : action("play", android.R.drawable.ic_media_play, "Play"))
                .addAction(action("next", android.R.drawable.ic_media_next, "Next"))
                .setStyle(new Notification.MediaStyle()
                        .setMediaSession(session.getSessionToken())
                        .setShowActionsInCompactView(0, 1, 2));
        nm.notify(NOTIFICATION_ID, b.build());
    }

    public static synchronized void stop() {
        if (app != null) {
            try {
                NotificationManager nm =
                        (NotificationManager) app.getSystemService(Context.NOTIFICATION_SERVICE);
                nm.cancel(NOTIFICATION_ID);
            } catch (Throwable ignored) {
            }
        }
        if (session != null) {
            try {
                session.setActive(false);
                session.release();
            } catch (Throwable ignored) {
            }
            session = null;
        }
        if (receiver != null && app != null) {
            try {
                app.unregisterReceiver(receiver);
            } catch (Throwable ignored) {
            }
            receiver = null;
        }
        listener = null;
    }
}
