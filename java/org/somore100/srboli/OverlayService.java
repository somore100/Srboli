package org.somore100.srboli;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;

/**
 * The floating button over other apps, and its tap / drag macro.
 *
 * It is an accessibility service because that one switch gives both things it
 * needs: windows over other apps and performing gestures. It reads nothing from
 * the screen. The macro is kept in the same shape as core/macro_core.py.
 */
public class OverlayService extends AccessibilityService {
    public static volatile OverlayService instance;

    private static final int[] INTERVALS = {200, 500, 1000, 2000, 5000};
    private static final int[] LOOPS = {1, 5, 10, 50, 0};      // 0 = until stopped

    private final Handler main = new Handler(Looper.getMainLooper());
    private WindowManager windows;
    private TextView bubble;
    private LinearLayout panel;
    private final ArrayList<Action> actions = new ArrayList<>();
    private int loops = 1;
    private boolean running, watching;
    private int run;                                            // late callbacks of an old run are ignored

    private static class Action {
        boolean drag;
        int interval = 500;
        TextView from, to;
    }

    private final BroadcastReceiver screenOff = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) { stopMacro(); }
    };

    // ---- called from the app (any thread) ---------------------------------
    public static boolean isOn() { return instance != null; }

    public static void show() {
        final OverlayService s = instance;
        if (s != null) s.main.post(new Runnable() { public void run() { s.showBubble(); } });
    }

    public static void hide() {
        final OverlayService s = instance;
        if (s != null) s.main.post(new Runnable() { public void run() { s.removeAll(); } });
    }

    // ---- service ----------------------------------------------------------
    @Override protected void onServiceConnected() {
        instance = this;
        windows = (WindowManager) getSystemService(WINDOW_SERVICE);
        if (!watching) {
            IntentFilter off = new IntentFilter(Intent.ACTION_SCREEN_OFF);
            if (Build.VERSION.SDK_INT >= 33) registerReceiver(screenOff, off, Context.RECEIVER_NOT_EXPORTED);
            else registerReceiver(screenOff, off);
            watching = true;
        }
        showBubble();
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent event) { }

    @Override public void onInterrupt() { stopMacro(); }

    @Override public boolean onUnbind(Intent intent) {
        removeAll();
        if (watching) { unregisterReceiver(screenOff); watching = false; }
        instance = null;
        return super.onUnbind(intent);
    }

    // ---- windows ----------------------------------------------------------
    private int dp(float v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private WindowManager.LayoutParams params(int x, int y) {
        WindowManager.LayoutParams p = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                        | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.TOP | Gravity.LEFT;
        p.x = x;
        p.y = y;
        return p;
    }

    private TextView circle(String text, int color, int size) {
        TextView v = new TextView(this);
        v.setText(text);
        v.setTextColor(Color.WHITE);
        v.setTextSize(11);
        v.setGravity(Gravity.CENTER);
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(color);
        d.setStroke(dp(2), Color.WHITE);
        v.setBackground(d);
        v.setMinWidth(dp(size));
        v.setMinHeight(dp(size));
        v.setWidth(dp(size));
        v.setHeight(dp(size));
        return v;
    }

    /** Drag to move; a touch that does not move is a tap. */
    private void draggable(final View view, final Runnable tap) {
        view.setOnTouchListener(new View.OnTouchListener() {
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
                    if (moved || Math.hypot(dx, dy) > dp(8)) {
                        moved = true;
                        p.x = startX + Math.round(dx);
                        p.y = startY + Math.round(dy);
                        windows.updateViewLayout(v, p);
                    }
                } else if (e.getAction() == MotionEvent.ACTION_UP && !moved && tap != null) {
                    tap.run();
                }
                return true;
            }
        });
    }

    private void showBubble() {
        if (bubble != null) return;
        bubble = circle("SRB", Color.parseColor("#3F8CFF"), 52);
        draggable(bubble, new Runnable() {
            public void run() {
                if (running) stopMacro();
                else if (panel != null) closePanel();
                else openPanel();
            }
        });
        windows.addView(bubble, params(dp(8), dp(160)));
        if (actions.isEmpty()) load();
    }

    private void button(String text, final Runnable action) {
        TextView b = new TextView(this);
        b.setText(text);
        b.setTextColor(Color.WHITE);
        b.setTextSize(14);
        b.setPadding(dp(16), dp(11), dp(16), dp(11));
        b.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { action.run(); }
        });
        panel.addView(b);
    }

    private void openPanel() {
        closePanel();
        panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable d = new GradientDrawable();
        d.setColor(Color.parseColor("#EE20242C"));
        d.setCornerRadius(dp(14));
        panel.setBackground(d);
        button("+ Tap", new Runnable() { public void run() { add(false); } });
        button("+ Drag", new Runnable() { public void run() { add(true); } });
        button("Remove last", new Runnable() { public void run() { removeLast(); } });
        button("Repeat: " + (loops == 0 ? "until stopped" : "x" + loops), new Runnable() {
            public void run() {
                int i = 0;
                while (i < LOOPS.length && LOOPS[i] != loops) i++;
                loops = LOOPS[(i + 1) % LOOPS.length];
                save();
                openPanel();
            }
        });
        button("Run", new Runnable() { public void run() { startMacro(); } });
        button("Close floating button", new Runnable() { public void run() { removeAll(); } });
        WindowManager.LayoutParams b = (WindowManager.LayoutParams) bubble.getLayoutParams();
        int width = getResources().getDisplayMetrics().widthPixels;
        int x = b.x < width / 2 ? b.x + dp(60) : b.x - dp(190);
        windows.addView(panel, params(x, b.y));
    }

    private void closePanel() {
        if (panel != null) windows.removeView(panel);
        panel = null;
    }

    private void removeAll() {
        if (bubble == null) return;     // already closed: saving now would forget the macro
        stopMacro();
        save();
        closePanel();
        for (Action a : actions) removeMarkers(a);
        actions.clear();
        windows.removeView(bubble);
        bubble = null;
    }

    // ---- markers ----------------------------------------------------------
    private String label(Action a, int n, boolean end) {
        if (end) return n + " end";
        return n + "\n" + (a.interval >= 1000 ? (a.interval / 1000) + "s" : a.interval + "ms");
    }

    private void relabel() {
        for (int i = 0; i < actions.size(); i++) {
            Action a = actions.get(i);
            a.from.setText(label(a, i + 1, false));
            if (a.to != null) a.to.setText(label(a, i + 1, true));
        }
    }

    private void addMarkers(final Action a, int x, int y, int x2, int y2) {
        a.from = circle("", Color.parseColor("#CCFF8C26"), 48);
        draggable(a.from, new Runnable() {
            public void run() {                                 // tap: the wait after this step
                int i = 0;
                while (i < INTERVALS.length && INTERVALS[i] != a.interval) i++;
                a.interval = INTERVALS[(i + 1) % INTERVALS.length];
                relabel();
                save();
            }
        });
        windows.addView(a.from, params(x, y));
        if (a.drag) {
            a.to = circle("", Color.parseColor("#CC33CC66"), 48);
            draggable(a.to, null);
            windows.addView(a.to, params(x2, y2));
        }
    }

    private void removeMarkers(Action a) {
        if (a.from != null) windows.removeView(a.from);
        if (a.to != null) windows.removeView(a.to);
        a.from = a.to = null;
    }

    private void add(boolean drag) {
        closePanel();
        if (actions.size() >= 50) { say("50 steps is the most."); return; }
        int w = getResources().getDisplayMetrics().widthPixels;
        int h = getResources().getDisplayMetrics().heightPixels;
        int step = dp(14) * (actions.size() % 8);
        Action a = new Action();
        a.drag = drag;
        actions.add(a);
        addMarkers(a, w / 2 - dp(24) + step, h / 2 - dp(24) + step, w / 2 - dp(24) + step, h / 2 - dp(180));
        relabel();
        say(drag ? "Drag the orange start and the green end into place."
                 : "Drag it onto what should be tapped. Tap it to change the wait.");
    }

    private void removeLast() {
        if (actions.isEmpty()) return;
        removeMarkers(actions.remove(actions.size() - 1));
        save();
    }

    // ---- running ----------------------------------------------------------
    private float[] centre(View v) {
        int[] at = new int[2];
        v.getLocationOnScreen(at);
        return new float[] {Math.max(0, at[0] + v.getWidth() / 2f), Math.max(0, at[1] + v.getHeight() / 2f)};
    }

    private void startMacro() {
        closePanel();
        if (actions.isEmpty()) { say("Add a tap or a drag first."); return; }
        final ArrayList<float[]> steps = new ArrayList<>();
        for (Action a : actions) {
            float[] s = centre(a.from), e = a.drag ? centre(a.to) : centre(a.from);
            steps.add(new float[] {s[0], s[1], e[0], e[1], a.drag ? 1 : 0, a.interval});
        }
        save();
        for (Action a : actions) a.from.setVisibility(View.GONE);    // or they would catch the taps
        for (Action a : actions) if (a.to != null) a.to.setVisibility(View.GONE);
        running = true;
        bubble.setText("STOP");
        ((GradientDrawable) bubble.getBackground()).setColor(Color.parseColor("#E03B3B"));
        final int mine = ++run;
        main.postDelayed(new Runnable() { public void run() { step(steps, 0, 0, mine); } }, 600);
    }

    private void step(final ArrayList<float[]> steps, final int index, final int done, final int mine) {
        if (!running || mine != run) return;
        final float[] s = steps.get(index);
        Path path = new Path();
        path.moveTo(s[0], s[1]);
        if (s[4] == 1) path.lineTo(s[2], s[3]);
        GestureDescription gesture = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path, 0, s[4] == 1 ? 600 : 60))
                .build();
        boolean sent = dispatchGesture(gesture, new GestureResultCallback() {
            @Override public void onCompleted(GestureDescription g) {
                final int next = (index + 1) % steps.size();
                final int rounds = next == 0 ? done + 1 : done;
                if (loops != 0 && rounds >= loops) { stopMacro(); return; }
                main.postDelayed(new Runnable() {
                    public void run() { step(steps, next, rounds, mine); }
                }, (long) s[5]);
            }

            @Override public void onCancelled(GestureDescription g) {
                say("Stopped: the screen was touched.");
                stopMacro();
            }
        }, main);
        if (!sent) { say("Android refused the gesture."); stopMacro(); }
    }

    private void stopMacro() {
        if (!running) return;
        running = false;
        run++;
        for (Action a : actions) a.from.setVisibility(View.VISIBLE);
        for (Action a : actions) if (a.to != null) a.to.setVisibility(View.VISIBLE);
        if (bubble != null) {
            bubble.setText("SRB");
            ((GradientDrawable) bubble.getBackground()).setColor(Color.parseColor("#3F8CFF"));
        }
    }

    // ---- saving -----------------------------------------------------------
    private void save() {
        if (actions.isEmpty()) {
            getSharedPreferences("srboli_overlay", MODE_PRIVATE).edit().remove("macro").apply();
            return;
        }
        try {
            JSONArray list = new JSONArray();
            float w = getResources().getDisplayMetrics().widthPixels;
            float h = getResources().getDisplayMetrics().heightPixels;
            for (Action a : actions) {
                WindowManager.LayoutParams p = (WindowManager.LayoutParams) a.from.getLayoutParams();
                JSONObject o = new JSONObject();
                o.put("kind", a.drag ? "drag" : "click");
                o.put("x", p.x / w);
                o.put("y", p.y / h);
                o.put("interval_ms", a.interval);
                if (a.drag) {
                    WindowManager.LayoutParams q = (WindowManager.LayoutParams) a.to.getLayoutParams();
                    o.put("x2", q.x / w);
                    o.put("y2", q.y / h);
                }
                list.put(o);
            }
            JSONObject macro = new JSONObject().put("loops", loops).put("actions", list);
            getSharedPreferences("srboli_overlay", MODE_PRIVATE).edit()
                    .putString("macro", macro.toString()).apply();
        } catch (Exception e) {
            say("Couldn't keep the macro.");
        }
    }

    private void load() {
        String text = getSharedPreferences("srboli_overlay", MODE_PRIVATE).getString("macro", null);
        if (text == null) return;
        try {
            JSONObject macro = new JSONObject(text);
            loops = macro.optInt("loops", 1);
            JSONArray list = macro.getJSONArray("actions");
            float w = getResources().getDisplayMetrics().widthPixels;
            float h = getResources().getDisplayMetrics().heightPixels;
            for (int i = 0; i < list.length() && i < 50; i++) {
                JSONObject o = list.getJSONObject(i);
                Action a = new Action();
                a.drag = "drag".equals(o.getString("kind"));
                a.interval = o.optInt("interval_ms", 500);
                actions.add(a);
                addMarkers(a, (int) (o.getDouble("x") * w), (int) (o.getDouble("y") * h),
                        (int) (o.optDouble("x2", 0.5) * w), (int) (o.optDouble("y2", 0.3) * h));
            }
            relabel();
        } catch (Exception e) {
            say("The saved macro couldn't be read.");
        }
    }

    private void say(String text) {
        Toast.makeText(this, text, Toast.LENGTH_LONG).show();
    }
}
