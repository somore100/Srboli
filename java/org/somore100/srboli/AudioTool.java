// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.media.MediaMuxer;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/**
 * The sound of a video or audio file, with what Android has built in (there is
 * no ffmpeg in the APK). Each method returns "" when it worked, else why not.
 */
public class AudioTool {
    /** The first sound track, selected; its format. */
    private static MediaFormat soundTrack(MediaExtractor in) throws IOException {
        for (int i = 0; i < in.getTrackCount(); i++) {
            MediaFormat f = in.getTrackFormat(i);
            String mime = f.getString(MediaFormat.KEY_MIME);
            if (mime != null && mime.startsWith("audio/")) {
                in.selectTrack(i);
                return f;
            }
        }
        throw new IOException("That file has no sound.");
    }

    /** AAC sound (nearly every phone video) copied into an .m4a, without re-encoding. */
    public static String toM4a(String src, String dst) {
        MediaExtractor in = new MediaExtractor();
        MediaMuxer out = null;
        try {
            in.setDataSource(src);
            MediaFormat f = soundTrack(in);
            if (!"audio/mp4a-latm".equals(f.getString(MediaFormat.KEY_MIME))) {
                return "Its sound is not AAC, so it cannot go into .m4a on a phone. Choose wav.";
            }
            out = new MediaMuxer(dst, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
            int track = out.addTrack(f);
            out.start();
            ByteBuffer buf = ByteBuffer.allocate(1 << 20);
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            while (true) {
                int n = in.readSampleData(buf, 0);
                if (n < 0) break;
                info.set(0, n, in.getSampleTime(), MediaCodec.BUFFER_FLAG_KEY_FRAME);
                out.writeSampleData(track, buf, info);
                in.advance();
            }
            out.stop();
            return "";
        } catch (Exception e) {
            return "Could not take the sound out: " + e.getMessage();
        } finally {
            if (out != null) {
                try {
                    out.release();
                } catch (Exception ignored) {
                }
            }
            in.release();
        }
    }

    /** Any sound Android can play, decoded into a 16-bit .wav. */
    public static String toWav(String src, String dst) {
        MediaExtractor in = new MediaExtractor();
        MediaCodec codec = null;
        RandomAccessFile out = null;
        try {
            in.setDataSource(src);
            MediaFormat f = soundTrack(in);
            int rate = f.getInteger(MediaFormat.KEY_SAMPLE_RATE);
            int channels = f.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
            codec = MediaCodec.createDecoderByType(f.getString(MediaFormat.KEY_MIME));
            codec.configure(f, null, null, 0);
            codec.start();
            out = new RandomAccessFile(new File(dst), "rw");
            out.setLength(0);
            out.seek(44);                          // the header is written last
            long written = 0;
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            boolean fed = false;
            int quiet = 0;
            while (quiet < 500) {
                if (!fed) {
                    int i = codec.dequeueInputBuffer(10000);
                    if (i >= 0) {
                        int n = in.readSampleData(codec.getInputBuffer(i), 0);
                        if (n < 0) {
                            codec.queueInputBuffer(i, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                            fed = true;
                        } else {
                            codec.queueInputBuffer(i, 0, n, in.getSampleTime(), 0);
                            in.advance();
                        }
                    }
                }
                int o = codec.dequeueOutputBuffer(info, 10000);
                if (o == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    rate = codec.getOutputFormat().getInteger(MediaFormat.KEY_SAMPLE_RATE);
                    channels = codec.getOutputFormat().getInteger(MediaFormat.KEY_CHANNEL_COUNT);
                } else if (o >= 0) {
                    ByteBuffer got = codec.getOutputBuffer(o);
                    byte[] bytes = new byte[info.size];
                    got.position(info.offset);
                    got.get(bytes);
                    out.write(bytes);
                    written += bytes.length;
                    codec.releaseOutputBuffer(o, false);
                    quiet = 0;
                    if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) break;
                    if (written > 2000000000L) return "Too long for a wav file.";
                } else if (fed) {
                    quiet++;
                }
            }
            ByteBuffer h = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN);
            h.put("RIFF".getBytes()).putInt((int) (36 + written)).put("WAVEfmt ".getBytes());
            h.putInt(16).putShort((short) 1).putShort((short) channels).putInt(rate);
            h.putInt(rate * channels * 2).putShort((short) (channels * 2)).putShort((short) 16);
            h.put("data".getBytes()).putInt((int) written);
            out.seek(0);
            out.write(h.array());
            return "";
        } catch (Exception e) {
            return "Could not read the sound: " + e.getMessage();
        } finally {
            if (codec != null) {
                try {
                    codec.release();
                } catch (Exception ignored) {
                }
            }
            if (out != null) {
                try {
                    out.close();
                } catch (IOException ignored) {
                }
            }
            in.release();
        }
    }
}
