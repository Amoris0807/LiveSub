package com.livesub.mobile;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** 进程内的字幕状态与历史记录，同时持久化到 SharedPreferences。 */
public final class TranscriptStore {
    public static final class Entry {
        public final String text;
        public final long time;
        public final String mode;

        Entry(String text, long time, String mode) {
            this.text = text;
            this.time = time;
            this.mode = mode;
        }
    }

    private static final String PREFS = "livesub_store";
    private static final String KEY_HISTORY = "history";
    private static final int MAX_ENTRIES = 200;
    private static final Object LOCK = new Object();
    private static final ArrayList<Entry> HISTORY = new ArrayList<>();
    private static boolean loaded = false;

    public static volatile boolean running = false;
    public static volatile String status = "待机";
    public static volatile String mode = "";
    public static volatile String partial = "";
    public static volatile String lastFinal = "";

    private TranscriptStore() {
    }

    public static void load(Context context) {
        synchronized (LOCK) {
            if (loaded) {
                return;
            }
            loaded = true;
            SharedPreferences prefs = context.getApplicationContext()
                    .getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            String raw = prefs.getString(KEY_HISTORY, "[]");
            try {
                JSONArray array = new JSONArray(raw);
                for (int i = 0; i < array.length(); i++) {
                    JSONObject item = array.optJSONObject(i);
                    if (item == null) {
                        continue;
                    }
                    String text = item.optString("text", "");
                    if (!text.isEmpty()) {
                        HISTORY.add(new Entry(text, item.optLong("time", 0L), item.optString("mode", "")));
                    }
                }
            } catch (Exception ignored) {
                HISTORY.clear();
            }
        }
    }

    public static void addFinal(Context context, String text, String modeValue) {
        if (text == null || text.trim().isEmpty()) {
            return;
        }
        synchronized (LOCK) {
            HISTORY.add(new Entry(text.trim(), System.currentTimeMillis(), modeValue == null ? "" : modeValue));
            while (HISTORY.size() > MAX_ENTRIES) {
                HISTORY.remove(0);
            }
            lastFinal = text.trim();
            partial = "";
            saveLocked(context);
        }
    }

    public static List<Entry> snapshot() {
        synchronized (LOCK) {
            return new ArrayList<>(HISTORY);
        }
    }

    public static int count() {
        synchronized (LOCK) {
            return HISTORY.size();
        }
    }

    public static void clear(Context context) {
        synchronized (LOCK) {
            HISTORY.clear();
            partial = "";
            lastFinal = "";
            saveLocked(context);
        }
    }

    private static void saveLocked(Context context) {
        JSONArray array = new JSONArray();
        for (Entry entry : HISTORY) {
            try {
                JSONObject item = new JSONObject();
                item.put("text", entry.text);
                item.put("time", entry.time);
                item.put("mode", entry.mode);
                array.put(item);
            } catch (Exception ignored) {
                // 单条序列化失败时跳过该条，不影响其余记录。
            }
        }
        SharedPreferences prefs = context.getApplicationContext()
                .getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        prefs.edit().putString(KEY_HISTORY, array.toString()).apply();
    }
}
