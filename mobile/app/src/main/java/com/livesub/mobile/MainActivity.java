package com.livesub.mobile;

import android.Manifest;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.media.projection.MediaProjectionManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/** LiveSub 手机版主界面：启动/停止字幕、权限引导、字幕预览与历史记录。 */
public class MainActivity extends Activity {
    private static final int C_BG = 0xFF070B12;
    private static final int C_PANEL = 0xFF0E1624;
    private static final int C_FIELD = 0xFF0A111C;
    private static final int C_BORDER = 0xFF22314A;
    private static final int C_TEXT = 0xFFF1ECE2;
    private static final int C_MUTED = 0xFF8796AA;
    private static final int C_GOLD = 0xFFE8B24C;
    private static final int C_GOLD_LIGHT = 0xFFF7D993;
    private static final int C_TEAL = 0xFF5BD3C3;
    private static final int C_ROSE = 0xFFF07F8B;

    private static final int REQ_PERMISSIONS = 101;
    private static final int REQ_PROJECTION = 102;
    private static final String PREFS = "livesub_prefs";
    private static final String KEY_SPEED = "speed_percent";
    private static final int[] SPEED_OPTIONS = {100, 125, 150, 175, 200, 250, 300};

    private TextView statusPill;
    private TextView statusDetail;
    private TextView stageText;
    private TextView stageHint;
    private LinearLayout systemCard;
    private LinearLayout micCard;
    private TextView speedBadge;
    private final List<TextView> speedChips = new ArrayList<>();
    private int speedPercent = 100;
    private TextView stopButton;
    private TextView copyButton;
    private TextView shareButton;
    private TextView clearButton;
    private TextView historyCount;
    private LinearLayout historyList;

    private String pendingFlow;
    private boolean waitingOverlay;
    private String historySignature = "";

