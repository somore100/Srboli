// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.PixelFormat;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.WindowManager;
import android.widget.GridLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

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
    private static final List<View> chips = new ArrayList<View>();   // the ring of buttons
    private static LinearLayout calcWindow;
    private static final List<View> extras = new ArrayList<View>();  // items with their own bubble

    private static final int[] SIZES = {32, 40, 52, 68};
    private static final String[] SIZE_NAMES = {"tiny", "small", "medium", "large"};
    private static final int[] SOLID = {100, 75, 50};

    // ---- called from the app (any thread) ---------------------------------
    public static boolean allowed(Context c) {
        return Settings.canDrawOverlays(c);
    }

    /** What the ring shows, one entry per line: "srboli", "calc" or "app|package|label". */
    public static String getItems(Context c) {
        return prefs(c).getString("items", "srboli\ncalc\nmusic\nrecord");
    }

    public static void setItems(Context c, String items) {
        prefs(c).edit().putString("items", items).apply();
        final Context app = c.getApplicationContext();
        main.post(new Runnable() {
            public void run() {
                if (bubble == null) return;
                closeMenu();
                rebuildExtras(app);
            }
        });
    }

    /** "size|logo": the size's index, and 1 when the app logo is shown. */
    public static String getLook(Context c) {
        return sizeIndex(c) + "|" + (prefs(c).getBoolean("logo", false) ? "1" : "0");
    }

    public static void setLook(Context c, int size, boolean logo) {
        prefs(c).edit().putInt("size4", size).putBoolean("logo", logo).apply();
        final Context app = c.getApplicationContext();
        main.post(new Runnable() {
            public void run() {
                if (bubble != null) applyLook(app);
            }
        });
    }

    /** Index into SIZES. "size" is the older three-step setting (no tiny). */
    private static int sizeIndex(Context c) {
        SharedPreferences p = prefs(c);
        int old = p.contains("size") ? p.getInt("size", 1) + 1 : 1;
        return Math.max(0, Math.min(p.getInt("size4", old), SIZES.length - 1));
    }

    /** What a recording or replay hears. */
    static final int SOUND_OFF = 0, SOUND_DEVICE = 1, SOUND_MIC = 2, SOUND_BOTH = 3;
    private static final String[] SOUNDS = {"off", "device", "microphone", "device + mic"};

    /** The phone's own sound unless the user chose otherwise; that needs Android 10. */
    public static int recordSound(Context c) {
        SharedPreferences p = prefs(c);
        // "sound" is the older on/off setting for the microphone
        int chosen = p.contains("audio") ? p.getInt("audio", SOUND_DEVICE)
                : !p.contains("sound") ? SOUND_DEVICE : p.getBoolean("sound", false) ? SOUND_MIC : SOUND_OFF;
        if (Build.VERSION.SDK_INT < 29) {
            if (chosen == SOUND_DEVICE) return SOUND_OFF;
            if (chosen == SOUND_BOTH) return SOUND_MIC;
        }
        return chosen;
    }

    public static String soundName(Context c) {
        return SOUNDS[recordSound(c)];
    }

    public static void nextRecordSound(Context c) {
        int[] order = Build.VERSION.SDK_INT >= 29
                ? new int[] {SOUND_DEVICE, SOUND_BOTH, SOUND_MIC, SOUND_OFF}
                : new int[] {SOUND_MIC, SOUND_OFF};
        int now = recordSound(c), at = order.length - 1;
        for (int i = 0; i < order.length; i++) if (order[i] == now) at = i;
        prefs(c).edit().putInt("audio", order[(at + 1) % order.length]).apply();
    }

    /** How many seconds the replay keeps. */
    public static int replaySeconds(Context c) {
        return prefs(c).getInt("replay_seconds", 60);
    }

    public static void setReplaySeconds(Context c, int seconds) {
        prefs(c).edit().putInt("replay_seconds", seconds).apply();
    }

    public static void toggleReplay(Context c) {
        if (ScreenRecordService.replaying()) ScreenRecordService.stop(c);
        else ScreenRecordService.startReplay(c, recordSound(c), replaySeconds(c));
    }

    /** The ring's button: starts the replay, and once it runs saves what just happened. */
    private static void clipOrStart(Context c) {
        if (ScreenRecordService.replaying()) ScreenRecordService.save(c, replaySeconds(c));
        else toggleReplay(c);
    }

    /** Keep the button (and its extra bubbles) out of the recorded picture. */
    public static boolean hiddenInRecording(Context c) {
        return prefs(c).getBoolean("hide_rec", false);
    }

    public static void setHiddenInRecording(Context c, boolean on) {
        prefs(c).edit().putBoolean("hide_rec", on).apply();
        recordingChanged(c);
    }

    private static void showOrHide(Context c) {
        boolean hide = ScreenRecordService.recording() && hiddenInRecording(c);
        int how = hide ? View.GONE : View.VISIBLE;
        if (hide) {
            closePanel();
            closeMenu();
        }
        bubble.setVisibility(how);
        for (View v : extras) v.setVisibility(how);
    }

    public static void toggleRecording(Context c) {
        if (ScreenRecordService.recording()) ScreenRecordService.stop(c);
        else ScreenRecordService.start(c, recordSound(c));
    }

    /** The button turns into a red REC while the screen is being recorded. */
    public static void recordingChanged(Context c) {
        final Context app = c.getApplicationContext();
        main.post(new Runnable() {
            public void run() {
                if (bubble != null) applyLook(app);
            }
        });
    }

    /** "SRB" on blue, or the app's own icon cut to the chosen shape. */
    private static void face(Context c) {
        boolean square = prefs(c).getBoolean("square", false);
        int side = size(c);
        if (ScreenRecordService.recording()) {
            bubble.setText("REC");
            bubble.setBackground(shape(c, "#E5484D", square));
            return;
        }
        if (prefs(c).getBoolean("logo", false)) {
            try {
                Drawable icon = c.getPackageManager().getApplicationIcon(c.getPackageName());
                Bitmap picture = Bitmap.createBitmap(side, side, Bitmap.Config.ARGB_8888);
                Canvas canvas = new Canvas(picture);
                Path cut = new Path();
                if (square) cut.addRoundRect(new RectF(0, 0, side, side), dp(c, 10), dp(c, 10), Path.Direction.CW);
                else cut.addCircle(side / 2f, side / 2f, side / 2f, Path.Direction.CW);
                canvas.clipPath(cut);
                canvas.drawColor(Color.WHITE);
                icon.setBounds(0, 0, side, side);
                icon.draw(canvas);
                bubble.setText("");
                bubble.setBackground(new BitmapDrawable(c.getResources(), picture));
                return;
            } catch (PackageManager.NameNotFoundException e) {
                // no icon to show: keep the letters
            }
        }
        bubble.setText("SRB");
        bubble.setBackground(shape(c, "#3F8CFF", square));
    }

    /** Apps that have a launcher icon, as "package|label" lines, by label. */
    public static String[] installedApps(Context c) {
        PackageManager pm = c.getPackageManager();
        Intent main = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        List<String> out = new ArrayList<String>();
        for (ResolveInfo r : pm.queryIntentActivities(main, 0)) {
            String pkg = r.activityInfo.packageName;
            if (pkg.equals(c.getPackageName())) continue;
            out.add(r.loadLabel(pm).toString().replace("|", " ").replace("\n", " ") + "|" + pkg);
        }
        Collections.sort(out, String.CASE_INSENSITIVE_ORDER);
        String[] flipped = new String[out.size()];
        for (int i = 0; i < flipped.length; i++) {
            String[] part = out.get(i).split("\\|", 2);
            flipped[i] = part[1] + "|" + part[0];
        }
        return flipped;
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
        return dp(c, SIZES[sizeIndex(c)]);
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
        face(c);
        if (bubble.getLayoutParams() != null) {
            settle(c);
            rebuildExtras(c);
        }
        showOrHide(c);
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
        face(c);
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
                    closeMenu();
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
                            closeMenu();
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
                        if (panel != null || !chips.isEmpty()) { closePanel(); closeMenu(); }
                        else openMenu(c);
                    }
                }
                return true;
            }
        });
        bubble.setAlpha(SOLID[prefs(c).getInt("solid", 0)] / 100f);
        windows.addView(bubble, params(snaps(c) ? dp(c, 4) : dp(c, 8), dp(c, 160)));
        rebuildExtras(c);
        showOrHide(c);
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
        cycle(c, "Size: " + SIZE_NAMES[sizeIndex(c)], new Runnable() {
            public void run() { p.edit().putInt("size4", (sizeIndex(c) + 1) % SIZES.length).apply(); }
        });
        cycle(c, "Shows: " + (p.getBoolean("logo", false) ? "app logo" : "SRB"), new Runnable() {
            public void run() { p.edit().putBoolean("logo", !p.getBoolean("logo", false)).apply(); }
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
        cycle(c, "Sound: " + soundName(c), new Runnable() {
            public void run() { nextRecordSound(c); }
        });
        cycle(c, "While recording: " + (hiddenInRecording(c) ? "hidden" : "shown"), new Runnable() {
            public void run() { setHiddenInRecording(c, !hiddenInRecording(c)); }
        });
        button(c, "Close floating button", new Runnable() { public void run() { removeAll(); } });
        button(c, "Done", new Runnable() { public void run() { closePanel(); } });
        placePanel(c, 9);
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

    // ---- the ring of buttons ----------------------------------------------
    private static void openLauncher(Context c, String pkg) {
        Intent i = c.getPackageManager().getLaunchIntentForPackage(pkg);
        if (i != null) c.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    private static void addChip(final Context c, String text, String color,
                                final Runnable action, int cx, int cy) {
        int side = dp(c, 50);
        TextView t = round(c, text, color, side);
        t.setTextSize(10);
        t.setMaxLines(1);
        t.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { closeMenu(); action.run(); }
        });
        int x = Math.max(0, Math.min(cx - side / 2, width(c) - side));
        int y = Math.max(0, Math.min(cy - side / 2, height(c) - side - dp(c, 48)));
        windows.addView(t, params(x, y));
        chips.add(t);
    }

    /** The saved items, as {kind, package, label}; "+" in front of a line means "own bubble". */
    private static List<String[]> items(Context c, boolean own) {
        List<String[]> out = new ArrayList<String[]>();
        for (String line : getItems(c).split("\n")) {
            if (line.length() == 0) continue;
            boolean plus = line.startsWith("+");
            if (plus != own) continue;
            String[] it = (plus ? line.substring(1) : line).split("\\|", 3);
            if (it[0].equals("app") && it.length < 3) continue;
            out.add(it);
        }
        return out;
    }

    private static boolean inFront() {
        ActivityManager.RunningAppProcessInfo me = new ActivityManager.RunningAppProcessInfo();
        ActivityManager.getMyMemoryState(me);
        return me.importance == ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND;
    }

    private static String chipText(String[] it) {
        if (it[0].equals("calc")) return "Calc";
        if (it[0].equals("music")) return "Music";
        if (it[0].equals("record")) return ScreenRecordService.recording() ? "Stop" : "Rec";
        if (it[0].equals("replay")) return ScreenRecordService.replaying() ? "Clip" : "Replay";
        if (it[0].equals("app")) return it[2].length() > 6 ? it[2].substring(0, 6) : it[2];
        return "Open";
    }

    private static String chipColor(String[] it) {
        if (it[0].equals("music")) return "#0FA3B8";
        if (it[0].equals("record")) return "#E5484D";
        if (it[0].equals("replay")) return "#D6336C";
        return it[0].equals("calc") ? "#F28C26" : it[0].equals("app") ? "#8E5BD9" : "#3F8CFF";
    }

    private static Runnable actionFor(final Context c, final String[] it) {
        return new Runnable() {
            public void run() {
                if (it[0].equals("calc")) { if (calcWindow == null) openCalc(c); else closeCalc(); }
                else if (it[0].equals("app")) openLauncher(c, it[1]);
                else if (it[0].equals("record")) toggleRecording(c);
                else if (it[0].equals("replay")) clipOrStart(c);
                else if (it[0].equals("music")) {
                    if (PlayerService.player != null) PlayerPanel.showOverlay(c);
                    else Toast.makeText(c, "Nothing is playing. Open a song with Srboli, or use "
                            + "the Music Player.", Toast.LENGTH_LONG).show();
                }
                else if (inFront()) Toast.makeText(c, "You are already in Srboli", Toast.LENGTH_SHORT).show();
                else openLauncher(c, c.getPackageName());
            }
        };
    }

    /** The buttons the user chose, in a half circle on the side with room. */
    private static void openMenu(final Context c) {
        List<String[]> items = items(c, false);
        if (items.isEmpty()) {                     // nothing in the ring: the button just opens Srboli
            openLauncher(c, c.getPackageName());
            return;
        }
        WindowManager.LayoutParams b = (WindowManager.LayoutParams) bubble.getLayoutParams();
        int side = size(c);
        int cx = b.x + side / 2, cy = b.y + side / 2;
        boolean right = cx < width(c) / 2;
        int radius = side / 2 + dp(c, 52);
        int n = items.size();
        for (int i = 0; i < n; i++) {
            double angle = n == 1 ? 0 : Math.toRadians(-75 + 150.0 * i / (n - 1));
            int x = cx + (int) Math.round((right ? 1 : -1) * radius * Math.cos(angle));
            int y = cy + (int) Math.round(radius * Math.sin(angle));
            String[] it = items.get(i);
            addChip(c, chipText(it), chipColor(it), actionFor(c, it), x, y);
        }
    }

    // ---- items with a bubble of their own ----------------------------------
    private static void rebuildExtras(Context c) {
        removeExtras();
        WindowManager.LayoutParams b = (WindowManager.LayoutParams) bubble.getLayoutParams();
        int side = Math.round(size(c) * 0.85f);
        int i = 0;
        for (String[] it : items(c, true)) {
            TextView t = round(c, chipText(it), chipColor(it), side);
            t.setTextSize(10);
            t.setMaxLines(1);
            t.setAlpha(SOLID[prefs(c).getInt("solid", 0)] / 100f);
            attachExtra(c, t, actionFor(c, it));
            int y = Math.min(b.y + (i + 1) * (side + dp(c, 10)), height(c) - side - dp(c, 48));
            windows.addView(t, params(b.x, Math.max(0, y)));
            extras.add(t);
            snapView(c, t, side);
            i++;
        }
    }

    private static void removeExtras() {
        for (View v : extras) windows.removeView(v);
        extras.clear();
    }

    private static void removeExtra(View v) {
        windows.removeView(v);
        extras.remove(v);
    }

    private static void snapView(Context c, View v, int side) {
        WindowManager.LayoutParams p = (WindowManager.LayoutParams) v.getLayoutParams();
        int margin = dp(c, 4);
        if (snaps(c)) p.x = p.x + side / 2 < width(c) / 2 ? margin : width(c) - side - margin;
        else p.x = Math.max(0, Math.min(p.x, width(c) - side));
        p.y = Math.max(0, Math.min(p.y, height(c) - side - dp(c, 48)));
        windows.updateViewLayout(v, p);
    }

    private static void attachExtra(final Context c, final TextView v, final Runnable tap) {
        v.setOnTouchListener(new View.OnTouchListener() {
            float downX, downY;
            int startX, startY;
            boolean moved;

            @Override public boolean onTouch(View view, MotionEvent e) {
                WindowManager.LayoutParams p = (WindowManager.LayoutParams) view.getLayoutParams();
                int action = e.getAction();
                if (action == MotionEvent.ACTION_DOWN) {
                    downX = e.getRawX(); downY = e.getRawY();
                    startX = p.x; startY = p.y;
                    moved = false;
                } else if (action == MotionEvent.ACTION_MOVE) {
                    float dx = e.getRawX() - downX, dy = e.getRawY() - downY;
                    if (moved || Math.hypot(dx, dy) > dp(c, 8)) {
                        if (!moved) { moved = true; closeMenu(); showTarget(c); }
                        p.x = startX + Math.round(dx);
                        p.y = startY + Math.round(dy);
                        windows.updateViewLayout(view, p);
                        target.setBackground(circle(c, overTarget(c, e.getRawX(), e.getRawY())
                                ? "#E5484D" : "#CC444A55"));
                    }
                } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                    if (moved) {
                        hideTarget();
                        if (action == MotionEvent.ACTION_UP && overTarget(c, e.getRawX(), e.getRawY()))
                            removeExtra(view);              // gone until the button is shown again
                        else snapView(c, view, view.getWidth() > 0 ? view.getWidth() : size(c));
                    } else if (action == MotionEvent.ACTION_UP) {
                        tap.run();
                    }
                }
                return true;
            }
        });
    }

    private static void closeMenu() {
        for (View v : chips) windows.removeView(v);
        chips.clear();
    }

    // ---- a small calculator -----------------------------------------------
    private static class Calc {
        String entry = "0";
        BigDecimal acc = BigDecimal.ZERO;
        String op = "";
        boolean fresh = true;

        void digit(String d) {
            entry = fresh || entry.equals("0") ? d : entry + d;
            fresh = false;
        }
        void dot() {
            if (fresh) { entry = "0"; fresh = false; }
            if (!entry.contains(".")) entry += ".";
        }
        void negate() {
            entry = entry.startsWith("-") ? entry.substring(1) : (entry.equals("0") ? entry : "-" + entry);
        }
        void percent() { entry = show(new BigDecimal(entry).divide(new BigDecimal(100))); }
        void clear() { entry = "0"; acc = BigDecimal.ZERO; op = ""; fresh = true; }
        void equals() {
            if (!op.isEmpty()) {
                BigDecimal b = new BigDecimal(entry);
                if (op.equals("+")) acc = acc.add(b);
                else if (op.equals("-")) acc = acc.subtract(b);
                else if (op.equals("*")) acc = acc.multiply(b);
                else if (b.signum() == 0) { entry = "Can't divide by 0"; acc = BigDecimal.ZERO; op = ""; fresh = true; return; }
                else acc = acc.divide(b, 10, java.math.RoundingMode.HALF_UP);
            } else acc = new BigDecimal(entry);
            entry = show(acc);
            op = "";
            fresh = true;
        }
        void operator(String o) {
            if (entry.startsWith("Can")) clear();
            if (!op.isEmpty() && !fresh) equals(); else acc = new BigDecimal(entry);
            op = o;
            fresh = true;
        }
        static String show(BigDecimal v) {
            v = v.stripTrailingZeros();
            return v.scale() < 0 ? v.setScale(0).toPlainString() : v.toPlainString();
        }
    }

    private static void openCalc(final Context c) {
        if (calcWindow != null) return;
        final Calc calc = new Calc();
        calcWindow = new LinearLayout(c);
        calcWindow.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.parseColor("#F020242C"));
        bg.setCornerRadius(dp(c, 14));
        calcWindow.setBackground(bg);
        calcWindow.setPadding(dp(c, 8), dp(c, 8), dp(c, 8), dp(c, 8));

        LinearLayout head = new LinearLayout(c);
        TextView title = new TextView(c);
        title.setText("Calculator (drag here)");
        title.setTextColor(Color.parseColor("#AAB0BC"));
        title.setTextSize(11);
        head.addView(title, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1));
        TextView close = new TextView(c);
        close.setText("X");
        close.setTextColor(Color.WHITE);
        close.setPadding(dp(c, 12), 0, dp(c, 4), 0);
        close.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { closeCalc(); } });
        head.addView(close);
        calcWindow.addView(head);
        head.setOnTouchListener(new View.OnTouchListener() {
            float downX, downY; int startX, startY;
            @Override public boolean onTouch(View v, MotionEvent e) {
                WindowManager.LayoutParams p = (WindowManager.LayoutParams) calcWindow.getLayoutParams();
                if (e.getAction() == MotionEvent.ACTION_DOWN) {
                    downX = e.getRawX(); downY = e.getRawY(); startX = p.x; startY = p.y;
                } else if (e.getAction() == MotionEvent.ACTION_MOVE) {
                    p.x = startX + Math.round(e.getRawX() - downX);
                    p.y = startY + Math.round(e.getRawY() - downY);
                    windows.updateViewLayout(calcWindow, p);
                }
                return true;
            }
        });

        final TextView display = new TextView(c);
        display.setTextColor(Color.WHITE);
        display.setTextSize(26);
        display.setGravity(Gravity.RIGHT);
        display.setSingleLine(true);
        display.setText("0");
        calcWindow.addView(display);

        String[] keys = {"C", "+/-", "%", "/", "7", "8", "9", "*", "4", "5", "6", "-", "1", "2", "3", "+", "0", ".", "=", ""};
        GridLayout grid = new GridLayout(c);
        grid.setColumnCount(4);
        for (final String k : keys) {
            if (k.isEmpty()) continue;
            TextView b = new TextView(c);
            b.setText(k.equals("*") ? "x" : k);
            b.setTextColor(Color.WHITE);
            b.setTextSize(16);
            b.setGravity(Gravity.CENTER);
            GradientDrawable kb = new GradientDrawable();
            kb.setColor(Color.parseColor("/+-*=".contains(k) ? "#3F8CFF" : "#3A404C"));
            kb.setCornerRadius(dp(c, 8));
            b.setBackground(kb);
            b.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) {
                    try {
                        if (k.equals("C")) calc.clear();
                        else if (k.equals("+/-")) calc.negate();
                        else if (k.equals("%")) calc.percent();
                        else if (k.equals(".")) calc.dot();
                        else if (k.equals("=")) calc.equals();
                        else if ("+-*/".contains(k)) calc.operator(k);
                        else calc.digit(k);
                    } catch (ArithmeticException | NumberFormatException e) { calc.clear(); calc.entry = "Error"; }
                    display.setText(calc.entry);
                }
            });
            GridLayout.LayoutParams lp = new GridLayout.LayoutParams();
            lp.width = dp(c, 54); lp.height = dp(c, 46);
            lp.setMargins(dp(c, 2), dp(c, 2), dp(c, 2), dp(c, 2));
            if (k.equals("=")) lp.columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 2);
            grid.addView(b, lp);
        }
        calcWindow.addView(grid);
        WindowManager.LayoutParams p = params(Math.max(0, width(c) / 2 - dp(c, 120)), dp(c, 120));
        windows.addView(calcWindow, p);
    }

    private static void closeCalc() {
        if (calcWindow != null) windows.removeView(calcWindow);
        calcWindow = null;
    }

    private static void closePanel() {
        if (panel != null) windows.removeView(panel);
        panel = null;
    }

    private static void removeAll() {
        if (bubble == null) return;
        closePanel();
        closeMenu();
        closeCalc();
        removeExtras();
        hideTarget();
        windows.removeView(bubble);
        bubble = null;
    }
}
