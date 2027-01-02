// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioPlaybackCaptureConfiguration;
import android.media.AudioRecord;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.media.MediaMuxer;
import android.media.MediaRecorder;
import android.media.projection.MediaProjection;
import android.os.Build;
import android.view.Surface;

import java.io.File;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.List;

/** Encodes the screen and its sound. Instant replay: all the time into short pieces in the
 *  cache, old pieces are thrown away, and save() makes an MP4 out of the last seconds; nothing
 *  is kept once it is stopped. A recording with the phone's own sound goes straight into one
 *  MP4 instead (MediaRecorder cannot take that sound). */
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
    private AudioRecord microphone, device;   // device: what the phone itself is playing

    /** A sample waiting for the file to know both formats. */
    private static class Held {
        byte[] data;
        long pts;
        int flags;
        boolean audio;
    }

    private final FileDescriptor output;      // a recording; null for replay
    private final List<Held> held = new ArrayList<Held>();
    private MediaMuxer live;
    private int videoTrack, audioTrack = -1;
    private long base = -1, lastVideo = -1, lastAudio = -1;
    private boolean wrote;
    private Surface surface;
    private VirtualDisplay display;
    private Thread videoThread, audioThread;

    ScreenReplay(File folder, int keepSeconds) {
        this.folder = folder;
        this.keepUs = keepSeconds * 1000000L;
        this.output = null;
    }

    /** A whole recording into `output`; stop() finishes the file. */
    ScreenReplay(FileDescriptor output) {
        this.folder = null;
        this.keepUs = 0;
        this.output = output;
    }

    /** One capture per permission: a size the encoder refuses is retried before the display. */
    void start(MediaProjection projection, int screenWidth, int screenHeight, int dpi, int sound)
            throws Exception {
        if (folder != null) folder.mkdirs();
        File[] old = folder == null ? null : folder.listFiles();   // left behind if the app was killed
        if (old != null) for (File f : old) f.delete();
        int width = 0, height = 0;
        Exception failed = null;
        for (int longest : output == null ? new int[] {1280, 960} : new int[] {1920, 1280}) {
            float scale = Math.min(1f, (float) longest / Math.max(screenWidth, screenHeight));
            width = Math.round(screenWidth * scale) / 16 * 16;
            height = Math.round(screenHeight * scale) / 16 * 16;
            try {
                MediaFormat f = MediaFormat.createVideoFormat("video/avc", width, height);
                f.setInteger(MediaFormat.KEY_COLOR_FORMAT,
                        MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
                f.setInteger(MediaFormat.KEY_BIT_RATE, output == null ? 6000000 : 8000000);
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
        if (sound != FloatingButton.SOUND_OFF) openSound(projection, sound);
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

    private void openSound(MediaProjection projection, int sound) throws Exception {
        MediaFormat f = MediaFormat.createAudioFormat("audio/mp4a-latm", RATE, 1);
        f.setInteger(MediaFormat.KEY_AAC_PROFILE, MediaCodecInfo.CodecProfileLevel.AACObjectLC);
        f.setInteger(MediaFormat.KEY_BIT_RATE, 128000);
        f.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 16384);
        audio = MediaCodec.createEncoderByType("audio/mp4a-latm");
        audio.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
        audio.start();
        int room = Math.max(16384, 4 * AudioRecord.getMinBufferSize(RATE,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT));
        if (sound == FloatingButton.SOUND_MIC || sound == FloatingButton.SOUND_BOTH) {
            microphone = new AudioRecord(MediaRecorder.AudioSource.MIC, RATE,
                    AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, room);
            microphone.startRecording();
        }
        if (Build.VERSION.SDK_INT >= 29
                && (sound == FloatingButton.SOUND_DEVICE || sound == FloatingButton.SOUND_BOTH)) {
            // music, videos and games; calls and apps that forbid it stay silent
            AudioPlaybackCaptureConfiguration what = new AudioPlaybackCaptureConfiguration.Builder(projection)
                    .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                    .addMatchingUsage(AudioAttributes.USAGE_GAME)
                    .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN)
                    .build();
            device = new AudioRecord.Builder()
                    .setAudioFormat(new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                            .setSampleRate(RATE).setChannelMask(AudioFormat.CHANNEL_IN_MONO).build())
                    .setBufferSizeInBytes(room)
                    .setAudioPlaybackCaptureConfig(what)
                    .build();
            device.startRecording();
        }
    }

    /** Adds the second source's 16-bit samples onto the first's, without wrapping round. */
    private static void mix(byte[] into, int length, byte[] from, int have) {
        for (int i = 0; i + 1 < length && i + 1 < have; i += 2) {
            int sum = (short) ((into[i] & 255) | (into[i + 1] << 8))
                    + (short) ((from[i] & 255) | (from[i + 1] << 8));
            sum = Math.max(-32768, Math.min(32767, sum));
            into[i] = (byte) sum;
            into[i + 1] = (byte) (sum >> 8);
        }
    }

    private void listen() {
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        byte[] block = new byte[4096];
        byte[] other = new byte[4096];
        AudioRecord first = microphone != null ? microphone : device;
        long last = 0;
        while (running) {
            int got = first.read(block, 0, block.length);
            if (got <= 0) break;
            if (first == microphone && device != null) {     // never waits for a quiet phone
                mix(block, got, other, device.read(other, 0, got, AudioRecord.READ_NON_BLOCKING));
            }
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
            if (output != null) {
                record(data, pts, flags, sound);
                return;
            }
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

    /** A recording's sample: held until the file can be started, then written. */
    private void record(byte[] data, long pts, int flags, boolean sound) throws IOException {
        Held h = new Held();
        h.data = data;
        h.pts = pts;
        h.flags = flags;
        h.audio = sound;
        if (live != null) {
            write(h);
            return;
        }
        held.add(h);
        // sound that has not arrived after three seconds is left out
        if (videoFormat != null && (audio == null || audioFormat != null
                || pts - held.get(0).pts > 3000000L)) startFile();
    }

    private void startFile() throws IOException {
        live = new MediaMuxer(output, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
        videoTrack = live.addTrack(videoFormat);
        audioTrack = audioFormat == null ? -1 : live.addTrack(audioFormat);
        live.start();
        for (Held h : held) if (!h.audio) { base = h.pts; break; }
        for (Held h : held) write(h);
        held.clear();
    }

    private void write(Held h) {
        if (base < 0 && !h.audio) base = h.pts;
        if (base < 0 || h.pts < base || (h.audio && audioTrack < 0)) return;
        long at = h.pts - base;
        if (h.audio) lastAudio = at = Math.max(at, lastAudio + 1);
        else lastVideo = at = Math.max(at, lastVideo + 1);
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        info.set(0, h.data.length, at, h.flags);
        live.writeSampleData(h.audio ? audioTrack : videoTrack, ByteBuffer.wrap(h.data), info);
        if (!h.audio) wrote = true;
    }

    /** Closes a recording's file; false if no picture got into it. */
    private boolean finishFile() {
        try {
            if (live == null && videoFormat != null && !held.isEmpty()) startFile();
            if (live != null) live.stop();
        } catch (Exception e) {
            wrote = false;
        }
        if (live != null) live.release();
        live = null;
        held.clear();
        return wrote;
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

    boolean stop() {
        running = false;
        try {
            if (microphone != null) microphone.stop();
            if (device != null) device.stop();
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
        if (device != null) device.release();
        synchronized (lock) {
            if (saving == 0) clear();
            return output != null && finishFile();
        }
    }
}
