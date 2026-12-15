package com.livesub.mobile;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioPlaybackCaptureConfiguration;
import android.media.AudioRecord;
import android.media.Image;
import android.media.ImageReader;
import android.media.MediaRecorder;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import org.vosk.Model;
import org.vosk.Recognizer;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Locale;

/**
 * 前台字幕服务：系统声音（MediaProjection + AudioPlaybackCapture）或麦克风
 * → 16 kHz 单声道 PCM →（可选）倍速适配 WSOLA 还原到 1x → 本地 Vosk 流式识别
 * → 悬浮字幕与历史记录。
 */
public class SubtitleService extends Service {
    public static final String ACTION_START = "com.livesub.mobile.action.START";
    public static final String ACTION_STOP = "com.livesub.mobile.action.STOP";
    public static final String EXTRA_MODE = "mode";
    public static final String EXTRA_RESULT_CODE = "result_code";
    public static final String EXTRA_RESULT_DATA = "result_data";
    public static final String EXTRA_SPEED = "speed_percent";
    public static final String MODE_SYSTEM = "system";
    public static final String MODE_MIC = "mic";
    public static final String BROADCAST_UPDATE = "com.livesub.mobile.UPDATE";

    private static final String CHANNEL_ID = "livesub_caption";
    private static final int NOTIF_ID = 4101;
    private static final int SAMPLE_RATE = 16000;
    private static final int CHUNK_BYTES = 3200;       // 100 ms, 16 kHz mono PCM16
    private static final int CHUNK_BYTES_48K = 19200;  // 100 ms, 48 kHz stereo PCM16

    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private OverlayController overlay;
    private MediaProjection.Callback projectionCallback;

    private volatile boolean stopRequested = false;
    private volatile boolean finishing = false;
    private Thread worker;
    private String currentMode = MODE_MIC;
    private int speedPercent = 100;
    private boolean resample48k = false;

    private volatile AudioRecord audioRecord;
    private TimeStretchNormalizer normalizer;
    private MediaProjection mediaProjection;
    private VirtualDisplay virtualDisplay;
    private ImageReader imageReader;
    private Model model;
    private Recognizer recognizer;

    @Override
    public void onCreate() {
        super.onCreate();
        TranscriptStore.load(getApplicationContext());
        overlay = new OverlayController(this);
        projectionCallback = new MediaProjection.Callback() {
            @Override
            public void onStop() {
                stopRequested = true;
                haltAudioRecord();
            }
        };
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) {
            return START_NOT_STICKY;
        }
        String action = intent.getAction();
        if (ACTION_STOP.equals(action)) {
            requestStop();
            return START_NOT_STICKY;
        }
        if (!ACTION_START.equals(action)) {
            return START_NOT_STICKY;
        }
        if (TranscriptStore.running || (worker != null && worker.isAlive())) {
            return START_NOT_STICKY;
        }

        currentMode = MODE_SYSTEM.equals(intent.getStringExtra(EXTRA_MODE)) ? MODE_SYSTEM : MODE_MIC;
        speedPercent = Math.max(100, Math.min(300, intent.getIntExtra(EXTRA_SPEED, 100)));
        int resultCode = intent.getIntExtra(EXTRA_RESULT_CODE, Activity.RESULT_CANCELED);
        Intent resultData;
        if (Build.VERSION.SDK_INT >= 33) {
            resultData = intent.getParcelableExtra(EXTRA_RESULT_DATA, Intent.class);
        } else {
            //noinspection deprecation
            resultData = intent.getParcelableExtra(EXTRA_RESULT_DATA);
        }

        stopRequested = false;
        finishing = false;
        TranscriptStore.running = true;
        TranscriptStore.mode = currentMode;
        TranscriptStore.partial = "";
        TranscriptStore.status = (MODE_SYSTEM.equals(currentMode) ? "正在准备系统声音字幕…" : "正在准备麦克风字幕…")
                + (speedPercent > 100 ? " · 倍速适配 " + speedLabel(speedPercent) : "");
        broadcastUpdate();

