package org.somore100.srboli;

import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * The floating button over other apps: tap it to get back to Srboli.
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

    private static void showBubble(final Context c) {
        if (bubble != null || !allowed(c)) return;
        windows = (WindowManager) c.getSystemService(Context.WINDOW_SERVICE);
        bubble = new TextView(c);
        bubble.setText("SRB");
        bubble.setTextColor(Color.WHITE);
        bubble.setTextSize(11);
        bubble.setGravity(Gravity.CENTER);
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(Color.parseColor("#3F8CFF"));
        d.setStroke(dp(c, 2), Color.WHITE);
        bubble.setBackground(d);
        bubble.setWidth(dp(c, 52));
        bubble.setHeight(dp(c, 52));
        bubble.setOnTouchListener(new View.OnTouchListener() {
            float downX, downY;
            int startX, startY;
            boolean moved;

            @Override public boolean onTouch(View v, MotionEvent e) {
                WindowManager.LayoutParams p = (WindowManager.LayoutParams) v.getLayoutParams();
                if (e.getAction() == MotionEvent.ACTION_DOWN) {
                    downX = e.getRawX(); downY = e.getRawY();
                    startX = p.x; startY = p.y;
                    moved = false;
                } else if (e.getAction() == MotionEvent.ACTION_MOVE) {
                    float dx = e.getRawX() - downX, dy = e.getRawY() - downY;
                    if (moved || Math.hypot(dx, dy) > dp(c, 8)) {
                        moved = true;
                        closePanel();
                        p.x = startX + Math.round(dx);
                        p.y = startY + Math.round(dy);
                        windows.updateViewLayout(v, p);
                    }
                } else if (e.getAction() == MotionEvent.ACTION_UP && !moved) {
                    if (panel != null) closePanel(); else openPanel(c);
                }
                return true;
            }
        });
        windows.addView(bubble, params(dp(c, 8), dp(c, 160)));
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

    private static void openPanel(final Context c) {
        panel = new LinearLayout(c);
        panel.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable d = new GradientDrawable();
        d.setColor(Color.parseColor("#EE20242C"));
        d.setCornerRadius(dp(c, 14));
        panel.setBackground(d);
        button(c, "Open Srboli", new Runnable() {
            public void run() {
                closePanel();
                Intent i = c.getPackageManager().getLaunchIntentForPackage(c.getPackageName());
                if (i != null) c.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            }
        });
        button(c, "Close floating button", new Runnable() { public void run() { removeAll(); } });
        WindowManager.LayoutParams b = (WindowManager.LayoutParams) bubble.getLayoutParams();
        int width = c.getResources().getDisplayMetrics().widthPixels;
        int x = b.x < width / 2 ? b.x + dp(c, 60) : b.x - dp(c, 190);
        windows.addView(panel, params(x, b.y));
    }

    private static void closePanel() {
        if (panel != null) windows.removeView(panel);
        panel = null;
    }

    private static void removeAll() {
        if (bubble == null) return;
        closePanel();
        windows.removeView(bubble);
        bubble = null;
    }
}
