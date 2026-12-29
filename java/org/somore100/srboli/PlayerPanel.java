// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

/**
 * The small player's panel. MiniPlayerActivity shows it over the app the sound
 * was opened from; with "stays on screen" (or from the floating button) it is a
 * window of its own that follows the user into any app.
 */
public class PlayerPanel {
    /** What the panel asks of whoever shows it. */
    public interface Host {
        void gone();                       // take the panel away
        void stay();                       // the user chose "stays on screen"
    }

    private static final String[] COLOUR_NAMES = {"cyan", "blue", "green", "purple", "orange", "pink", "yellow"};
    private static final int[] COLOURS = {0xFF22D3EE, 0xFF4C9EF2, 0xFF3FBF6F, 0xFF9B6CF0, 0xFFF28C26,
            0xFFF062A8, 0xFFFFC107};

    private static final Handler main = new Handler(Looper.getMainLooper());
    private static View floating;          // the window over other apps, or null

    private final Context c;
    private final Host host;
    private final boolean isFloating;
    public final LinearLayout view;
    private TextView titleView, timeView, volView, peek;
    private SeekBar seek, vol;
    private Button playBtn, loopBtn, openBtn;
    private boolean seeking = false;

    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            update();
            main.postDelayed(this, 250);
        }
    };

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PlayerService.PREFS, Context.MODE_PRIVATE);
    }

    public static boolean stays(Context c) {
        return prefs(c).getBoolean("stays", false);
    }

    private int dp(int v) {
        return (int) (v * c.getResources().getDisplayMetrics().density + 0.5f);
    }

    private static String fmt(int ms) {
        int s = Math.max(0, ms) / 1000;
        return String.format("%02d:%02d", s / 60, s % 60);
    }

    private static GradientDrawable box(int colour, float radius) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(colour);
        d.setCornerRadius(radius);
        return d;
    }

    private Button button(String text, View.OnClickListener l) {
        Button b = new Button(c);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setBackground(box(0xFF2E3140, dp(10)));
        b.setOnClickListener(l);
        return b;
    }

    private LinearLayout.LayoutParams half() {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, dp(48), 1f);
        p.setMargins(dp(3), dp(6), dp(3), dp(6));
        return p;
    }

    private LinearLayout row(View a, View b) {
        LinearLayout r = new LinearLayout(c);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.addView(a, half());
        r.addView(b, half());
        return r;
    }

    public PlayerPanel(Context context, Host h, boolean isFloating) {
        this.c = context;
        this.host = h;
        this.isFloating = isFloating;
        view = new LinearLayout(c);
        view.setOrientation(LinearLayout.VERTICAL);
        view.setPadding(dp(18), dp(12), dp(18), dp(12));
        view.setClickable(true);
        view.setBackground(box(0xFF1E2128, dp(24)));
        build();
        view.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
            @Override
            public void onViewAttachedToWindow(View v) {
                main.post(tick);
            }

            @Override
            public void onViewDetachedFromWindow(View v) {
                main.removeCallbacks(tick);
            }
        });
    }

    private void build() {
        // options grow upwards: they sit above the player
        final LinearLayout options = new LinearLayout(c);
        options.setOrientation(LinearLayout.VERTICAL);
        options.setVisibility(View.GONE);
        final Button stayBtn = button("", null);
        final Button colourBtn = button("", null);
        stayBtn.setText(stays(c) ? "Panel: stays on screen" : "Panel: hides when you tap away");
        colourBtn.setText("Colour: " + COLOUR_NAMES[colourIndex()]);
        stayBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                boolean on = !stays(c);
                if (on && !Settings.canDrawOverlays(c)) {
                    Toast.makeText(c, "First allow Srboli to display over other apps "
                            + "(Srboli, Floating Button)", Toast.LENGTH_LONG).show();
                    return;
                }
                prefs(c).edit().putBoolean("stays", on).apply();
                stayBtn.setText(on ? "Panel: stays on screen" : "Panel: hides when you tap away");
                if (on && !isFloating) host.stay();
            }
        });
        colourBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                int next = (colourIndex() + 1) % COLOURS.length;
                prefs(c).edit().putInt("colour", next).apply();
                colourBtn.setText("Colour: " + COLOUR_NAMES[next]);
                paint();
            }
        });
        options.addView(row(stayBtn, colourBtn));
        view.addView(options);

        LinearLayout head = new LinearLayout(c);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        titleView = new TextView(c);
        titleView.setTextColor(Color.WHITE);
        titleView.setTextSize(16);
        titleView.setSingleLine(true);
        titleView.setEllipsize(android.text.TextUtils.TruncateAt.END);
        head.addView(titleView, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        head.addView(button("Options", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                options.setVisibility(options.getVisibility() == View.GONE ? View.VISIBLE : View.GONE);
            }
        }), new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, dp(40)));
        view.addView(head);

        timeView = new TextView(c);
        timeView.setTextColor(0xFFA0A6B4);
        timeView.setTextSize(13);
        timeView.setText("Preparing...");
        view.addView(timeView);

        // the time under the finger, above the bar, while it is dragged
        FrameLayout above = new FrameLayout(c);
        peek = new TextView(c);
        peek.setTextColor(Color.WHITE);
        peek.setTextSize(13);
        peek.setGravity(Gravity.CENTER);
        peek.setBackground(box(0xE6000000, dp(8)));
        peek.setVisibility(View.INVISIBLE);
        above.addView(peek, new FrameLayout.LayoutParams(dp(58), dp(26)));
        view.addView(above, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(28)));

        seek = new SeekBar(c);
        seek.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar s, int p, boolean fromUser) {
                if (fromUser) showPeek(p);
            }

            @Override
            public void onStartTrackingTouch(SeekBar s) {
                seeking = true;
                showPeek(s.getProgress());
                peek.setVisibility(View.VISIBLE);
            }

            @Override
            public void onStopTrackingTouch(SeekBar s) {
                MediaPlayer p = PlayerService.player;
                if (p != null) {
                    p.seekTo(s.getProgress());
                }
                peek.setVisibility(View.INVISIBLE);
                seeking = false;
            }
        });
        view.addView(seek);

        playBtn = button("Pause", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                MediaPlayer p = PlayerService.player;
                if (p != null) {
                    // through the service, so the notification agrees
                    PlayerService.send(c, PlayerService.ACTION_TOGGLE, 0);
                } else if (PlayerService.lastSingle != null) {
                    play(PlayerService.lastSingle, PlayerService.title);
                }
            }
        });
        loopBtn = button("Loop: off", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                PlayerService.looping = !PlayerService.looping;
                MediaPlayer p = PlayerService.player;
                if (p != null) {
                    p.setLooping(PlayerService.looping);
                }
                loopBtn.setText(PlayerService.looping ? "Loop: on" : "Loop: off");
            }
        });
        view.addView(row(playBtn, loopBtn));

        LinearLayout vrow = new LinearLayout(c);
        vrow.setOrientation(LinearLayout.HORIZONTAL);
        vrow.setGravity(Gravity.CENTER_VERTICAL);
        TextView vl = new TextView(c);
        vl.setText("Volume");
        vl.setTextColor(0xFFA0A6B4);
        vl.setTextSize(12);
        vrow.addView(vl);
        vol = new SeekBar(c);
        vol.setMax(100);
        vol.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar s, int p, boolean fromUser) {
                float v = p / 100f;
                PlayerService.volume = v;
                volView.setText(p + "%");
                MediaPlayer mp = PlayerService.player;
                if (mp != null) {
                    mp.setVolume(v, v);
                }
                if (fromUser) {
                    prefs(c).edit().putFloat("volume", v).apply();
                }
            }

            @Override
            public void onStartTrackingTouch(SeekBar s) {
            }

            @Override
            public void onStopTrackingTouch(SeekBar s) {
            }
        });
        vrow.addView(vol, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        volView = new TextView(c);
        volView.setTextColor(Color.WHITE);
        volView.setTextSize(12);
        vrow.addView(volView);
        view.addView(vrow);
        int v = Math.round(prefs(c).getFloat("volume", 0.8f) * 100);
        vol.setProgress(v);
        volView.setText(v + "%");

        Button close = button("Stop and close", new View.OnClickListener() {
            @Override
            public void onClick(View x) {
                c.startService(new Intent(c, PlayerService.class).setAction(PlayerService.ACTION_STOP));
                host.gone();
            }
        });
        openBtn = button("Open in Srboli", new View.OnClickListener() {
            @Override
            public void onClick(View x) {
                openInSrboli();
            }
        });
        view.addView(row(close, openBtn));
        if (isFloating) {
            view.addView(button("Hide the panel (music goes on)", new View.OnClickListener() {
                @Override
                public void onClick(View x) {
                    host.gone();
                }
            }), new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(40)));
        }
        refreshTexts();
        paint();
    }

    public void refreshTexts() {
        titleView.setText(PlayerService.title);
        loopBtn.setText(PlayerService.looping ? "Loop: on" : "Loop: off");
    }

    private int colourIndex() {
        return Math.max(0, Math.min(prefs(c).getInt("colour", 0), COLOURS.length - 1));
    }

    private void paint() {
        int colour = COLOURS[colourIndex()];
        ColorStateList tint = ColorStateList.valueOf(colour);
        for (SeekBar s : new SeekBar[] {seek, vol}) {
            s.setProgressTintList(tint);
            s.setThumbTintList(tint);
        }
        openBtn.setBackground(box(colour, dp(10)));
        openBtn.setTextColor(0xFF10131A);
    }

    private void showPeek(int ms) {
        peek.setText(fmt(ms));
        int room = seek.getWidth() - seek.getPaddingLeft() - seek.getPaddingRight();
        float at = seek.getPaddingLeft() + room * (ms / (float) Math.max(1, seek.getMax()));
        peek.setTranslationX(Math.max(0, Math.min(at - dp(29), seek.getWidth() - dp(58))));
    }

    private void play(Uri u, String name) {
        Intent svc = new Intent(c, PlayerService.class).setAction(PlayerService.ACTION_PLAY);
        svc.setData(u);
        svc.putExtra("title", name);
        if (Build.VERSION.SDK_INT >= 26) {
            c.startForegroundService(svc);
        } else {
            c.startService(svc);
        }
    }

    /** Hand the sound to the full app (its own chooser), and stop playing here. */
    private void openInSrboli() {
        Uri uri = PlayerService.lastSingle;
        Intent i = c.getPackageManager().getLaunchIntentForPackage(c.getPackageName());
        if (uri != null) {
            i = new Intent(Intent.ACTION_VIEW);
            i.setClassName(c.getPackageName(), "org.kivy.android.PythonActivity");
            i.setDataAndType(uri, "audio/*");
            i.putExtra("srboli_from_overlay", true);
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        }
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        c.startActivity(i);
        if (uri != null) {
            c.startService(new Intent(c, PlayerService.class).setAction(PlayerService.ACTION_STOP));
        }
        host.gone();
    }

    private void update() {
        MediaPlayer p = PlayerService.player;
        if (p == null) {
            playBtn.setText("Play");
            return;
        }
        try {
            int dur = p.getDuration();
            seek.setMax(dur);
            if (!seeking) {
                seek.setProgress(p.getCurrentPosition());
            }
            titleView.setText(PlayerService.title);
            timeView.setText(fmt(p.getCurrentPosition()) + " / " + fmt(dur));
            playBtn.setText(p.isPlaying() ? "Pause" : "Play");
        } catch (Exception ignored) {
        }
    }

    // ---- over other apps ----------------------------------------------------
    /** Show the panel at the bottom of the screen, over whatever is there. */
    public static void showOverlay(Context context) {
        final Context app = context.getApplicationContext();
        main.post(new Runnable() {
            public void run() {
                if (floating != null || !Settings.canDrawOverlays(app)) return;
                final WindowManager w = (WindowManager) app.getSystemService(Context.WINDOW_SERVICE);
                PlayerPanel panel = new PlayerPanel(app, new Host() {
                    public void gone() {
                        hideOverlay(app);
                    }

                    public void stay() {
                    }
                }, true);
                int type = Build.VERSION.SDK_INT >= 26
                        ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                        : WindowManager.LayoutParams.TYPE_PHONE;
                // not focusable: taps beside the panel go to the app behind it
                WindowManager.LayoutParams p = new WindowManager.LayoutParams(
                        WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.WRAP_CONTENT,
                        type, WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT);
                p.gravity = Gravity.BOTTOM;
                floating = panel.view;
                w.addView(floating, p);
            }
        });
    }

    public static void hideOverlay(Context context) {
        final Context app = context.getApplicationContext();
        main.post(new Runnable() {
            public void run() {
                if (floating == null) return;
                ((WindowManager) app.getSystemService(Context.WINDOW_SERVICE)).removeView(floating);
                floating = null;
            }
        });
    }
}
