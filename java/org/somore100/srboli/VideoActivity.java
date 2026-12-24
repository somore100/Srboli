package org.somore100.srboli;

import android.app.Activity;
import android.content.res.ColorStateList;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.media.MediaPlayer;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.MediaController;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;
import android.widget.VideoView;

import java.io.File;
import java.util.ArrayList;
import java.util.Locale;

/**
 * Full-screen player for the Video Player tool: plays the given files one after
 * another, with the system's own controls (play / pause, seek, previous, next),
 * plus buttons for Back and the speed and, on Android 8 and later, one frame back
 * or on, and a line saying where in the video this is. The seek bar takes the
 * app's accent colour ("accent" in the intent).
 */
public class VideoActivity extends Activity {
    /** Which of the "paths" to start with; set by the caller. */
    public static int startIndex = 0;
    /** A "private" video (the vault's) was left by going elsewhere: the vault locks. */
    private static volatile boolean left;

    public static boolean takeLeft() {
        boolean was = left;
        left = false;
        return was;
    }

    private VideoView video;
    private TextView title;
    private ArrayList<String> paths;
    private int index = 0;
    private int resumeAt = 0;

    private static final float[] SPEEDS = {1f, 1.25f, 1.5f, 2f, 0.25f, 0.5f};
    private int speedAt = 0;
    private Button speedButton;
    private MediaPlayer player;
    private double stepAt = -1;        // where frame stepping has got to, in ms
    private double frameMs = 1000.0 / 30;
    private TextView where;
    private final Handler clock = new Handler(Looper.getMainLooper());
    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            showWhere();
            clock.postDelayed(this, 200);
        }
    };

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        paths = getIntent().getStringArrayListExtra("paths");
        if (paths == null || paths.isEmpty()) {
            finish();
            return;
        }
        index = state != null ? state.getInt("index", 0) : startIndex;
        resumeAt = state != null ? state.getInt("position", 0) : 0;

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(0xFF000000);
        video = new VideoView(this);
        root.addView(video, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT, Gravity.CENTER));
        title = new TextView(this);
        title.setTextColor(0xFFFFFFFF);
        title.setShadowLayer(4f, 0f, 0f, 0xFF000000);
        title.setPadding(32, 48, 32, 16);
        title.setSingleLine(true);
        root.addView(title);
        LinearLayout extra = new LinearLayout(this);
        extra.addView(button("Back", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                finish();
            }
        }));
        speedButton = button("1x", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                speedAt = (speedAt + 1) % SPEEDS.length;
                String text = String.valueOf(SPEEDS[speedAt]);
                speedButton.setText((text.endsWith(".0") ? text.substring(0, text.length() - 2)
                        : text) + "x");
                applySpeed();
            }
        });
        if (Build.VERSION.SDK_INT >= 23) {
            extra.addView(speedButton);
        }
        if (Build.VERSION.SDK_INT >= 26) {
            extra.addView(button("< frame", new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    step(-1);
                }
            }));
            extra.addView(button("frame >", new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    step(1);
                }
            }));
        }
        FrameLayout.LayoutParams corner = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.WRAP_CONTENT,
                FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.END);
        corner.setMargins(16, 110, 16, 0);              // under the title
        root.addView(extra, corner);
        where = new TextView(this);
        where.setTextColor(0xFFFFFFFF);
        where.setShadowLayer(4f, 0f, 0f, 0xFF000000);
        where.setPadding(32, 0, 32, 0);
        FrameLayout.LayoutParams under = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.WRAP_CONTENT,
                FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.END);
        under.setMargins(16, 260, 16, 0);               // under the buttons
        root.addView(where, under);
        setContentView(root);

        final MediaController controls = new MediaController(this);
        controls.setAnchorView(root);
        tint(controls, getIntent().getIntExtra("accent", 0));
        controls.setMediaPlayer(video);
        controls.setPrevNextListeners(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                go(1);
            }
        }, new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                go(-1);
            }
        });
        video.setMediaController(controls);
        video.setOnPreparedListener(new MediaPlayer.OnPreparedListener() {
            @Override
            public void onPrepared(MediaPlayer mp) {
                player = mp;
                if (resumeAt > 0) {
                    video.seekTo(resumeAt);
                    resumeAt = 0;
                }
                video.start();
                applySpeed();
                controls.show(3000);
            }
        });
        video.setOnCompletionListener(new MediaPlayer.OnCompletionListener() {
            @Override
            public void onCompletion(MediaPlayer mp) {
                if (index + 1 < paths.size()) {
                    go(1);
                } else {
                    finish();
                }
            }
        });
        video.setOnErrorListener(new MediaPlayer.OnErrorListener() {
            @Override
            public boolean onError(MediaPlayer mp, int what, int extra) {
                Toast.makeText(VideoActivity.this, "This video cannot be played here",
                        Toast.LENGTH_SHORT).show();
                if (index + 1 < paths.size()) {
                    go(1);
                } else {
                    finish();
                }
                return true;
            }
        });
        load();
    }

    /** The system's seek bar, in the app's accent colour instead of the phone's. */
    private void tint(MediaController controls, int colour) {
        int id = getResources().getIdentifier("mediacontroller_progress", "id", "android");
        View bar = id == 0 ? null : controls.findViewById(id);
        if (colour != 0 && bar instanceof SeekBar) {
            ((SeekBar) bar).setProgressTintList(ColorStateList.valueOf(colour));
            ((SeekBar) bar).setThumbTintList(ColorStateList.valueOf(colour));
        }
    }

    /** "0:04.10   frame 124 of 4500". The count comes from the file's frame rate. */
    private void showWhere() {
        if (player == null || video.getDuration() <= 0) {
            where.setText("");
            return;
        }
        boolean stepping = !video.isPlaying() && stepAt >= 0
                && Math.abs(video.getCurrentPosition() - stepAt) <= 1000;
        double ms = stepping ? stepAt : video.getCurrentPosition();
        long total = Math.max(1, Math.round(video.getDuration() / frameMs));
        long frame = Math.min(total, (long) Math.floor(ms / frameMs + 0.5) + 1);
        long hundredths = (long) (ms / 10);
        where.setText(String.format(Locale.ROOT, "%d:%02d.%02d   frame %d of %d",
                hundredths / 6000, hundredths / 100 % 60, hundredths % 100, frame, total));
    }

    private Button button(String text, View.OnClickListener action) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(0xFFFFFFFF);
        b.setBackgroundColor(0x66000000);
        b.setOnClickListener(action);
        return b;
    }

    private void applySpeed() {
        if (player == null || Build.VERSION.SDK_INT < 23) {
            return;
        }
        try {
            boolean was = video.isPlaying();
            player.setPlaybackParams(player.getPlaybackParams().setSpeed(SPEEDS[speedAt]));
            if (!was) {
                video.pause();              // setting a speed starts a paused player
            }
        } catch (Exception e) {
            Toast.makeText(this, "This video cannot change speed", Toast.LENGTH_SHORT).show();
        }
    }

    private void step(int by) {
        if (player == null || Build.VERSION.SDK_INT < 26) {
            return;
        }
        if (video.isPlaying() || stepAt < 0
                || Math.abs(video.getCurrentPosition() - stepAt) > 1000) {
            video.pause();
            stepAt = video.getCurrentPosition();
        }
        stepAt = Math.max(0, Math.min(stepAt + by * frameMs, Math.max(0, video.getDuration() - 1)));
        try {
            player.seekTo((long) Math.ceil(stepAt), MediaPlayer.SEEK_CLOSEST);
        } catch (Exception ignored) {
        }
    }

    /** How long one frame of this file lasts; 30 a second when it does not say. */
    private static double frameLength(String path) {
        MediaExtractor reader = new MediaExtractor();
        try {
            reader.setDataSource(path);
            for (int i = 0; i < reader.getTrackCount(); i++) {
                MediaFormat format = reader.getTrackFormat(i);
                String kind = format.getString(MediaFormat.KEY_MIME);
                if (kind != null && kind.startsWith("video/")
                        && format.containsKey(MediaFormat.KEY_FRAME_RATE)) {
                    int rate = format.getInteger(MediaFormat.KEY_FRAME_RATE);
                    if (rate > 0) {
                        return 1000.0 / rate;
                    }
                }
            }
        } catch (Exception ignored) {
        } finally {
            reader.release();
        }
        return 1000.0 / 30;
    }

    private void go(int by) {
        int next = index + by;
        if (next < 0 || next >= paths.size()) {
            return;
        }
        index = next;
        resumeAt = 0;
        load();
    }

    private void load() {
        index = Math.max(0, Math.min(index, paths.size() - 1));
        String path = paths.get(index);
        title.setText((index + 1) + " / " + paths.size() + "   " + new File(path).getName());
        player = null;
        stepAt = -1;
        frameMs = frameLength(path);
        video.setVideoPath(path);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (where != null) {
            clock.removeCallbacks(tick);
            clock.post(tick);
        }
    }

    @Override
    protected void onPause() {
        clock.removeCallbacks(tick);
        if (video != null) {
            resumeAt = video.getCurrentPosition();
            video.pause();
        }
        super.onPause();
    }

    @Override
    protected void onStop() {
        super.onStop();
        if (getIntent().getBooleanExtra("private", false) && !isFinishing()
                && !isChangingConfigurations()) {
            left = true;
            finish();
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putInt("index", index);
        out.putInt("position", resumeAt);
    }
}