    private final BroadcastReceiver updateReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            refreshUi();
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(C_BG);
        getWindow().setNavigationBarColor(C_BG);
        TranscriptStore.load(this);
        speedPercent = getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_SPEED, 100);
        if (!isSpeedOption(speedPercent)) {
            speedPercent = 100;
        }
        setContentView(buildUi());
        refreshUi();
    }

    @Override
    protected void onStart() {
        super.onStart();
        IntentFilter filter = new IntentFilter(SubtitleService.BROADCAST_UPDATE);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(updateReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(updateReceiver, filter);
        }
        refreshUi();
    }

    @Override
    protected void onStop() {
        try {
            unregisterReceiver(updateReceiver);
        } catch (Exception ignored) {
            // 未注册时忽略。
        }
        super.onStop();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (waitingOverlay && pendingFlow != null && Settings.canDrawOverlays(this)) {
            waitingOverlay = false;
            String flow = pendingFlow;
            pendingFlow = null;
            beginFlow(flow);
        }
        refreshUi();
    }

    private View buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(C_BG);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(18), dp(18), dp(18), dp(28));
        scroll.addView(root, new ScrollView.LayoutParams(
                ScrollView.LayoutParams.MATCH_PARENT, ScrollView.LayoutParams.WRAP_CONTENT));

        // 品牌头部
        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setOrientation(LinearLayout.HORIZONTAL);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView brand = label("LiveSub", 34, C_GOLD, true);
        brand.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        titleRow.addView(brand);
        TextView version = label(" 手机版 v1.0.0 · 倍速适配", 12, C_MUTED, false);
        titleRow.addView(version);
        root.addView(titleRow);
        root.addView(label("让手机上正在播放的一切，都长出字幕。倍速看剧，也能跟上。", 13, C_MUTED, false));

        // 状态
        LinearLayout statusRow = new LinearLayout(this);
        statusRow.setOrientation(LinearLayout.HORIZONTAL);
        statusRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams statusParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        statusParams.topMargin = dp(14);
        statusPill = label("● 待机", 12, C_MUTED, true);
        statusPill.setPadding(dp(11), dp(6), dp(11), dp(6));
        statusPill.setBackground(rounded(0x1A223247, 20, 0x3322314A));
        statusDetail = label("", 12, C_MUTED, false);
        LinearLayout.LayoutParams detailParams = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        detailParams.leftMargin = dp(10);
        statusRow.addView(statusPill, statusParamsForWrap());
        statusRow.addView(statusDetail, detailParams);
        root.addView(statusRow, statusParams);

        // 实时字幕舞台
        LinearLayout stage = new LinearLayout(this);
        stage.setOrientation(LinearLayout.VERTICAL);
        stage.setPadding(dp(18), dp(16), dp(18), dp(14));
        stage.setBackground(rounded(C_PANEL, 20, C_BORDER));
        TextView kicker = label("●  实时字幕   /   LIVE CAPTION", 10, C_GOLD, true);
        kicker.setLetterSpacing(0.1f);
        stage.addView(kicker);
        stageText = label("播放视频，\n点下方按钮开始配字幕。", 22, C_TEXT, true);
        stageText.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        stageText.setLineSpacing(dp(5), 1.0f);
        stageText.setPadding(0, dp(12), 0, dp(10));
        stageText.setMinHeight(dp(94));
        stage.addView(stageText);
        stageHint = label("点击下方「系统声音配字幕」，播放器里放什么就识别什么。", 12, C_MUTED, false);
        stageHint.setLineSpacing(dp(2), 1.0f);
        stage.addView(stageHint);
        LinearLayout.LayoutParams stageParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        stageParams.topMargin = dp(14);
        root.addView(stage, stageParams);

        // 开始配字幕
        root.addView(sectionTitle("开始配字幕", "选择声音来源，字幕会同时出现在悬浮窗里"));

        systemCard = makeModeCard(
                "系统声音配字幕",
                "抓取视频 App 正在播放的声音，不经过麦克风。需要 Android 10 及以上，并给予一次屏幕录制授权。部分应用禁止内录时会没有声音，可改用麦克风模式。",
                "推荐");
        systemCard.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                beginFlow(SubtitleService.MODE_SYSTEM);
            }
        });
        LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        cardParams.topMargin = dp(10);
        root.addView(systemCard, cardParams);

        micCard = makeModeCard(
                "麦克风配字幕",
                "用手机麦克风收音，适合外放视频，或系统内录受限的应用。请把手机放在声源附近，环境越安静越准确。",
                "备用");
        micCard.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                beginFlow(SubtitleService.MODE_MIC);
            }
        });
        LinearLayout.LayoutParams micParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        micParams.topMargin = dp(10);
        root.addView(micCard, micParams);

        // 倍速适配：先还原语速，再交给 Vosk 识别（重点特性）。
        LinearLayout speedCard = new LinearLayout(this);
        speedCard.setOrientation(LinearLayout.VERTICAL);
        speedCard.setPadding(dp(17), dp(14), dp(17), dp(15));
        speedCard.setBackground(rounded(C_PANEL, 18, 0x80E8B24C));
        LinearLayout speedHeader = new LinearLayout(this);
        speedHeader.setOrientation(LinearLayout.HORIZONTAL);
        speedHeader.setGravity(Gravity.CENTER_VERTICAL);
        TextView speedTitle = label("倍速适配", 17, C_GOLD_LIGHT, true);
        speedHeader.addView(speedTitle, new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        speedBadge = label("原速 · 未开启", 10, C_MUTED, true);
        speedBadge.setPadding(dp(9), dp(3), dp(9), dp(3));
        speedBadge.setBackground(rounded(0x1A223247, 20, 0x3322314A));
        speedHeader.addView(speedBadge);
        speedCard.addView(speedHeader);

        TextView speedDesc = label(
                "播放器开了 1.25×–3×？先选同样的倍速。开始后先用 WSOLA 把声音还原到接近 1× 的语速再识别，保持音调不变，倍速看视频不再漏字、错字。",
                12, C_MUTED, false);
        speedDesc.setLineSpacing(dp(3), 1.0f);
        speedDesc.setPadding(0, dp(7), 0, 0);
        speedCard.addView(speedDesc);

        HorizontalScrollView speedScroll = new HorizontalScrollView(this);
        speedScroll.setHorizontalScrollBarEnabled(false);
        speedScroll.setOverScrollMode(View.OVER_SCROLL_NEVER);
        LinearLayout chipRow = new LinearLayout(this);
        chipRow.setOrientation(LinearLayout.HORIZONTAL);
        for (int percent : SPEED_OPTIONS) {
            TextView chip = makeSpeedChip(percent);
            LinearLayout.LayoutParams chipParams = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            chipParams.rightMargin = dp(8);
            chipParams.topMargin = dp(10);
            chipRow.addView(chip, chipParams);
            speedChips.add(chip);
        }
        speedScroll.addView(chipRow, new HorizontalScrollView.LayoutParams(
                HorizontalScrollView.LayoutParams.WRAP_CONTENT,
                HorizontalScrollView.LayoutParams.WRAP_CONTENT));
        speedCard.addView(speedScroll);
        LinearLayout.LayoutParams speedParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        speedParams.topMargin = dp(10);
        root.addView(speedCard, speedParams);

        stopButton = makeButton("停止字幕", C_ROSE, 0x1AF07F8B, 0x66F07F8B);
        stopButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                stopSubtitles();
            }
        });
        LinearLayout.LayoutParams stopParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        stopParams.topMargin = dp(12);
        root.addView(stopButton, stopParams);

        // 记录操作
        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        copyButton = makeButton("复制", C_TEXT, C_FIELD, C_BORDER);
        shareButton = makeButton("分享", C_TEXT, C_FIELD, C_BORDER);
        clearButton = makeButton("清空", C_MUTED, C_FIELD, C_BORDER);
        copyButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                copyHistory();
            }
        });
        shareButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                shareHistory();
            }
        });
        clearButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                clearHistory();
            }
        });
        LinearLayout.LayoutParams actionParams = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        actions.addView(copyButton, withMargins(actionParams, 0, 0, 4, 0));
        actions.addView(shareButton, withMargins(new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f), 4, 0, 4, 0));
        actions.addView(clearButton, withMargins(new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f), 4, 0, 0, 0));
        LinearLayout.LayoutParams actionsParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        actionsParams.topMargin = dp(4);
        root.addView(actions, actionsParams);

        // 字幕记录
        LinearLayout historyPanel = new LinearLayout(this);
        historyPanel.setOrientation(LinearLayout.VERTICAL);
        historyPanel.setPadding(dp(16), dp(14), dp(16), dp(14));
        historyPanel.setBackground(rounded(C_PANEL, 18, C_BORDER));
        LinearLayout.LayoutParams historyParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        historyParams.topMargin = dp(14);

        LinearLayout historyHeader = new LinearLayout(this);
        historyHeader.setOrientation(LinearLayout.HORIZONTAL);
        historyHeader.setGravity(Gravity.CENTER_VERTICAL);
        TextView historyTitle = label("字幕记录", 15, C_TEXT, true);
        historyCount = label("", 12, C_MUTED, false);
        historyHeader.addView(historyTitle, new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        historyHeader.addView(historyCount);
        historyPanel.addView(historyHeader);

        historyList = new LinearLayout(this);
        historyList.setOrientation(LinearLayout.VERTICAL);
        historyPanel.addView(historyList);
        root.addView(historyPanel, historyParams);

        TextView footer = label(
                "倍速看剧：在「倍速适配」里选同样的倍速，识别前自动还原语速。悬浮字幕需要「显示在其他应用上层」权限；所有识别都在本机离线完成，音频与字幕不会上传。",
                11, C_MUTED, false);
        footer.setLineSpacing(dp(2), 1.0f);
        LinearLayout.LayoutParams footerParams = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        footerParams.topMargin = dp(14);
        root.addView(footer, footerParams);
        return scroll;
    }

    private TextView makeSpeedChip(final int percent) {
        TextView chip = label(speedTitle(percent), 12, C_TEXT, true);
        chip.setGravity(Gravity.CENTER);
        chip.setPadding(dp(13), dp(7), dp(13), dp(7));
        chip.setTag(percent);
        chip.setClickable(true);
        chip.setFocusable(true);
        chip.setBackground(rounded(C_FIELD, 20, C_BORDER));
        chip.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                if (TranscriptStore.running) {
                    toast("正在配字幕，停止后可切换倍速");
                    return;
                }
                if (speedPercent == percent) {
                    return;
                }
                speedPercent = percent;
                getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                        .putInt(KEY_SPEED, speedPercent).apply();
                refreshUi();
                if (speedPercent > 100) {
                    toast("倍速适配已选 " + speedTitle(speedPercent) + "，开始配字幕后生效");
                } else {
                    toast("已关闭倍速适配，按播放器原速识别");
                }
            }
        });
        return chip;
    }

    private static boolean isSpeedOption(int percent) {
        for (int option : SPEED_OPTIONS) {
            if (option == percent) {
                return true;
            }
        }
        return false;
    }

    private static String speedTitle(int percent) {
        if (percent <= 100) {
            return "原速";
        }
        String text = String.format(Locale.US, "%.2f", percent / 100f);
        while (text.endsWith("0")) {
            text = text.substring(0, text.length() - 1);
        }
        if (text.endsWith(".")) {
            text = text.substring(0, text.length() - 1);
        }
        return text + "×";
    }

    private LinearLayout.LayoutParams statusParamsForWrap() {
        return new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
    }

    private LinearLayout sectionTitle(String title, String subtitle) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(20);
        box.setLayoutParams(params);
        box.addView(label(title, 15, C_TEXT, true));
        TextView sub = label(subtitle, 11, C_MUTED, false);
        sub.setPadding(0, dp(3), 0, 0);
        box.addView(sub);
        return box;
    }

    private LinearLayout makeModeCard(String title, String description, String badgeText) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(17), dp(14), dp(17), dp(15));
        card.setBackground(rounded(C_PANEL, 18, C_BORDER));
        card.setClickable(true);
        card.setFocusable(true);

        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView titleView = label(title, 17, C_GOLD_LIGHT, true);
        top.addView(titleView, new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        TextView badge = label(badgeText, 10, C_TEAL, true);
        badge.setPadding(dp(9), dp(3), dp(9), dp(3));
        badge.setBackground(rounded(0x225BD3C3, 20, 0x555BD3C3));
        top.addView(badge);
        card.addView(top);

        TextView desc = label(description, 12, C_MUTED, false);
        desc.setLineSpacing(dp(3), 1.0f);
        desc.setPadding(0, dp(7), 0, 0);
        card.addView(desc);
        return card;
    }

    private TextView makeButton(String text, int textColor, int fillColor, int strokeColor) {
        TextView button = label(text, 13, textColor, true);
        button.setGravity(Gravity.CENTER);
        button.setPadding(dp(10), dp(12), dp(10), dp(12));
        button.setBackground(rounded(fillColor, 14, strokeColor));
        button.setClickable(true);
        button.setFocusable(true);
        return button;
    }

    private TextView label(String text, float sizeSp, int color, boolean medium) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, sizeSp);
        view.setTextColor(color);
        if (medium) {
            view.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        }
        view.setIncludeFontPadding(false);
        return view;
    }

    private GradientDrawable rounded(int fillColor, int radiusDp, int strokeColor) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(fillColor);
        drawable.setCornerRadius(dp(radiusDp));
        if (strokeColor != 0) {
            drawable.setStroke(dp(1), strokeColor);
        }
        return drawable;
    }

    private LinearLayout.LayoutParams withMargins(LinearLayout.LayoutParams params,
                                                  int left, int top, int right, int bottom) {
        params.leftMargin = dp(left);
        params.topMargin = dp(top);
        params.rightMargin = dp(right);
        params.bottomMargin = dp(bottom);
        return params;
    }

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void refreshUi() {
        boolean running = TranscriptStore.running;
        List<TranscriptStore.Entry> entries = TranscriptStore.snapshot();
        String lastFinal = TranscriptStore.lastFinal == null ? "" : TranscriptStore.lastFinal;
        String partial = TranscriptStore.partial == null ? "" : TranscriptStore.partial;
        String status = TranscriptStore.status == null ? "待机" : TranscriptStore.status;

        statusPill.setText(running ? "● 正在配字幕" : "● 待机");
        statusPill.setTextColor(running ? C_TEAL : C_MUTED);
        statusPill.setBackground(running
                ? rounded(0x282E7D6B, 20, 0x555BD3C3)
                : rounded(0x1A223247, 20, 0x3322314A));
        statusDetail.setText(status);

        if (running) {
            if (!partial.isEmpty()) {
                stageText.setText(partial + "…");
            } else if (!lastFinal.isEmpty()) {
                stageText.setText(lastFinal);
            } else {
                stageText.setText("正在聆听，请播放视频…");
            }
            if (speedPercent > 100) {
                stageHint.setText("倍速适配 " + speedTitle(speedPercent) + " 生效中 · 字幕已同步到悬浮窗。");
            } else {
                stageHint.setText("字幕已同步到悬浮窗，切到播放器也能看到。");
            }
        } else if (!lastFinal.isEmpty()) {
            stageText.setText(lastFinal);
            stageHint.setText("已停止 · 本次记录 " + entries.size() + " 条字幕");
        } else {
            stageText.setText("播放视频，\n点下方按钮开始配字幕。");
            if (speedPercent > 100) {
                stageHint.setText("已选 " + speedTitle(speedPercent)
                        + " 倍速适配：开始后会先把声音还原到接近原速再识别。");
            } else {
                stageHint.setText("点击下方「系统声音配字幕」，播放器里放什么就识别什么。");
            }
        }

        refreshSpeedChips();
        stopButton.setEnabled(running);
        stopButton.setAlpha(running ? 1f : 0.4f);
        systemCard.setEnabled(!running);
        systemCard.setAlpha(running ? 0.5f : 1f);
        micCard.setEnabled(!running);
        micCard.setAlpha(running ? 0.5f : 1f);

        boolean hasHistory = !entries.isEmpty();
        copyButton.setEnabled(hasHistory);
        copyButton.setAlpha(hasHistory ? 1f : 0.4f);
        shareButton.setEnabled(hasHistory);
        shareButton.setAlpha(hasHistory ? 1f : 0.4f);
        clearButton.setEnabled(hasHistory);
        clearButton.setAlpha(hasHistory ? 1f : 0.4f);

        historyCount.setText(entries.isEmpty() ? "暂无记录" : "共 " + entries.size() + " 条");
        String signature = historySignature(entries);
        if (!signature.equals(historySignature)) {
            historySignature = signature;
            renderHistory(entries);
        }
    }

    private void refreshSpeedChips() {
        boolean running = TranscriptStore.running;
        for (TextView chip : speedChips) {
            int percent = (Integer) chip.getTag();
            boolean selected = percent == speedPercent;
            if (selected) {
                chip.setTextColor(0xFF1A1206);
                chip.setBackground(rounded(C_GOLD, 20, 0));
            } else {
                chip.setTextColor(C_TEXT);
                chip.setBackground(rounded(C_FIELD, 20, C_BORDER));
            }
            chip.setEnabled(!running);
            chip.setAlpha(running ? 0.55f : 1f);
        }
        speedBadge.setText(speedPercent > 100 ? "已选 " + speedTitle(speedPercent) : "原速 · 未开启");
        speedBadge.setTextColor(speedPercent > 100 ? C_GOLD : C_MUTED);
        speedBadge.setBackground(rounded(speedPercent > 100 ? 0x22E8B24C : 0x1A223247, 20,
                speedPercent > 100 ? 0x66E8B24C : 0x3322314A));
    }

    private String historySignature(List<TranscriptStore.Entry> entries) {
        if (entries.isEmpty()) {
            return "empty";
        }
        TranscriptStore.Entry last = entries.get(entries.size() - 1);
        return entries.size() + "|" + last.time + "|" + last.text;
    }

    private void renderHistory(List<TranscriptStore.Entry> entries) {
        historyList.removeAllViews();
        if (entries.isEmpty()) {
            TextView empty = label("还没有字幕。开始配字幕后，识别结果会出现在这里。", 12, C_MUTED, false);
            empty.setPadding(0, dp(12), 0, dp(2));
            historyList.addView(empty);
            return;
        }
        int total = entries.size();
        int shown = Math.min(total, 30);
        SimpleDateFormat format = new SimpleDateFormat("HH:mm:ss", Locale.getDefault());
        for (int index = total - 1; index >= total - shown; index--) {
            TranscriptStore.Entry entry = entries.get(index);
            LinearLayout item = new LinearLayout(this);
            item.setOrientation(LinearLayout.VERTICAL);
            item.setPadding(dp(13), dp(9), dp(13), dp(10));
            item.setBackground(rounded(C_FIELD, 12, C_BORDER));
            LinearLayout.LayoutParams itemParams = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            itemParams.topMargin = dp(8);

            String modeLabel = SubtitleService.MODE_SYSTEM.equals(entry.mode) ? "系统声音" : "麦克风";
            TextView meta = label(format.format(new Date(entry.time)) + "  ·  " + modeLabel,
                    10, C_TEAL, true);
            item.addView(meta);
            TextView body = label(entry.text, 15, C_TEXT, false);
            body.setLineSpacing(dp(3), 1.0f);
            body.setPadding(0, dp(5), 0, 0);
            item.addView(body);
            historyList.addView(item, itemParams);
        }
    }

    private void beginFlow(final String flow) {
        if (TranscriptStore.running) {
            toast("字幕服务正在运行，请先停止");
            return;
        }
        if (SubtitleService.MODE_SYSTEM.equals(flow) && Build.VERSION.SDK_INT < 29) {
            toast("系统声音字幕需要 Android 10 及以上，请改用麦克风模式");
            return;
        }
        if (!Settings.canDrawOverlays(this)) {
            pendingFlow = flow;
            waitingOverlay = true;
            toast("请先允许 LiveSub 显示在其他应用上层");
            Intent intent = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    Uri.parse("package:" + getPackageName()));
            try {
                startActivity(intent);
            } catch (Exception error) {
                try {
                    startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION));
                } catch (Exception ignored) {
                    toast("打开悬浮窗权限设置失败，请到系统设置中手动授权");
                    pendingFlow = null;
                    waitingOverlay = false;
                }
            }
            return;
        }
        waitingOverlay = false;

        List<String> missing = new ArrayList<>();
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            missing.add(Manifest.permission.RECORD_AUDIO);
        }
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            missing.add(Manifest.permission.POST_NOTIFICATIONS);
        }
        if (!missing.isEmpty()) {
            pendingFlow = flow;
            requestPermissions(missing.toArray(new String[0]), REQ_PERMISSIONS);
            return;
        }
        launchFlow(flow);
    }

    private void launchFlow(String flow) {
        if (SubtitleService.MODE_SYSTEM.equals(flow)) {
            if (Build.VERSION.SDK_INT < 29) {
                toast("系统声音字幕需要 Android 10 及以上，请改用麦克风模式");
                return;
            }
            MediaProjectionManager manager = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
            if (manager == null) {
                toast("系统没有提供屏幕录制服务");
                return;
            }
            try {
                startActivityForResult(manager.createScreenCaptureIntent(), REQ_PROJECTION);
            } catch (Exception error) {
                toast("打开屏幕录制授权失败：" + error.getMessage());
            }
        } else {
            launchSubtitleService(SubtitleService.MODE_MIC, 0, null);
        }
    }

    private void launchSubtitleService(String mode, int resultCode, Intent resultData) {
        Intent service = new Intent(this, SubtitleService.class)
                .setAction(SubtitleService.ACTION_START)
                .putExtra(SubtitleService.EXTRA_MODE, mode)
                .putExtra(SubtitleService.EXTRA_RESULT_CODE, resultCode)
                .putExtra(SubtitleService.EXTRA_RESULT_DATA, resultData)
                .putExtra(SubtitleService.EXTRA_SPEED, speedPercent);
        startForegroundService(service);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode != REQ_PERMISSIONS) {
            return;
        }
        boolean audioGranted = false;
        for (int i = 0; i < permissions.length && i < grantResults.length; i++) {
            if (Manifest.permission.RECORD_AUDIO.equals(permissions[i])
                    && grantResults[i] == PackageManager.PERMISSION_GRANTED) {
                audioGranted = true;
            }
        }
        if (pendingFlow != null) {
            String flow = pendingFlow;
            pendingFlow = null;
            if (audioGranted) {
                launchFlow(flow);
            } else {
                toast("需要麦克风权限才能采集声音，请在系统设置中授权");
            }
        }
        refreshUi();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ_PROJECTION) {
            return;
        }
        if (resultCode == RESULT_OK && data != null) {
            launchSubtitleService(SubtitleService.MODE_SYSTEM, resultCode, data);
        } else {
            toast("已取消屏幕录制授权");
        }
    }

    private void stopSubtitles() {
        if (!TranscriptStore.running) {
            return;
        }
        Intent stop = new Intent(this, SubtitleService.class).setAction(SubtitleService.ACTION_STOP);
        startService(stop);
    }

    private void copyHistory() {
        List<TranscriptStore.Entry> entries = TranscriptStore.snapshot();
        if (entries.isEmpty()) {
            toast("还没有字幕记录");
            return;
        }
        ClipboardManager clipboard = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        if (clipboard != null) {
            clipboard.setPrimaryClip(ClipData.newPlainText("LiveSub 字幕", formatHistory(entries)));
            toast("已复制 " + entries.size() + " 条字幕");
        }
    }

    private void shareHistory() {
        List<TranscriptStore.Entry> entries = TranscriptStore.snapshot();
        if (entries.isEmpty()) {
            toast("还没有字幕记录");
            return;
        }
        Intent share = new Intent(Intent.ACTION_SEND);
        share.setType("text/plain");
        share.putExtra(Intent.EXTRA_SUBJECT, "LiveSub 字幕记录");
        share.putExtra(Intent.EXTRA_TEXT, formatHistory(entries));
        try {
            startActivity(Intent.createChooser(share, "分享字幕记录"));
        } catch (Exception error) {
            toast("打开分享面板失败");
        }
    }

    private String formatHistory(List<TranscriptStore.Entry> entries) {
        StringBuilder builder = new StringBuilder();
        SimpleDateFormat format = new SimpleDateFormat("HH:mm:ss", Locale.getDefault());
        for (TranscriptStore.Entry entry : entries) {
            if (builder.length() > 0) {
                builder.append('\n');
            }
            builder.append('[').append(format.format(new Date(entry.time))).append("] ")
                    .append(entry.text);
        }
        return builder.toString();
    }

    private void clearHistory() {
        if (TranscriptStore.snapshot().isEmpty()) {
            return;
        }
        TranscriptStore.clear(this);
        historySignature = "";
        refreshUi();
        toast("字幕记录已清空");
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }
}
