package org.somore100.srboli;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * The floating button over other apps: tap it to get back to Srboli, hold it to
 * change how it looks, drag it onto the X to close it.
 *
 * It only needs "Display over other apps". Tapping and swiping for the user
 * would need an accessibility service, which makes Android block the whole APK
 * when it is installed from a file, so this app does not have one.
 */
public class FloatingButton {
    private static final Handler main = new Handler(Looper.getMainLooper());
    private static WindowManager windows;
    private static volatile TextView bubble;
    private static LinearLayout panel;
    private static TextView target;           // the X shown while dragging

    private static final int[] SIZES = {40, 52, 68};
    private static final String[] SIZE_NAMES = {"small", "medium", "large"};
    private static final int[] SOLID = {100, 75, 50};

    // ---- called from the app (any thread) ---------------------------------
    public static boolean allowed(Context c) {
        return Settings.canDrawOverlays(c);
    }

    public static boolean shown() {
        return bubble != null;
    }

    public static void show(Context c) {
        final Context app = c.getApplicationContext();
        main.post(new Runnable() { public void run() { showBubble(app); } });
    }

    public static void hide() {
        main.post(new Runnable() { public void run() { removeAll(); } });
    }

    // ---- windows ----------------------------------------------------------
    private static int dp(Context c, float v) {
        return Math.round(v * c.getResources().getDisplayMetrics().density);
    }

