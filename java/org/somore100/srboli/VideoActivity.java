// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.app.Activity;
import android.graphics.drawable.ClipDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.media.MediaPlayer;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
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
 * or on, and a line saying where in the video this is. All of it shows and hides
 * together; "Frames" switches the frame tools off for good. The seek bar is drawn
 * in the app's accent colour ("accent" in the intent).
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
    private MediaController controls;
    private View top;                   // title, buttons and counter
    private final ArrayList<View> frameTools = new ArrayList<View>();
    private boolean frames = true;
    private final Handler clock = new Handler(Looper.getMainLooper());
    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            showWhere();
            if (controls != null) {
                // VideoView rebuilds the controller's views on every load: paint the new bar
                paint(controls, getIntent().getIntExtra("accent", 0));
            }
            if (controls != null && top != null) {      // they come and go together
                top.setVisibility(controls.isShowing() ? View.VISIBLE : View.GONE);
            }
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
        frames = getPreferences(MODE_PRIVATE).getBoolean("frames", true);
        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.VERTICAL);
        head.setPadding(0, 0, 0, dp(28));
        // dark at the top fading out: the words read on a bright picture too
        head.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[] {0xE6000000, 0x99000000, 0x00000000}));
        title = new TextView(this);
        title.setTextColor(0xFFFFFFFF);
        title.setShadowLayer(4f, 0f, 0f, 0xFF000000);
        title.setPadding(32, 48, 32, 16);
        title.setSingleLine(true);
        head.addView(title);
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
                controls.show(3000);
            }
        });
        if (Build.VERSION.SDK_INT >= 23) {
            extra.addView(speedButton);
        }
        if (Build.VERSION.SDK_INT >= 26) {
            final Button toggle = button(frames ? "Frames: on" : "Frames: off", null);
            toggle.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    frames = !frames;
                    toggle.setText(frames ? "Frames: on" : "Frames: off");
                    getPreferences(MODE_PRIVATE).edit().putBoolean("frames", frames).apply();
                    showFrameTools();
                    controls.show(3000);
                }
            });
            extra.addView(toggle);
            Button back = button("< frame", new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    step(-1);
                }
            });
            Button on = button("frame >", new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    step(1);
                }
            });
            frameTools.add(back);
            frameTools.add(on);
            extra.addView(back);
            extra.addView(on);
        }
        head.addView(extra, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT));
        ((LinearLayout.LayoutParams) extra.getLayoutParams()).gravity = Gravity.END;
        where = new TextView(this);
        where.setTextColor(0xFFFFFFFF);
        where.setTextSize(15f);
        where.setShadowLayer(6f, 0f, 0f, 0xFF000000);
        where.setPadding(32, 8, 32, 0);
        where.setGravity(Gravity.END);
        frameTools.add(where);
        head.addView(where);
        root.addView(head, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.TOP));
        top = head;
        showFrameTools();
        setContentView(root);

        controls = new MediaController(this);
        controls.setAnchorView(root);
        paint(controls, getIntent().getIntExtra("accent", 0));
        root.setOnClickListener(new View.OnClickListener() {     // the black around it
            @Override
            public void onClick(View v) {
                if (controls.isShowing()) {
                    controls.hide();
                } else {
                    controls.show(3000);
                }
            }
        });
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

    private void showFrameTools() {
        for (View v : frameTools) {
            v.setVisibility(frames ? View.VISIBLE : View.GONE);
        }
    }

    private int dp(int size) {
        return Math.round(size * getResources().getDisplayMetrics().density);
    }

    /** The seek bar drawn in the app's accent colour. A tint is not enough: some
     *  phones' own bar is a fixed orange picture. */
    private void paint(View view, int colour) {
        if (colour == 0) {
            return;
        }
        if (view instanceof SeekBar && view.getTag() != Boolean.TRUE) {
            SeekBar bar = (SeekBar) view;
            bar.setTag(Boolean.TRUE);       // done: this is called several times a second
            LayerDrawable track = new LayerDrawable(new android.graphics.drawable.Drawable[] {
                    line(0x66FFFFFF),
                    new ClipDrawable(line(0xAAFFFFFF), Gravity.START, ClipDrawable.HORIZONTAL),
                    new ClipDrawable(line(colour), Gravity.START, ClipDrawable.HORIZONTAL)});
            track.setId(0, android.R.id.background);
            track.setId(1, android.R.id.secondaryProgress);
            track.setId(2, android.R.id.progress);
            if (Build.VERSION.SDK_INT >= 23) {
                for (int i = 0; i < 3; i++) {
                    track.setLayerHeight(i, dp(5));
                    track.setLayerGravity(i, Gravity.CENTER_VERTICAL | Gravity.FILL_HORIZONTAL);
                }
            }
            int at = bar.getProgress();
            bar.setProgressDrawable(track);
            bar.setProgress(0);             // a new drawable only fills once the value moves
            bar.setProgress(at);
            GradientDrawable knob = new GradientDrawable();
            knob.setShape(GradientDrawable.OVAL);
            knob.setColor(colour);
            knob.setSize(dp(16), dp(16));
            bar.setThumb(knob);
        } else if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                paint(group.getChildAt(i), colour);
            }
        }
    }

    private GradientDrawable line(int colour) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(colour);
        d.setCornerRadius(dp(3));
        return d;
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
        controls.show(6000);            // stay while frames are being stepped through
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
