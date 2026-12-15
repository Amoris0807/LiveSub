package com.livesub.mobile;

import android.content.Context;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.Looper;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

/** 始终置顶、完全鼠标穿透的字幕悬浮窗。所有公开方法可从任意线程调用。 */
public final class OverlayController {
    private static final long AUTO_HIDE_MS = 7000L;

    private final Context context;
    private final WindowManager windowManager;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private View root;
    private TextView captionView;
    private boolean added = false;

    private final Runnable hideTask = new Runnable() {
        @Override
        public void run() {
            if (root != null) {
                root.setVisibility(View.INVISIBLE);
            }
        }
    };

    public OverlayController(Context context) {
        this.context = context.getApplicationContext();
        this.windowManager = (WindowManager) context.getSystemService(Context.WINDOW_SERVICE);
    }

    public void showWaiting() {
        mainHandler.post(new Runnable() {
            @Override
            public void run() {
                if (!ensureAdded()) {
                    return;
                }
                root.setVisibility(View.VISIBLE);
                captionView.setTextColor(0xFFD5DCE8);
                captionView.setText("正在聆听…");
                scheduleHide();
            }
        });
    }

    public void setCaption(final String text, final boolean isFinal) {
        if (text == null || text.isEmpty()) {
            return;
        }
        mainHandler.post(new Runnable() {
            @Override
            public void run() {
                if (!ensureAdded()) {
                    return;
                }
                root.setVisibility(View.VISIBLE);
                captionView.setTextColor(isFinal ? 0xFFFBF8F1 : 0xFFD5DCE8);
                captionView.setText(isFinal ? text : text + "…");
                scheduleHide();
            }
        });
    }

    public void hide() {
        mainHandler.post(new Runnable() {
            @Override
            public void run() {
                mainHandler.removeCallbacks(hideTask);
                if (root != null) {
                    root.setVisibility(View.INVISIBLE);
                }
            }
        });
    }

    public void destroy() {
        mainHandler.removeCallbacks(hideTask);
        if (added && root != null) {
            try {
                windowManager.removeViewImmediate(root);
            } catch (Exception ignored) {
                // 悬浮窗已被系统移除时忽略。
            }
        }
        added = false;
        root = null;
        captionView = null;
    }

    private void scheduleHide() {
        mainHandler.removeCallbacks(hideTask);
        mainHandler.postDelayed(hideTask, AUTO_HIDE_MS);
    }

    /** 必须在主线程调用。 */
    private boolean ensureAdded() {
        if (added) {
            return root != null;
        }
        FrameLayout outer = new FrameLayout(context);
        outer.setPadding(dp(14), 0, dp(14), 0);
        outer.setClipToPadding(false);

        LinearLayout card = new LinearLayout(context);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(18), dp(10), dp(18), dp(12));
        GradientDrawable background = new GradientDrawable();
        background.setColor(0xCC070B12);
        background.setCornerRadius(dp(18));
        background.setStroke(dp(1), 0x33E8B24C);
        card.setBackground(background);
        card.setElevation(dp(8));

        TextView tag = new TextView(context);
        tag.setText("LIVESUB · 实时字幕");
        tag.setTextColor(0xFFE8B24C);
        tag.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10);
        tag.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        tag.setLetterSpacing(0.12f);
        tag.setIncludeFontPadding(false);

        captionView = new TextView(context);
        captionView.setTextColor(0xFFFBF8F1);
        captionView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        captionView.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        captionView.setGravity(Gravity.CENTER);
        captionView.setMaxLines(3);
        captionView.setLineSpacing(dp(3), 1.0f);
        captionView.setPadding(0, dp(5), 0, 0);
        captionView.setShadowLayer(2f, 0f, 1f, 0xCC000000);
        captionView.setText("正在聆听…");

        card.addView(tag);
        card.addView(captionView);
        outer.addView(card, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT));

        WindowManager.LayoutParams params = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                PixelFormat.TRANSLUCENT);
        params.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
        params.y = dp(96);
        try {
            windowManager.addView(outer, params);
        } catch (Exception ignored) {
            root = null;
            captionView = null;
            added = false;
            return false;
        }
        root = outer;
        added = true;
        return true;
    }

    private int dp(float value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }
}
