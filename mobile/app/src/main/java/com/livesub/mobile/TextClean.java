package com.livesub.mobile;

import org.json.JSONObject;

/** Vosk 输出清理：中文词之间去空格、英文单词之间保留空格、整句补句号。 */
public final class TextClean {
    private TextClean() {
    }

    public static String extract(String json, String key) {
        if (json == null) {
            return "";
        }
        try {
            return new JSONObject(json).optString(key, "");
        } catch (Exception ignored) {
            return "";
        }
    }

    public static String joinTokens(String raw) {
        if (raw == null) {
            return "";
        }
        String trimmed = raw.trim();
        if (trimmed.isEmpty()) {
            return "";
        }
        String[] tokens = trimmed.split("\\s+");
        StringBuilder out = new StringBuilder();
        for (String token : tokens) {
            if (token.isEmpty()) {
                continue;
            }
            if (out.length() > 0) {
                char previous = out.charAt(out.length() - 1);
                char next = token.charAt(0);
                if (isAsciiWord(previous) && isAsciiWord(next)) {
                    out.append(' ');
                }
            }
            out.append(token);
        }
        return out.toString();
    }

    public static String finalizeText(String raw) {
        String text = joinTokens(raw);
        if (text.isEmpty()) {
            return "";
        }
        char last = text.charAt(text.length() - 1);
        boolean needsStop = (last >= 0x4E00 && last <= 0x9FFF) || isAsciiWord(last);
        return needsStop ? text + "。" : text;
    }

    private static boolean isAsciiWord(char c) {
        return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z');
    }
}