    private static WindowManager.LayoutParams params(int x, int y) {
        int type = Build.VERSION.SDK_INT >= 26
                ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                : WindowManager.LayoutParams.TYPE_PHONE;
        WindowManager.LayoutParams p = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
                type, WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.TOP | Gravity.LEFT;
        p.x = x;
        p.y = y;
        return p;
    }

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("srboli_floating_button", Context.MODE_PRIVATE);
    }

    private static int width(Context c) {
        return c.getResources().getDisplayMetrics().widthPixels;
    }

    private static int height(Context c) {
        return c.getResources().getDisplayMetrics().heightPixels;
    }

    private static int size(Context c) {
        return dp(c, SIZES[prefs(c).getInt("size", 1)]);
    }

    private static boolean snaps(Context c) {
        return prefs(c).getBoolean("snap", true);
    }

    private static GradientDrawable circle(Context c, String color) {
        return shape(c, color, false);
    }

    /** Round, or the square logo with softly rounded corners. */
    private static GradientDrawable shape(Context c, String color, boolean square) {
        GradientDrawable d = new GradientDrawable();
        if (square) {
            d.setShape(GradientDrawable.RECTANGLE);
            d.setCornerRadius(dp(c, 10));
        } else {
            d.setShape(GradientDrawable.OVAL);
        }
        d.setColor(Color.parseColor(color));
        d.setStroke(dp(c, 2), Color.WHITE);
        return d;
    }

    private static TextView round(Context c, String text, String color, int side) {
        TextView t = new TextView(c);
        t.setText(text);
        t.setTextColor(Color.WHITE);
        t.setTextSize(11);
        t.setGravity(Gravity.CENTER);
        t.setBackground(circle(c, color));
        t.setWidth(side);
        t.setHeight(side);
        return t;
    }

    /** Size and see-through level, and against a side when sticking is on. */
    private static void applyLook(Context c) {
        int side = size(c);
        bubble.setWidth(side);
        bubble.setHeight(side);
        bubble.setAlpha(SOLID[prefs(c).getInt("solid", 0)] / 100f);
        bubble.setBackground(shape(c, "#3F8CFF", prefs(c).getBoolean("square", false)));
        if (bubble.getLayoutParams() != null) settle(c);
    }

    /** Keep the button on the screen, and against the nearer side if asked. */
    private static void settle(Context c) {
        WindowManager.LayoutParams p = (WindowManager.LayoutParams) bubble.getLayoutParams();
        int side = size(c), margin = dp(c, 4);
        int right = width(c) - side - margin;
        if (snaps(c)) p.x = p.x + side / 2 < width(c) / 2 ? margin : right;
        else p.x = Math.max(0, Math.min(p.x, width(c) - side));
        p.y = Math.max(0, Math.min(p.y, height(c) - side - dp(c, 48)));
        windows.updateViewLayout(bubble, p);
    }

    private static boolean overTarget(Context c, float rawX, float rawY) {
        return Math.abs(rawX - width(c) / 2f) < dp(c, 70) && rawY > height(c) - dp(c, 150);
    }

    private static void showTarget(Context c) {
        if (target != null) return;
        target = round(c, "X", "#CC444A55", dp(c, 64));
        WindowManager.LayoutParams p = params(0, dp(c, 48));
        p.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
        p.flags |= WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE;
        windows.addView(target, p);
    }

    private static void hideTarget() {
        if (target != null) windows.removeView(target);
        target = null;
    }

    private static void showBubble(final Context c) {
        if (bubble != null || !allowed(c)) return;
        windows = (WindowManager) c.getSystemService(Context.WINDOW_SERVICE);
        bubble = round(c, "SRB", "#3F8CFF", size(c));
        bubble.setBackground(shape(c, "#3F8CFF", prefs(c).getBoolean("square", false)));
        bubble.setOnTouchListener(new View.OnTouchListener() {
            float downX, downY;
            int startX, startY;
            boolean moved, held;
            final Runnable hold = new Runnable() {
                public void run() {
                    if (bubble == null) return;
                    held = true;
                    bubble.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
                    closePanel();
                    openSettings(c);
                }
            };

            @Override public boolean onTouch(View v, MotionEvent e) {
                WindowManager.LayoutParams p = (WindowManager.LayoutParams) v.getLayoutParams();
                int action = e.getAction();
                if (action == MotionEvent.ACTION_DOWN) {
                    downX = e.getRawX(); downY = e.getRawY();
                    startX = p.x; startY = p.y;
                    moved = false;
                    held = false;
                    main.postDelayed(hold, ViewConfiguration.getLongPressTimeout());
                } else if (action == MotionEvent.ACTION_MOVE) {
                    float dx = e.getRawX() - downX, dy = e.getRawY() - downY;
                    if (moved || (!held && Math.hypot(dx, dy) > dp(c, 8))) {
                        if (!moved) {
                            moved = true;
                            main.removeCallbacks(hold);
                            closePanel();
                            showTarget(c);
                        }
                        p.x = startX + Math.round(dx);
                        p.y = startY + Math.round(dy);
                        windows.updateViewLayout(v, p);
                        target.setBackground(circle(c, overTarget(c, e.getRawX(), e.getRawY())
                                ? "#E5484D" : "#CC444A55"));
                    }
                } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                    main.removeCallbacks(hold);
                    if (moved) {
                        hideTarget();
                        if (action == MotionEvent.ACTION_UP && overTarget(c, e.getRawX(), e.getRawY()))
                            removeAll();
                        else settle(c);
                    } else if (!held && action == MotionEvent.ACTION_UP) {
                        if (panel != null) closePanel(); else openPanel(c);
                    }
                }
                return true;
            }
        });
        bubble.setAlpha(SOLID[prefs(c).getInt("solid", 0)] / 100f);
        windows.addView(bubble, params(snaps(c) ? dp(c, 4) : dp(c, 8), dp(c, 160)));
    }

    private static void button(Context c, String text, final Runnable action) {
        TextView b = new TextView(c);
        b.setText(text);
        b.setTextColor(Color.WHITE);
        b.setTextSize(14);
        b.setPadding(dp(c, 16), dp(c, 11), dp(c, 16), dp(c, 11));
        b.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { action.run(); }
        });
        panel.addView(b);
    }

    private static void newPanel(Context c) {
        panel = new LinearLayout(c);
        panel.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable d = new GradientDrawable();
        d.setColor(Color.parseColor("#EE20242C"));
        d.setCornerRadius(dp(c, 14));
        panel.setBackground(d);
    }

    /** Beside the button, on whichever side has room. */
    private static void placePanel(Context c, int rows) {
        WindowManager.LayoutParams b = (WindowManager.LayoutParams) bubble.getLayoutParams();
        int side = size(c);
        int x = b.x + side / 2 < width(c) / 2 ? b.x + side + dp(c, 8) : b.x - dp(c, 200);
        int y = Math.max(0, Math.min(b.y, height(c) - dp(c, 44) * rows - dp(c, 48)));
        windows.addView(panel, params(x, y));
    }

    private static void openSettings(final Context c) {
        final SharedPreferences p = prefs(c);
        newPanel(c);
        cycle(c, "Size: " + SIZE_NAMES[p.getInt("size", 1)], new Runnable() {
            public void run() { p.edit().putInt("size", (p.getInt("size", 1) + 1) % 3).apply(); }
        });
        cycle(c, "Solid: " + SOLID[p.getInt("solid", 0)] + "%", new Runnable() {
            public void run() { p.edit().putInt("solid", (p.getInt("solid", 0) + 1) % 3).apply(); }
        });
        cycle(c, "Stick to edge: " + (snaps(c) ? "yes" : "no"), new Runnable() {
            public void run() { p.edit().putBoolean("snap", !snaps(c)).apply(); }
        });
        cycle(c, "Shape: " + (p.getBoolean("square", false) ? "square" : "round"), new Runnable() {
            public void run() { p.edit().putBoolean("square", !p.getBoolean("square", false)).apply(); }
        });
        button(c, "Done", new Runnable() { public void run() { closePanel(); } });
        placePanel(c, 5);
    }

    /** A row that changes one setting, applies it and shows the new value. */
    private static void cycle(final Context c, String text, final Runnable change) {
        button(c, text, new Runnable() {
            public void run() {
                change.run();
                closePanel();
                applyLook(c);
                openSettings(c);
            }
        });
    }

    private static void openPanel(final Context c) {
        newPanel(c);
        button(c, "Open Srboli", new Runnable() {
            public void run() {
                closePanel();
                Intent i = c.getPackageManager().getLaunchIntentForPackage(c.getPackageName());
                if (i != null) c.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            }
        });
        button(c, "Button settings", new Runnable() {
            public void run() { closePanel(); openSettings(c); }
        });
        button(c, "Close floating button", new Runnable() { public void run() { removeAll(); } });
        placePanel(c, 3);
    }

    private static void closePanel() {
        if (panel != null) windows.removeView(panel);
        panel = null;
    }

    private static void removeAll() {
        if (bubble == null) return;
        closePanel();
        hideTarget();
        windows.removeView(bubble);
        bubble = null;
    }
}
