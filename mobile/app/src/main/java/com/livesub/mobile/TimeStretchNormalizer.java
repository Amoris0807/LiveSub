package com.livesub.mobile;

import java.io.ByteArrayOutputStream;
import java.util.Arrays;

/**
 * 倍速音频适配器：把播放器倍速播放的 16 kHz 单声道 PCM16 还原到接近 1x 的语速，
 * 再交给 Vosk 识别。
 *
 * <p>Android 播放器变速时通常保持音调不变（时间拉伸），直接送进语音模型会因为
 * 音素时长过短而掉字。这里使用流式 WSOLA（Waveform Similarity Overlap-Add）：
 * 输出帧间隔固定 10 ms，输入帧在 ±5 ms 内搜索与上一帧自然延续最相似的相位，
 * 再做 50% 汉宁窗重叠相加。这样时长为原来的 speed 倍，而基频与共振峰不变。</p>
 *
 * <p>输入 2x 的音频时，每收到 100 ms 真实声音会产出约 200 ms 的“常速”音频并立即
 * 送进识别器；识别器端不需要额外的整句缓冲，字幕延迟不会随视频时长累积。
 * 音频按到达顺序流式处理，首帧仅等待 20 ms 输入。</p>
 */
public final class TimeStretchNormalizer {
    public static final int SAMPLE_RATE = 16000;
    public static final float MIN_SPEED = 1.0f;
    public static final float MAX_SPEED = 3.0f;
    public static final float ENABLE_THRESHOLD = 1.02f;

    private static final int HOP = 160;        // 10 ms synthesis hop at 16 kHz
    private static final int FRAME = HOP * 2;  // 20 ms Hann window, 50% overlap
    private static final int DELTA = 80;       // +/- 5 ms similarity search
    private static final float[] WINDOW_FIRST = new float[HOP];
    private static final float[] WINDOW_SECOND = new float[HOP];
    private static final byte[] EMPTY = new byte[0];

    static {
        for (int i = 0; i < HOP; i++) {
            float first = (float) (0.5 * (1.0 - Math.cos(2.0 * Math.PI * i / FRAME)));
            WINDOW_FIRST[i] = first;
            WINDOW_SECOND[i] = 1.0f - first;
        }
    }

    private final float speed;
    private final double inputStep;
    private final float[] tail = new float[HOP];

    private short[] input = new short[4096];
    private int inputLength = 0;
    private int inputBase = 0;
    private int totalInput = 0;
    private int frameIndex = 0;
    private int previousStart = -1;
    private boolean flushed = false;
    private int targetOutput = 0;

    public TimeStretchNormalizer(float speed) {
        this.speed = clampSpeed(speed);
        this.inputStep = HOP / (double) this.speed;
    }

    public static float clampSpeed(float speed) {
        if (Float.isNaN(speed)) {
            return MIN_SPEED;
        }
        return Math.max(MIN_SPEED, Math.min(MAX_SPEED, speed));
    }

    public static boolean isEnabled(float speed) {
        return speed > ENABLE_THRESHOLD;
    }

    public float getSpeed() {
        return speed;
    }

    /**
     * 追加一段 16 kHz 单声道 PCM16（小端序）音频，尽快返回已经换算好的常速音频。
     * 传入的字节数允许为奇数，末尾多余的 1 个字节会被忽略。
     */
    public synchronized byte[] process(byte[] pcm16, int length) {
        if (flushed) {
            throw new IllegalStateException("TimeStretchNormalizer has already been flushed");
        }
        if (pcm16 == null || length <= 0) {
            return EMPTY;
        }
        int usable = Math.min(length, pcm16.length) & ~1;
        if (usable <= 0) {
            return EMPTY;
        }
        if (speed <= 1.0001f) {
            return Arrays.copyOf(pcm16, usable);
        }
        appendInput(pcm16, usable);
        ByteArrayOutputStream output = new ByteArrayOutputStream((int) (usable * speed) + 64);
        processAvailable(output);
        compact();
        return output.toByteArray();
    }

    /** 冲刷最后不足一帧的输入。停止识别前调用一次。 */
    public synchronized byte[] flush() {
        if (flushed) {
            return EMPTY;
        }
        flushed = true;
        if (speed <= 1.0001f || totalInput == 0) {
            return EMPTY;
        }
        targetOutput = (int) Math.round(totalInput * speed);
        ByteArrayOutputStream output = new ByteArrayOutputStream(Math.max(0, targetOutput - frameIndex * HOP));
        processAvailable(output);
        return output.toByteArray();
    }

