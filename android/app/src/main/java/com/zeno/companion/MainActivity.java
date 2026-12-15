package com.zeno.companion;

import android.app.Activity;
import android.os.Bundle;
import android.graphics.Color;
import android.view.View;
import android.widget.*;
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;
import java.util.regex.Pattern;

public final class MainActivity extends Activity {
    private static final Pattern QR = Pattern.compile("pair=([A-Za-z0-9_-]{20,80})");
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private TextView state, log;
    private EditText link, message;
    private Button scan, pair, send, forget;
    private String endpoint = "", token = "";

    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        ScrollView scroll = new ScrollView(this);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(22), dp(28), dp(22), dp(22));
        page.setBackgroundColor(Color.rgb(8,16,26));
        scroll.addView(page);
        setContentView(scroll);
        TextView title = text("Zeno Companion", 32);
        page.addView(title);
        page.addView(text("Use the same trusted Wi-Fi as your PC. Keep sensitive messages out of this local connection.", 13));
        state = text("Scan a code from Zeno → Devices → Add device.", 15);
        page.addView(state);
        scan = button("Scan pairing QR", page);
        link = new EditText(this);
        link.setSingleLine(true);
        link.setHint("Or paste the link from your PC");
        page.addView(link);
        pair = button("Pair with PC", page);
        log = text("", 16);
        log.setTextIsSelectable(true);
        page.addView(log);
        message = new EditText(this);
        message.setHint("Message Zeno");
        page.addView(message);
        send = button("Send", page);
        forget = button("Disconnect", page);
        paired(false);
        scan.setOnClickListener(v -> GmsBarcodeScanning.getClient(this).startScan()
            .addOnSuccessListener(code -> { link.setText(code.getRawValue()); pair(); })
            .addOnFailureListener(error -> state.setText("Scanner unavailable. Paste the link from your PC.")));
        pair.setOnClickListener(v -> pair());
        send.setOnClickListener(v -> chat());
        forget.setOnClickListener(v -> disconnect());
    }

    private TextView text(String value, int size) {
        TextView out = new TextView(this);
        out.setText(value);
        out.setTextColor(0xffddf5f8);
        out.setTextSize(size);
        out.setPadding(0, dp(8), 0, dp(8));
        return out;
    }
    private Button button(String label, LinearLayout page) {
        Button result = new Button(this);
        result.setText(label);
        page.addView(result);
        return result;
    }
    private void paired(boolean active) {
        int chat = active ? View.VISIBLE : View.GONE;
        int setup = active ? View.GONE : View.VISIBLE;
        message.setVisibility(chat); log.setVisibility(chat);
        send.setVisibility(chat); forget.setVisibility(chat);
        scan.setVisibility(setup); pair.setVisibility(setup); link.setVisibility(setup);
    }
    static boolean localHost(String address) {
        if (address == null) return false;
        String[] octets = address.split("\\.", -1);
        if (octets.length != 4) return false;
        int[] values = new int[4];
        for (int n = 0; n < 4; n++) {
            if (!octets[n].matches("0|[1-9][0-9]{0,2}")) return false;
            values[n] = Integer.parseInt(octets[n]);
            if (values[n] > 255) return false;
        }
        return values[0] == 10 || (values[0] == 192 && values[1] == 168)
            || (values[0] == 172 && values[1] >= 16 && values[1] <= 31);
    }
    private void pair() {
        final String base, code;
        try {
            URI uri = new URI(link.getText().toString().trim());
            var match = QR.matcher(uri.getRawFragment() == null ? "" : uri.getRawFragment());
            if (!"http".equals(uri.getScheme()) || uri.getPort() != 8766 || !localHost(uri.getHost())
                    || uri.getUserInfo() != null || uri.getRawQuery() != null || !"/".equals(uri.getRawPath())
                    || !match.matches()) throw new IllegalArgumentException();
            base = "http://" + uri.getHost() + ":8766";
            code = match.group(1);
        } catch (Exception e) { state.setText("Use a fresh Zeno pairing URL from your PC."); return; }
        pair.setEnabled(false); scan.setEnabled(false); state.setText("Pairing…");
        io.execute(() -> {
            try {
                String key = post(base, "/pair", new JSONObject().put("code", code).put("name", "Zeno for Android"), "").getString("token");
                runOnUiThread(() -> {
                    endpoint = base; token = key; link.setText(""); log.setText("");
                    paired(true); state.setText("Connected to Zeno");
                });
            } catch (Exception e) { fail(e); }
            finally { runOnUiThread(() -> { pair.setEnabled(true); scan.setEnabled(true); }); }
        });
    }
    private void chat() {
        String question = message.getText().toString().trim(), base = endpoint, key = token;
        if (question.isEmpty() || question.length() > 1500) { state.setText("Enter 1–1500 characters."); return; }
        send.setEnabled(false); forget.setEnabled(false); state.setText("Waiting for Zeno…");
        io.execute(() -> {
            try {
                String reply = post(base, "/chat", new JSONObject().put("message", question), key).getString("reply");
                runOnUiThread(() -> {
                    String prior = log.getText().toString();
                    if (prior.length() > 14000) prior = prior.substring(prior.length() - 10000);
                    log.setText(prior + "\nYou · " + question + "\n\nZeno · " + reply + "\n");
                    if (message.getText().toString().trim().equals(question)) message.setText("");
                    state.setText("Connected to Zeno");
                });
            } catch (Exception e) { fail(e); }
            finally { runOnUiThread(() -> { send.setEnabled(true); forget.setEnabled(true); }); }
        });
    }
    private void disconnect() {
        String base = endpoint, key = token;
        endpoint = ""; token = ""; message.setText(""); log.setText("");
        paired(false); state.setText("Scan a fresh QR code to connect again.");
        io.execute(() -> { try { post(base, "/disconnect", new JSONObject(), key); } catch (Exception ignored) {} });
    }
    private void fail(Exception error) {
        runOnUiThread(() -> {
            if (error instanceof SessionExpired) { paired(false); token = ""; log.setText(""); }
            state.setText(error instanceof UserMessage ? error.getMessage() : "Can’t reach Zeno. Check your Wi-Fi and phone access on the PC.");
        });
    }
    private static class UserMessage extends Exception { UserMessage(String text) { super(text); } }
    private static final class SessionExpired extends UserMessage { SessionExpired(String text) { super(text); } }
    private static JSONObject post(String base, String path, JSONObject data, String key) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) URI.create(base + path).toURL().openConnection();
        try {
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(6000);
            conn.setReadTimeout(42000);
            conn.setRequestMethod("POST");
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type","application/json");
            conn.setRequestProperty("Origin",base);
            if (!key.isEmpty()) conn.setRequestProperty("Authorization","Bearer "+key);
            byte[] payload = data.toString().getBytes(StandardCharsets.UTF_8);
            conn.setFixedLengthStreamingMode(payload.length);
            try (var out = conn.getOutputStream()) { out.write(payload); }
            int code = conn.getResponseCode();
            try (InputStream stream = code < 400 ? conn.getInputStream() : conn.getErrorStream()) {
                if (stream == null) throw new UserMessage("Zeno rejected the request.");
                ByteArrayOutputStream buffer = new ByteArrayOutputStream();
                byte[] bytes = new byte[4096];
                int count;
                while ((count = stream.read(bytes)) != -1) {
                    if (buffer.size() + count > 65536) throw new UserMessage("Zeno returned an oversized reply.");
                    buffer.write(bytes,0,count);
                }
                JSONObject result = new JSONObject(new String(buffer.toByteArray(), StandardCharsets.UTF_8));
                if (code == 401) throw new SessionExpired(result.optString("error", "Pair again."));
                if (code != 200) throw new UserMessage(result.optString("error", "Zeno rejected the request."));
                return result;
            }
        } finally { conn.disconnect(); }
    }
    @Override protected void onDestroy() { io.shutdownNow(); super.onDestroy(); }
}
