// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.media.MediaMuxer;
import android.media.MediaRecorder;
import android.media.projection.MediaProjection;
import android.view.Surface;

import java.io.File;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.List;

/** Instant replay: the screen is encoded all the time into short pieces in the cache, old
 *  pieces are thrown away, and save() makes an MP4 out of the last seconds. Nothing is
 *  kept once it is stopped. */
class ScreenReplay {
    private static final long PIECE_US = 10000000L;
    private static final int RATE = 44100;

    private static class Sample {
        long offset, pts;
        int size, flags;
        boolean audio;
    }

    private static class Piece {
        File file;
        FileOutputStream out;
        long first, length;
        final List<Sample> samples = new ArrayList<Sample>();
    }

    private final Object lock = new Object();
    private final List<Piece> pieces = new ArrayList<Piece>();
    private final File folder;
    private final long keepUs;
    private int saving, number;
    private volatile boolean running;
    private MediaFormat videoFormat, audioFormat;
    private MediaCodec video, audio;
    private AudioRecord microphone;
    private Surface surface;
    private VirtualDisplay display;
    private Thread videoThread, audioThread;

    ScreenReplay(File folder, int keepSeconds) {
        this.folder = folder;
        this.keepUs = keepSeconds * 1000000L;
    }

    /** One capture per permission: a size the encoder refuses is retried before the display. */
    void start(MediaProjection projection, int screenWidth, int screenHeight, int dpi, boolean sound)
            throws Exception {
        folder.mkdirs();
        File[] old = folder.listFiles();                 // left behind if the app was killed
        if (old != null) for (File f : old) f.delete();
        int width = 0, height = 0;
        Exception failed = null;
        for (int longest : new int[] {1280, 960}) {
            float scale = Math.min(1f, (float) longest / Math.max(screenWidth, screenHeight));
            width = Math.round(screenWidth * scale) / 16 * 16;
            height = Math.round(screenHeight * scale) / 16 * 16;
            try {
                MediaFormat f = MediaFormat.createVideoFormat("video/avc", width, height);
                f.setInteger(MediaFormat.KEY_COLOR_FORMAT,
                        MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
                f.setInteger(MediaFormat.KEY_BIT_RATE, 6000000);
                f.setInteger(MediaFormat.KEY_FRAME_RATE, 30);
                f.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1);
                f.setLong(MediaFormat.KEY_REPEAT_PREVIOUS_FRAME_AFTER, 100000L);   // still screens
                video = MediaCodec.createEncoderByType("video/avc");
                video.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
                surface = video.createInputSurface();
                video.start();
                failed = null;
                break;
            } catch (Exception e) {
                failed = e;
                if (video != null) video.release();
                video = null;
            }
        }
        if (failed != null) throw failed;
        if (sound) openMicrophone();
        running = true;
        display = projection.createVirtualDisplay("Srboli replay", width, height, dpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, surface, null, null);
        videoThread = new Thread() {
            public void run() {
                MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
                while (running) drain(video, info, false, 10000);
            }
        };
        videoThread.start();
        if (audio != null) {
            audioThread = new Thread() {
                public void run() { listen(); }
            };
            audioThread.start();
        }
    }

