import com.livesub.mobile.TimeStretchNormalizer;

import java.io.ByteArrayOutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Arrays;

/** Standalone checks for TimeStretchNormalizer (no Android dependencies). */
public final class TimeStretchCheck {
    private static final int RATE = 16000;

    public static void main(String[] args) throws Exception {
        if (args.length == 4 && "raw".equals(args[0])) {
            float speed = Float.parseFloat(args[1]);
            byte[] input = Files.readAllBytes(Paths.get(args[2]));
            byte[] output = convert(input, speed, 1600 * 2);
            Files.write(Paths.get(args[3]), output);
            System.out.printf("raw speed=%.2f inputSamples=%d outputSamples=%d%n",
                    speed, input.length / 2, output.length / 2);
            return;
        }
        boolean ok = true;
        int sourceSamples = RATE * 3;
        byte[] sine = sinePcm(440.0, sourceSamples, 12000);
        for (float speed : new float[]{1.0f, 1.25f, 1.5f, 1.75f, 2.0f, 2.5f, 3.0f}) {
            int chunkBytes = 1600 * 2; // 100 ms at 16 kHz mono
            byte[] output = convert(sine, speed, chunkBytes);
            int samples = output.length / 2;
            int expected = Math.round(sourceSamples * speed);
            double frequency = estimateFrequency(output, RATE);
            double rms = rms(output);
            boolean lengthOk = Math.abs(samples - expected) <= 2;
            boolean pitchOk = speed == 1.0f || Math.abs(frequency - 440.0) < 25.0;
            boolean rmsOk = rms > 12000 * 0.65 && rms < 12000 * 0.78;
            System.out.printf("speed=%.2f samples=%d expected=%d freq=%.1fHz rms=%.0f length=%s pitch=%s rms=%s%n",
                    speed, samples, expected, frequency, rms,
                    lengthOk ? "OK" : "BAD", pitchOk ? "OK" : "BAD", rmsOk ? "OK" : "BAD");
            ok &= lengthOk && pitchOk && rmsOk;
        }

        for (float speed : new float[]{1.25f, 1.5f, 2.0f, 3.0f}) {
            byte[] output = convert(sine, speed, 333 * 2);
            int samples = output.length / 2;
            int expected = Math.round(sourceSamples * speed);
            boolean okLength = Math.abs(samples - expected) <= 2;
            System.out.printf("odd-chunk speed=%.2f samples=%d expected=%d %s%n",
                    speed, samples, expected, okLength ? "OK" : "BAD");
            ok &= okLength;
        }

        byte[] silence = new byte[32000 * 2];
        byte[] silentOutput = convert(silence, 2.0f, 3200);
        boolean silentOk = silentOutput.length == silence.length * 2 && rms(silentOutput) == 0.0;
        System.out.println("silence length=" + silentOutput.length / 2 + " " + (silentOk ? "OK" : "BAD"));
        ok &= silentOk;

        // Two short media bursts should not trigger an exception or lose exact output length.
        byte[] burst = new byte[1000];
        TimeStretchNormalizer normalizer = new TimeStretchNormalizer(2.0f);
        ByteArrayOutputStream all = new ByteArrayOutputStream();
        all.write(normalizer.process(burst, burst.length));
        all.write(normalizer.process(null, 0));
        all.write(normalizer.process(burst, 7));
        all.write(normalizer.process(burst, burst.length));
        all.write(normalizer.flush());
        all.write(normalizer.flush());
        int burstSamples = all.size() / 2;
        int burstExpected = Math.round((1000 / 2 + 7 / 2 + 1000 / 2) * 2.0f);
        boolean burstOk = all.size() % 2 == 0 && Math.abs(burstSamples - burstExpected) <= 2;
        System.out.println("burst samples=" + burstSamples + " expected=" + burstExpected
                + " bytes=" + all.size() + " " + (burstOk ? "OK" : "BAD"));
        ok &= burstOk;

        if (!ok) {
            throw new SystemExitException(1);
        }
        System.out.println("TIME_STRETCH_ALL_OK");
    }

    private static byte[] convert(byte[] input, float speed, int chunkBytes) {
        TimeStretchNormalizer normalizer = new TimeStretchNormalizer(speed);
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        for (int offset = 0; offset < input.length; offset += chunkBytes) {
            int length = Math.min(chunkBytes, input.length - offset);
            byte[] part = normalizer.process(Arrays.copyOfRange(input, offset, offset + length), length);
            output.write(part, 0, part.length);
        }
        byte[] tail = normalizer.flush();
        output.write(tail, 0, tail.length);
        return output.toByteArray();
    }

    private static byte[] sinePcm(double frequency, int samples, double amplitude) {
        byte[] output = new byte[samples * 2];
        for (int i = 0; i < samples; i++) {
            short value = (short) Math.round(amplitude * Math.sin(2.0 * Math.PI * frequency * i / RATE));
            output[i * 2] = (byte) (value & 0xFF);
            output[i * 2 + 1] = (byte) ((value >> 8) & 0xFF);
        }
        return output;
    }

    private static double estimateFrequency(byte[] pcm, int rate) {
        int samples = pcm.length / 2;
        int from = Math.min(samples / 4, 4000);
        int to = Math.min(samples - samples / 4, samples - 1);
        int crossings = 0;
        int previous = 0;
        for (int i = from; i < to; i++) {
            short value = (short) ((pcm[i * 2] & 0xFF) | (pcm[i * 2 + 1] << 8));
            if (i == from) {
                previous = value;
                continue;
            }
            if (previous <= 0 && value > 0) {
                crossings++;
            }
            previous = value;
        }
        double seconds = (to - from) / (double) rate;
        return crossings / seconds;
    }

    private static double rms(byte[] pcm) {
        int samples = pcm.length / 2;
        if (samples == 0) {
            return 0.0;
        }
        double sum = 0.0;
        for (int i = 0; i < samples; i++) {
            short value = (short) ((pcm[i * 2] & 0xFF) | (pcm[i * 2 + 1] << 8));
            sum += (double) value * value;
        }
        return Math.sqrt(sum / samples);
    }

    private static final class SystemExitException extends RuntimeException {
        SystemExitException(int code) {
            super("exit " + code);
        }
    }
}
