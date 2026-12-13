package org.somore100.srboli;

import android.app.Activity;
import android.media.MediaPlayer;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.MediaController;
import android.widget.TextView;
import android.widget.Toast;
import android.widget.VideoView;

import java.io.File;
import java.util.ArrayList;

/**
 * Full-screen player for the Video Player tool: plays the given files one after
 * another, with the system's own controls (play / pause, seek, previous, next).
 * Back returns to Srboli.
 */
public class VideoActivity extends Activity {
    /** Which of the "paths" to start with; set by the caller. */
    public static int startIndex = 0;

    private VideoView video;
    private TextView title;
    private ArrayList<String> paths;
    private int index = 0;
    private int resumeAt = 0;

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
        setContentView(root);

        final MediaController controls = new MediaController(this);
        controls.setAnchorView(root);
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
                if (resumeAt > 0) {
                    video.seekTo(resumeAt);
                    resumeAt = 0;
                }
                video.start();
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
        video.setVideoPath(path);
    }

    @Override
    protected void onPause() {
        if (video != null) {
            resumeAt = video.getCurrentPosition();
            video.pause();
        }
        super.onPause();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putInt("index", index);
        out.putInt("position", resumeAt);
    }
}