    private void openMicrophone() throws Exception {
        MediaFormat f = MediaFormat.createAudioFormat("audio/mp4a-latm", RATE, 1);
        f.setInteger(MediaFormat.KEY_AAC_PROFILE, MediaCodecInfo.CodecProfileLevel.AACObjectLC);
        f.setInteger(MediaFormat.KEY_BIT_RATE, 128000);
        f.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 16384);
        audio = MediaCodec.createEncoderByType("audio/mp4a-latm");
        audio.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
        audio.start();
        int room = Math.max(16384, 4 * AudioRecord.getMinBufferSize(RATE,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT));
        microphone = new AudioRecord(MediaRecorder.AudioSource.MIC, RATE,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, room);
        microphone.startRecording();
    }

    private void listen() {
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        byte[] block = new byte[4096];
        long last = 0;
        while (running) {
            int got = microphone.read(block, 0, block.length);
            if (got <= 0) break;
            int in = audio.dequeueInputBuffer(10000);
            if (in >= 0) {
                ByteBuffer b = audio.getInputBuffer(in);
                b.clear();
                b.put(block, 0, got);
                // the same clock as the screen's frames
                long pts = System.nanoTime() / 1000 - got * 500000L / RATE;
                last = Math.max(last + 1, pts);
                audio.queueInputBuffer(in, 0, got, last, 0);
            }
            drain(audio, info, true, 0);
        }
    }

    private void drain(MediaCodec codec, MediaCodec.BufferInfo info, boolean sound, long wait) {
        try {
            int out = codec.dequeueOutputBuffer(info, wait);
            while (out != MediaCodec.INFO_TRY_AGAIN_LATER) {
                if (out == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    synchronized (lock) {
                        if (sound) audioFormat = codec.getOutputFormat();
                        else videoFormat = codec.getOutputFormat();
                    }
                } else if (out >= 0) {
                    if (info.size > 0 && (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0) {
                        ByteBuffer b = codec.getOutputBuffer(out);
                        byte[] data = new byte[info.size];
                        b.position(info.offset);
                        b.get(data);
                        keep(data, info.presentationTimeUs, info.flags, sound);
                    }
                    codec.releaseOutputBuffer(out, false);
                }
                out = codec.dequeueOutputBuffer(info, 0);
            }
        } catch (Exception e) {                          // stopping, or a full disk
            running = false;
        }
    }

    private void keep(byte[] data, long pts, int flags, boolean sound) throws IOException {
        synchronized (lock) {
            Piece now = pieces.isEmpty() ? null : pieces.get(pieces.size() - 1);
            boolean key = !sound && (flags & MediaCodec.BUFFER_FLAG_KEY_FRAME) != 0;
            if (key && (now == null || pts - now.first >= PIECE_US)) {   // pieces start on a key frame
                if (now != null) now.out.close();
                now = new Piece();
                now.file = new File(folder, "piece" + number++);
                now.out = new FileOutputStream(now.file);
                now.first = pts;
                pieces.add(now);
                while (saving == 0 && pieces.size() > 1 && pieces.get(1).first <= pts - keepUs) {
                    pieces.remove(0).file.delete();
                }
            }
            if (now == null) return;                     // before the first key frame
            Sample s = new Sample();
            s.offset = now.length;
            s.size = data.length;
            s.pts = pts;
            s.flags = flags;
            s.audio = sound;
            now.out.write(data);
            now.length += data.length;
            now.samples.add(s);
        }
    }

    /** Writes the last `seconds` as an MP4. Slow: never call it on the main thread. */
    boolean save(FileDescriptor to, int seconds) throws IOException {
        List<File> files = new ArrayList<File>();
        List<Sample> samples = new ArrayList<Sample>();
        MediaFormat picture, sound;
        long from = 0;
        synchronized (lock) {
            long latest = 0;
            for (Piece p : pieces) {
                for (Sample s : p.samples) if (!s.audio) latest = Math.max(latest, s.pts);
            }
            boolean found = false;
            for (Piece p : pieces) {                     // the last key frame early enough
                for (Sample s : p.samples) {
                    if (!s.audio && (s.flags & MediaCodec.BUFFER_FLAG_KEY_FRAME) != 0
                            && (!found || s.pts <= latest - seconds * 1000000L)) {
                        from = s.pts;
                        found = true;
                    }
                }
            }
            if (!found || videoFormat == null) return false;
            for (Piece p : pieces) {
                for (Sample s : p.samples) {
                    if (s.pts >= from) {
                        files.add(p.file);
                        samples.add(s);
                    }
                }
            }
            picture = videoFormat;
            sound = audioFormat;
            saving++;
        }
        MediaMuxer muxer = null;
        RandomAccessFile in = null;
        File open = null;
        try {
            muxer = new MediaMuxer(to, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
            int videoTrack = muxer.addTrack(picture);
            int audioTrack = sound == null ? -1 : muxer.addTrack(sound);
            muxer.start();
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            long lastVideo = -1, lastAudio = -1;
            for (int i = 0; i < samples.size(); i++) {
                Sample s = samples.get(i);
                if (s.audio && audioTrack < 0) continue;
                if (files.get(i) != open) {
                    if (in != null) in.close();
                    open = files.get(i);
                    in = new RandomAccessFile(open, "r");
                }
                byte[] data = new byte[s.size];
                in.seek(s.offset);
                in.readFully(data);
                long pts = s.pts - from;
                if (s.audio) lastAudio = pts = Math.max(pts, lastAudio + 1);
                else lastVideo = pts = Math.max(pts, lastVideo + 1);
                info.set(0, s.size, pts, s.flags);
                muxer.writeSampleData(s.audio ? audioTrack : videoTrack, ByteBuffer.wrap(data), info);
            }
            muxer.stop();
            return true;
        } finally {
            if (muxer != null) muxer.release();
            if (in != null) in.close();
            synchronized (lock) {
                saving--;
                if (saving == 0 && !running) clear();
            }
        }
    }

    private void clear() {
        for (Piece p : pieces) {
            try {
                p.out.close();
            } catch (IOException e) {
                // already closed
            }
            p.file.delete();
        }
        pieces.clear();
    }

    void stop() {
        running = false;
        try {
            if (microphone != null) microphone.stop();
            if (videoThread != null) videoThread.join(2000);
            if (audioThread != null) audioThread.join(2000);
        } catch (Exception e) {
            // going away anyway
        }
        if (display != null) display.release();
        for (MediaCodec c : new MediaCodec[] {video, audio}) {
            if (c != null) c.release();
        }
        if (surface != null) surface.release();
        if (microphone != null) microphone.release();
        synchronized (lock) {
            if (saving == 0) clear();
        }
    }
}