        try {
            startForegroundCompat();
            if (MODE_SYSTEM.equals(currentMode)) {
                setupProjection(resultCode, resultData);
            }
            overlay.showWaiting();
            worker = new Thread(new Runnable() {
                @Override
                public void run() {
                    runRecognition();
                }
            }, "livesub-asr");
            worker.setDaemon(true);
            worker.start();
        } catch (Throwable error) {
            finalizeOnMain(friendlyError(error));
        }
        return START_NOT_STICKY;
    }

    private void startForegroundCompat() {
        Notification notification = buildNotification();
        if (Build.VERSION.SDK_INT >= 29) {
            int type = android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE;
            if (MODE_SYSTEM.equals(currentMode)) {
                type |= android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION;
            }
            startForeground(NOTIF_ID, notification, type);
        } else {
            startForeground(NOTIF_ID, notification);
        }
    }

    private Notification buildNotification() {
        Intent openIntent = new Intent(this, MainActivity.class);
        openIntent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent contentIntent = PendingIntent.getActivity(
                this, 1, openIntent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        Intent stopIntent = new Intent(this, SubtitleService.class).setAction(ACTION_STOP);
        PendingIntent stopPending = PendingIntent.getService(
                this, 2, stopIntent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        Notification.Action stopAction = new Notification.Action.Builder(
                android.R.drawable.ic_menu_close_clear_cancel, "停止字幕", stopPending).build();

        String speedSuffix = speedPercent > 100 ? " · 倍速适配 " + speedLabel(speedPercent) : "";
        String content = (MODE_SYSTEM.equals(currentMode) ? "正在识别系统声音" : "正在识别麦克风")
                + speedSuffix + " · 点按返回应用";
        return new Notification.Builder(this, CHANNEL_ID)
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setContentTitle("LiveSub 实时字幕")
                .setContentText(content)
                .setContentIntent(contentIntent)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setCategory(Notification.CATEGORY_SERVICE)
                .addAction(stopAction)
                .build();
    }

    private void createNotificationChannel() {
        NotificationManager manager = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (manager == null) {
            return;
        }
        NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID, "实时字幕", NotificationManager.IMPORTANCE_LOW);
        channel.setDescription("LiveSub 正在持续识别声音并显示悬浮字幕");
        channel.setShowBadge(false);
        manager.createNotificationChannel(channel);
    }

    private void setupProjection(int resultCode, Intent resultData) {
        if (Build.VERSION.SDK_INT < 29) {
            throw new IllegalStateException("系统声音字幕需要 Android 10 及以上，请改用麦克风模式");
        }
        if (resultCode != Activity.RESULT_OK || resultData == null) {
            throw new IllegalStateException("没有拿到屏幕录制授权，请重试");
        }
        MediaProjectionManager manager = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        if (manager == null) {
            throw new IllegalStateException("系统没有提供屏幕录制服务");
        }
        mediaProjection = manager.getMediaProjection(resultCode, resultData);
        if (mediaProjection == null) {
            throw new IllegalStateException("系统没有提供录屏通道，请重试或改用麦克风模式");
        }
        // Android 14 要求先注册回调，再调用 createVirtualDisplay()。
        mediaProjection.registerCallback(projectionCallback, mainHandler);
        imageReader = ImageReader.newInstance(64, 64, PixelFormat.RGBA_8888, 2);
        imageReader.setOnImageAvailableListener(new ImageReader.OnImageAvailableListener() {
            @Override
            public void onImageAvailable(ImageReader reader) {
                try {
                    Image image = reader.acquireLatestImage();
                    if (image != null) {
                        image.close();
                    }
                } catch (Exception ignored) {
                    // 虚拟画面内容用不到，只要排空缓冲即可。
                }
            }
        }, mainHandler);
        virtualDisplay = mediaProjection.createVirtualDisplay(
                "LiveSub-Capture", 64, 64, 160,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                imageReader.getSurface(), null, null);
        if (virtualDisplay == null) {
            throw new IllegalStateException("初始化系统声音通道失败，请重试或改用麦克风模式");
        }
    }

    private void runRecognition() {
        Throwable failure = null;
        try {
            setStatus("正在加载离线语音模型…");
            File modelDir = ensureModel();
            if (stopRequested) {
                return;
            }
            model = new Model(modelDir.getAbsolutePath());
            recognizer = new Recognizer(model, SAMPLE_RATE);
            if (stopRequested) {
                return;
            }
            float speed = speedPercent / 100f;
            normalizer = TimeStretchNormalizer.isEnabled(speed) ? new TimeStretchNormalizer(speed) : null;
            startAudioCapture();
            String activeStatus = MODE_SYSTEM.equals(currentMode) ? "正在配字幕 · 系统声音" : "正在配字幕 · 麦克风";
            if (normalizer != null) {
                activeStatus += " · 倍速适配 " + speedLabel(speedPercent);
            }
            setStatus(activeStatus);
            overlay.showWaiting();

            byte[] buffer = new byte[resample48k ? CHUNK_BYTES_48K : CHUNK_BYTES];
            String lastPartial = "";
            while (!stopRequested) {
                int read = audioRecord.read(buffer, 0, buffer.length);
                if (read < 0) {
                    if (stopRequested) {
                        break;
                    }
                    throw new IllegalStateException("录音读取失败（错误 " + read + "）");
                }
                if (read == 0) {
                    continue;
                }
                byte[] feed = buffer;
                int length = read;
                if (resample48k) {
                    feed = resample48kStereoTo16kMono(buffer, read);
                    length = feed.length;
                    if (length == 0) {
                        continue;
                    }
                }
                if (normalizer != null) {
                    feed = normalizer.process(feed, length);
                    length = feed.length;
                    if (length == 0) {
                        continue;
                    }
                }
                boolean endOfSpeech = recognizer.acceptWaveForm(feed, length);
                lastPartial = handleRecognitionUpdate(endOfSpeech, lastPartial);
            }
            if (normalizer != null && recognizer != null) {
                byte[] tailAudio = normalizer.flush();
                if (tailAudio.length > 0) {
                    boolean endOfSpeech = recognizer.acceptWaveForm(tailAudio, tailAudio.length);
                    lastPartial = handleRecognitionUpdate(endOfSpeech, lastPartial);
                }
            }
            try {
                String tail = TextClean.finalizeText(TextClean.extract(recognizer.getFinalResult(), "text"));
                if (!tail.isEmpty()) {
                    publishFinal(tail);
                }
            } catch (Throwable ignored) {
                // 停止时冲刷最后一句失败可以忽略。
            }
        } catch (Throwable error) {
            failure = error;
        } finally {
            cleanupRecognition();
            finalizeOnMain(failure == null ? null : friendlyError(failure));
        }
    }

    private String handleRecognitionUpdate(boolean endOfSpeech, String lastPartial) {
        if (endOfSpeech) {
            String finalText = TextClean.finalizeText(TextClean.extract(recognizer.getResult(), "text"));
            if (!finalText.isEmpty()) {
                publishFinal(finalText);
            } else {
                overlay.showWaiting();
            }
            return "";
        }
        String partial = TextClean.joinTokens(
                TextClean.extract(recognizer.getPartialResult(), "partial"));
        if (!partial.isEmpty() && !partial.equals(lastPartial)) {
            publishPartial(partial);
            return partial;
        }
        return lastPartial;
    }

    private void startAudioCapture() {
        AudioRecord record = buildAudioRecord(SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO);
        if (record != null && tryStartRecord(record)) {
            audioRecord = record;
            resample48k = false;
            return;
        }
        releaseRecord(record);

        record = buildAudioRecord(48000, AudioFormat.CHANNEL_IN_STEREO);
        if (record != null && tryStartRecord(record)) {
            audioRecord = record;
            resample48k = true;
            return;
        }
        releaseRecord(record);
        if (MODE_SYSTEM.equals(currentMode)) {
            throw new IllegalStateException("启动系统音频采集失败，请确认系统为 Android 10 以上并允许录屏，或改用麦克风模式");
        }
        throw new IllegalStateException("启动麦克风录音失败，请确认已授予麦克风权限");
    }

    private boolean tryStartRecord(AudioRecord record) {
        try {
            record.startRecording();
            return record.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING;
        } catch (Throwable ignored) {
            return false;
        }
    }

    private void releaseRecord(AudioRecord record) {
        if (record == null) {
            return;
        }
        try {
            record.release();
        } catch (Throwable ignored) {
            // 忽略释放异常。
        }
    }

    private AudioRecord buildAudioRecord(int rate, int channelMask) {
        try {
            AudioFormat format = new AudioFormat.Builder()
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setSampleRate(rate)
                    .setChannelMask(channelMask)
                    .build();
            int minimum = AudioRecord.getMinBufferSize(rate, channelMask, AudioFormat.ENCODING_PCM_16BIT);
            int channels = channelMask == AudioFormat.CHANNEL_IN_STEREO ? 2 : 1;
            int twoSeconds = rate * channels * 2 * 2;
            int bufferSize = Math.max(minimum > 0 ? minimum * 4 : 0, twoSeconds);
            AudioRecord.Builder builder = new AudioRecord.Builder()
                    .setAudioFormat(format)
                    .setBufferSizeInBytes(bufferSize);
            if (MODE_SYSTEM.equals(currentMode)) {
                if (Build.VERSION.SDK_INT < 29 || mediaProjection == null) {
                    return null;
                }
                AudioPlaybackCaptureConfiguration captureConfig =
                        new AudioPlaybackCaptureConfiguration.Builder(mediaProjection)
                                .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                                .addMatchingUsage(AudioAttributes.USAGE_GAME)
                                .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN)
                                .build();
                builder.setAudioPlaybackCaptureConfig(captureConfig);
            } else {
                builder.setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION);
            }
            AudioRecord record = builder.build();
            if (record.getState() != AudioRecord.STATE_INITIALIZED) {
                releaseRecord(record);
                return null;
            }
            return record;
        } catch (Throwable ignored) {
            return null;
        }
    }

    /** 48 kHz 立体声 PCM16 → 16 kHz 单声道 PCM16（每 3 帧取平均后做左右声道平均）。 */
    private static byte[] resample48kStereoTo16kMono(byte[] data, int length) {
        int frames = length / 4;
        if (frames < 3) {
            return new byte[0];
        }
        int outFrames = frames / 3;
        byte[] out = new byte[outFrames * 2];
        int outIndex = 0;
        for (int frame = 0; frame < outFrames; frame++) {
            int sum = 0;
            for (int k = 0; k < 3; k++) {
                int index = (frame * 3 + k) * 4;
                short left = (short) ((data[index] & 0xFF) | ((data[index + 1] & 0xFF) << 8));
                short right = (short) ((data[index + 2] & 0xFF) | ((data[index + 3] & 0xFF) << 8));
                sum += (left + right) / 2;
            }
            int value = sum / 3;
            out[outIndex++] = (byte) (value & 0xFF);
            out[outIndex++] = (byte) ((value >> 8) & 0xFF);
        }
        return out;
    }

    private File ensureModel() throws IOException {
        File target = new File(getFilesDir(), "vosk-model-cn");
        if (new File(target, ".copy-ok").exists()) {
            return target;
        }
        deleteRecursive(target);
        if (!target.mkdirs() && !target.exists()) {
            throw new IOException("创建离线模型目录失败");
        }
        copyAssetDir("model-cn", target);
        File marker = new File(target, ".copy-ok");
        if (!marker.createNewFile() && !marker.exists()) {
            throw new IOException("写入离线模型标记失败");
        }
        return target;
    }

    private void copyAssetDir(String assetPath, File destination) throws IOException {
        String[] children = getAssets().list(assetPath);
        if (children == null || children.length == 0) {
            try (InputStream input = getAssets().open(assetPath);
                 OutputStream output = new FileOutputStream(destination)) {
                byte[] buffer = new byte[64 * 1024];
                int count;
                while ((count = input.read(buffer)) > 0) {
                    output.write(buffer, 0, count);
                }
            }
            return;
        }
        if (!destination.exists() && !destination.mkdirs()) {
            throw new IOException("无法创建目录：" + destination.getName());
        }
        for (String child : children) {
            copyAssetDir(assetPath + "/" + child, new File(destination, child));
        }
    }

    private static void deleteRecursive(File file) {
        if (file == null || !file.exists()) {
            return;
        }
        File[] children = file.listFiles();
        if (children != null) {
            for (File child : children) {
                deleteRecursive(child);
            }
        }
        //noinspection ResultOfMethodCallIgnored
        file.delete();
    }

    private void setStatus(String status) {
        TranscriptStore.status = status;
        broadcastUpdate();
    }

    private void publishPartial(String text) {
        TranscriptStore.partial = text;
        overlay.setCaption(text, false);
        broadcastUpdate();
    }

    private void publishFinal(String text) {
        TranscriptStore.addFinal(getApplicationContext(), text, currentMode);
        overlay.setCaption(text, true);
        broadcastUpdate();
    }

    private void broadcastUpdate() {
        Intent update = new Intent(BROADCAST_UPDATE);
        update.setPackage(getPackageName());
        sendBroadcast(update);
    }

    private void requestStop() {
        stopRequested = true;
        haltAudioRecord();
        TranscriptStore.status = "正在停止…";
        broadcastUpdate();
        if (worker == null) {
            finalizeOnMain(null);
        }
    }

    private void haltAudioRecord() {
        try {
            AudioRecord record = audioRecord;
            if (record != null && record.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) {
                record.stop();
            }
        } catch (Throwable ignored) {
            // 忽略跨线程停止录音时的异常，释放会在清理阶段补做。
        }
    }

    private static String speedLabel(int percent) {
        float value = percent / 100f;
        String text = String.format(Locale.US, "%.2f", value);
        while (text.endsWith("0")) {
            text = text.substring(0, text.length() - 1);
        }
        if (text.endsWith(".")) {
            text = text.substring(0, text.length() - 1);
        }
        return text + "×";
    }

    private void finalizeOnMain(final String error) {
        mainHandler.post(new Runnable() {
            @Override
            public void run() {
                if (finishing) {
                    return;
                }
                finishing = true;
                cleanupProjection();
                overlay.hide();
                TranscriptStore.running = false;
                TranscriptStore.mode = "";
                TranscriptStore.partial = "";
                if (error != null && !error.isEmpty()) {
                    TranscriptStore.status = error;
                } else {
                    int count = TranscriptStore.count();
                    TranscriptStore.status = count > 0 ? "已停止 · 本次共记录 " + count + " 条字幕" : "已停止";
                }
                worker = null;
                broadcastUpdate();
                try {
                    stopForeground(STOP_FOREGROUND_REMOVE);
                } catch (Throwable ignored) {
                    // 忽略停止前台通知时的异常。
                }
                stopSelf();
            }
        });
    }

    private synchronized void cleanupRecognition() {
        if (audioRecord != null) {
            try {
                if (audioRecord.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) {
                    audioRecord.stop();
                }
            } catch (Throwable ignored) {
                // 忽略停止录音异常。
            }
            releaseRecord(audioRecord);
            audioRecord = null;
        }
        if (recognizer != null) {
            try {
                recognizer.close();
            } catch (Throwable ignored) {
                // 忽略关闭识别器异常。
            }
            recognizer = null;
        }
        if (model != null) {
            try {
                model.close();
            } catch (Throwable ignored) {
                // 忽略关闭模型异常。
            }
            model = null;
        }
        normalizer = null;
    }

    private synchronized void cleanupProjection() {
        if (virtualDisplay != null) {
            try {
                virtualDisplay.release();
            } catch (Throwable ignored) {
                // 忽略释放虚拟显示异常。
            }
            virtualDisplay = null;
        }
        if (imageReader != null) {
            try {
                imageReader.close();
            } catch (Throwable ignored) {
                // 忽略关闭 ImageReader 异常。
            }
            imageReader = null;
        }
        if (mediaProjection != null) {
            try {
                if (projectionCallback != null) {
                    mediaProjection.unregisterCallback(projectionCallback);
                }
                mediaProjection.stop();
            } catch (Throwable ignored) {
                // 忽略停止投屏异常。
            }
            mediaProjection = null;
        }
    }

    private static String friendlyError(Throwable error) {
        String message = error.getMessage();
        if (message == null || message.trim().isEmpty()) {
            message = error.getClass().getSimpleName();
        }
        if (message.contains("Android 10") || message.contains("启动系统音频采集失败")
                || message.contains("启动麦克风录音失败") || message.contains("没有拿到屏幕录制授权")
                || message.contains("录屏") || message.contains("系统没有提供")) {
            return message;
        }
        if (error instanceof SecurityException || message.contains("RECORD_AUDIO")) {
            return "缺少录音权限，或系统不允许采集当前声音。请重新授权，或改用麦克风模式";
        }
        return "字幕中断：" + message + "。可重新开始，或改用麦克风模式";
    }

    @Override
    public void onDestroy() {
        stopRequested = true;
        cleanupRecognition();
        cleanupProjection();
        if (overlay != null) {
            overlay.destroy();
        }
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