    public synchronized int getTotalInputSamples() {
        return totalInput;
    }

    private void appendInput(byte[] pcm16, int length) {
        int frames = length / 2;
        ensureInputCapacity(inputLength + frames);
        for (int i = 0; i < frames; i++) {
            int offset = i * 2;
            int lo = pcm16[offset] & 0xFF;
            int hi = pcm16[offset + 1] << 8;
            input[inputLength + i] = (short) (lo | hi);
        }
        inputLength += frames;
        totalInput += frames;
    }

    private void ensureInputCapacity(int required) {
        if (required <= input.length) {
            return;
        }
        int capacity = input.length;
        while (capacity < required) {
            capacity *= 2;
        }
        input = Arrays.copyOf(input, capacity);
    }

    private void processAvailable(ByteArrayOutputStream output) {
        while (true) {
            int nominal = (int) Math.round(frameIndex * inputStep);
            int outputStart = frameIndex * HOP;
            if (flushed) {
                if (outputStart >= targetOutput) {
                    break;
                }
            } else {
                // Need the whole search range plus one synthesis frame to be available.
                if (nominal + DELTA + FRAME > totalInput) {
                    break;
                }
            }
            int pMin = Math.max(0, nominal - DELTA);
            int pMax = nominal + DELTA;
            int chosen = chooseStart(pMin, pMax, nominal);

            for (int n = 0; n < HOP; n++) {
                int outPos = outputStart + n;
                if (flushed && outPos >= targetOutput) {
                    break;
                }
                float value = tail[n] + WINDOW_FIRST[n] * sample(chosen + n);
                writePcm16(output, value);
            }
            for (int n = 0; n < HOP; n++) {
                tail[n] = WINDOW_SECOND[n] * sample(chosen + HOP + n);
            }
            previousStart = chosen;
            frameIndex++;
        }
    }

    /**
     * 在 nominal±DELTA 范围寻找与上一帧自然延续最相似的帧起点。
     * 用归一化互相关，既避免追赶静音，也允许倍速输入时相对上一帧略早或略晚。
     */
    private int chooseStart(int pMin, int pMax, int nominal) {
        int fallback = Math.max(pMin, Math.min(nominal, pMax));
        if (previousStart < 0) {
            return fallback;
        }
        int referenceStart = previousStart + HOP;
        double referenceEnergy = 0.0;
        for (int n = 0; n < HOP; n++) {
            int value = sample(referenceStart + n);
            referenceEnergy += (double) value * value;
        }
        if (referenceEnergy < 1.0) {
            return fallback;
        }
        int bestStart = fallback;
        double bestScore = -Double.MAX_VALUE;
        for (int candidate = pMin; candidate <= pMax; candidate++) {
            double dot = 0.0;
            double energy = 0.0;
            for (int n = 0; n < HOP; n++) {
                int value = sample(candidate + n);
                int reference = sample(referenceStart + n);
                dot += (double) value * reference;
                energy += (double) value * value;
            }
            double score = dot / Math.sqrt(energy * referenceEnergy + 1.0);
            if (score > bestScore) {
                bestScore = score;
                bestStart = candidate;
            }
        }
        return bestStart;
    }

    private int sample(int absoluteIndex) {
        if (absoluteIndex < 0 || absoluteIndex >= totalInput) {
            return 0;
        }
        int index = absoluteIndex - inputBase;
        if (index < 0 || index >= inputLength) {
            return 0;
        }
        return input[index];
    }

    /** 丢掉后续帧和上一帧尾部都不再使用的旧输入，保持流式内存恒定。 */
    private void compact() {
        int nextNominal = (int) Math.round(frameIndex * inputStep);
        int keepFrom = Math.max(0, nextNominal - DELTA - 8);
        if (previousStart >= 0) {
            keepFrom = Math.min(keepFrom, previousStart + HOP - 8);
        }
        if (keepFrom <= inputBase) {
            return;
        }
        int drop = Math.min(keepFrom - inputBase, inputLength);
        if (drop > 0) {
            System.arraycopy(input, drop, input, 0, inputLength - drop);
            inputLength -= drop;
            inputBase += drop;
        }
        if (inputLength == 0) {
            inputBase = totalInput;
        }
    }

    private static void writePcm16(ByteArrayOutputStream output, float value) {
        int sample = Math.round(value);
        if (sample > Short.MAX_VALUE) {
            sample = Short.MAX_VALUE;
        } else if (sample < Short.MIN_VALUE) {
            sample = Short.MIN_VALUE;
        }
        output.write(sample & 0xFF);
        output.write((sample >> 8) & 0xFF);
    }
}
