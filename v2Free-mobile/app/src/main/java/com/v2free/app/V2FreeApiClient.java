package com.v2free.app;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

import okhttp3.Interceptor;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;

/**
 * HTTP + WebSocket client for v2Free Python API server.
 *
 * Architecture:
 *   - OkHttp with interceptors for JWT auth, retry, and headers
 *   - JWT tokens stored in SharedPreferences (30-day expiry)
 *   - WebSocket for real-time signal push updates
 *   - Two connection modes: URL (tunnel) and IP:Port (local)
 *   - Auto-discovery with tunnel-first priority
 */
public class V2FreeApiClient {

    private static final String TAG = "V2FreeApi";
    private static final int CONNECT_TIMEOUT_S = 15;
    private static final int READ_TIMEOUT_S = 15;
    private static final int SCAN_READ_TIMEOUT_S = 600;
    private static final int WS_PING_INTERVAL_S = 30;
    private static final int MAX_RETRIES = 2;
    private static final String PREFS_NAME = "v2free_settings";
    private static final MediaType JSON_TYPE = MediaType.get("application/json; charset=utf-8");

    // SharedPreferences keys
    private static final String KEY_SERVER_URL = "server_url";
    private static final String KEY_SERVER_IP = "server_ip";
    private static final String KEY_SERVER_PORT = "server_port";
    private static final String KEY_CONNECTION_MODE = "conn_mode";
    private static final String KEY_JWT_TOKEN = "jwt_token";
    private static final String KEY_JWT_TIMESTAMP = "jwt_timestamp";

    private static String getRemoteServerHost() {
        String host = BuildConfig.REMOTE_SERVER_HOST;
        return host == null ? "" : host.trim();
    }

    private static int getRemoteServerPort() {
        return BuildConfig.REMOTE_SERVER_PORT;
    }

    /** URL of the private cloud server */
    public String getRemoteServerUrl() {
        String host = getRemoteServerHost();
        int port = getRemoteServerPort();
        if (host.isEmpty() || port <= 0) return "";
        return "http://" + host + ":" + port;
    }

    /** Check if a URL points to the private cloud server */
    public boolean isRemoteServer(String url) {
        String host = getRemoteServerHost();
        return url != null && !host.isEmpty() && url.contains(host);
    }

    /** Return a masked label for the remote server (hides real IP) */
    public String getRemoteServerLabel() {
        String host = getRemoteServerHost();
        if (host.isEmpty()) return "no-config";
        String[] parts = host.split("\\.");
        if (parts.length == 4) {
            return parts[0] + ".***.***." + parts[3];
        }
        return "configured";
    }

    private final Context context;
    private final ExecutorService executor = Executors.newFixedThreadPool(4);
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final OkHttpClient httpClient;
    private final OkHttpClient scanClient;
    private final OkHttpClient healthClient;

    // WebSocket
    private WebSocket activeWebSocket;
    private WebSocketSignalListener wsListener;
    private boolean wsReconnecting = false;

    public V2FreeApiClient(Context context) {
        this.context = context.getApplicationContext();

        OkHttpClient.Builder baseBuilder = new OkHttpClient.Builder()
                .connectTimeout(CONNECT_TIMEOUT_S, TimeUnit.SECONDS)
                .readTimeout(READ_TIMEOUT_S, TimeUnit.SECONDS)
                .writeTimeout(READ_TIMEOUT_S, TimeUnit.SECONDS)
                .pingInterval(WS_PING_INTERVAL_S, TimeUnit.SECONDS)
                .addInterceptor(new AuthInterceptor())
                .addInterceptor(new HeaderInterceptor())
                .addInterceptor(new RetryInterceptor(MAX_RETRIES));

        this.httpClient = baseBuilder.build();

        this.scanClient = httpClient.newBuilder()
                .readTimeout(SCAN_READ_TIMEOUT_S, TimeUnit.SECONDS)
                .build();

        this.healthClient = httpClient.newBuilder()
                .connectTimeout(3, TimeUnit.SECONDS)
                .readTimeout(3, TimeUnit.SECONDS)
                .build();
    }

    // ════════════════════════════════════════════════════════
    // INTERCEPTORS
    // ════════════════════════════════════════════════════════

    private class AuthInterceptor implements Interceptor {
        @NonNull
        @Override
        public Response intercept(@NonNull Chain chain) throws IOException {
            Request original = chain.request();
            String token = getJwtToken();
            if (token != null && !token.isEmpty()) {
                Request authed = original.newBuilder()
                        .header("Authorization", "Bearer " + token)
                        .build();
                return chain.proceed(authed);
            }
            return chain.proceed(original);
        }
    }

    private class HeaderInterceptor implements Interceptor {
        @NonNull
        @Override
        public Response intercept(@NonNull Chain chain) throws IOException {
            Request original = chain.request();
            Request withHeaders = original.newBuilder()
                    .header("User-Agent", "v2Free-Mobile/2.5")
                    .header("Accept", "application/json")
                    .header("bypass-tunnel-reminder", "true")
                    .build();
            return chain.proceed(withHeaders);
        }
    }

    private class RetryInterceptor implements Interceptor {
        private final int maxRetries;

        RetryInterceptor(int maxRetries) {
            this.maxRetries = maxRetries;
        }

        @NonNull
        @Override
        public Response intercept(@NonNull Chain chain) throws IOException {
            Request request = chain.request();
            IOException lastException = null;

            for (int attempt = 0; attempt <= maxRetries; attempt++) {
                try {
                    Response response = chain.proceed(request);
                    if (response.code() == 401) {
                        clearJwtToken();
                        return response;
                    }
                    if (response.code() >= 500 && attempt < maxRetries) {
                        response.close();
                        backoff(attempt);
                        continue;
                    }
                    return response;
                } catch (IOException e) {
                    lastException = e;
                    if (attempt < maxRetries) {
                        Log.w(TAG, "Retry " + (attempt + 1) + ": " + e.getMessage());
                        backoff(attempt);
                    }
                }
            }
            throw lastException != null ? lastException : new IOException("Request failed");
        }

        private void backoff(int attempt) {
            try {
                Thread.sleep((long) (1000 * Math.pow(2, attempt)));
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
        }
    }

    // ════════════════════════════════════════════════════════
    // SETTINGS & TOKEN MANAGEMENT
    // ════════════════════════════════════════════════════════

    private SharedPreferences getPrefs() {
        return context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }

    public String getBaseUrl() {
        // 1) Custom URL override (if user set one)
        String url = getPrefs().getString(KEY_SERVER_URL, "");
        if (url != null && !url.isEmpty()) {
            if (url.endsWith("/")) url = url.substring(0, url.length() - 1);
            return url;
        }
        // 2) Default remote endpoint from BuildConfig (if provided at build time)
        String remote = getRemoteServerUrl();
        if (!remote.isEmpty()) {
            return remote;
        }
        // 3) Safe fallback for local/manual setups
        return "http://127.0.0.1:8888";
    }

    public String getServerUrl() { return getPrefs().getString(KEY_SERVER_URL, ""); }
    public String getServerIp() { return getPrefs().getString(KEY_SERVER_IP, ""); }
    public String getServerPort() { return getPrefs().getString(KEY_SERVER_PORT, "8888"); }
    public String getConnectionMode() { return getPrefs().getString(KEY_CONNECTION_MODE, "url"); }

    public void saveServerUrl(String url) {
        if (url != null && url.endsWith("/")) url = url.substring(0, url.length() - 1);
        getPrefs().edit()
                .putString(KEY_SERVER_URL, url)
                .putString(KEY_CONNECTION_MODE, "url")
                .apply();
        Log.i(TAG, "Server URL saved: " + url);
    }

    public void saveServerConfig(String ip, String port) {
        getPrefs().edit()
                .putString(KEY_SERVER_IP, ip)
                .putString(KEY_SERVER_PORT, port)
                .putString(KEY_CONNECTION_MODE, "ip")
                .apply();
        Log.i(TAG, "Server config saved: " + ip + ":" + port);
    }

    @Nullable
    public String getJwtToken() {
        return getPrefs().getString(KEY_JWT_TOKEN, null);
    }

    public boolean isAuthenticated() {
        String token = getJwtToken();
        if (token == null || token.isEmpty()) return false;
        long savedAt = getPrefs().getLong(KEY_JWT_TIMESTAMP, 0);
        long daysSince = (System.currentTimeMillis() - savedAt) / (1000 * 60 * 60 * 24);
        return daysSince < 29;
    }

    public void saveJwtToken(String token) {
        getPrefs().edit()
                .putString(KEY_JWT_TOKEN, token)
                .putLong(KEY_JWT_TIMESTAMP, System.currentTimeMillis())
                .apply();
        Log.i(TAG, "JWT token saved");
    }

    public void clearJwtToken() {
        getPrefs().edit()
                .remove(KEY_JWT_TOKEN)
                .remove(KEY_JWT_TIMESTAMP)
                .apply();
        Log.i(TAG, "JWT token cleared");
    }

    // ════════════════════════════════════════════════════════
    // CORE HTTP (OkHttp)
    // ════════════════════════════════════════════════════════

    private String httpGet(String endpoint) throws IOException {
        return httpGet(endpoint, false);
    }

    private String httpGet(String endpoint, boolean longTimeout) throws IOException {
        OkHttpClient client = longTimeout ? scanClient : httpClient;
        Request request = new Request.Builder()
                .url(getBaseUrl() + endpoint)
                .get()
                .build();
        try (Response response = client.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                String body = response.body() != null ? response.body().string() : "";
                throw new IOException("HTTP " + response.code() + " from " + endpoint + ": " + body);
            }
            return response.body() != null ? response.body().string() : "";
        }
    }

    private String httpGetDirect(String fullUrl, int timeoutMs) throws IOException {
        OkHttpClient client = httpClient.newBuilder()
                .connectTimeout(timeoutMs, TimeUnit.MILLISECONDS)
                .readTimeout(timeoutMs, TimeUnit.MILLISECONDS)
                .build();
        Request request = new Request.Builder()
                .url(fullUrl)
                .get()
                .build();
        try (Response response = client.newCall(request).execute()) {
            if (!response.isSuccessful()) throw new IOException("HTTP " + response.code());
            return response.body() != null ? response.body().string() : "";
        }
    }

    private String httpPost(String endpoint, String jsonBody) throws IOException {
        RequestBody body = RequestBody.create(jsonBody, JSON_TYPE);
        Request request = new Request.Builder()
                .url(getBaseUrl() + endpoint)
                .post(body)
                .build();
        try (Response response = httpClient.newCall(request).execute()) {
            String responseBody = response.body() != null ? response.body().string() : "";
            if (!response.isSuccessful()) {
                throw new IOException("HTTP " + response.code() + ": " + responseBody);
            }
            return responseBody;
        }
    }

    private String httpDelete(String endpoint) throws IOException {
        Request request = new Request.Builder()
                .url(getBaseUrl() + endpoint)
                .delete()
                .build();
        try (Response response = httpClient.newCall(request).execute()) {
            return response.body() != null ? response.body().string() : "";
        }
    }

    // ════════════════════════════════════════════════════════
    // CALLBACKS
    // ════════════════════════════════════════════════════════

    public interface ApiCallback<T> {
        void onSuccess(T result);
        void onError(String error);
    }

    // ════════════════════════════════════════════════════════
    // AUTH ENDPOINTS
    // ════════════════════════════════════════════════════════

    public void login(String password, ApiCallback<Boolean> callback) {
        executor.execute(() -> {
            try {
                JSONObject body = new JSONObject();
                body.put("password", password);
                String json = httpPost("/api/auth/login", body.toString());
                JSONObject obj = new JSONObject(json);
                String token = obj.optString("token", "");
                if (!token.isEmpty()) {
                    saveJwtToken(token);
                    mainHandler.post(() -> callback.onSuccess(true));
                } else {
                    mainHandler.post(() -> callback.onError("No token in response"));
                }
            } catch (Exception e) {
                Log.e(TAG, "Login failed", e);
                String msg = e.getMessage();
                if (msg != null && msg.contains("403")) {
                    mainHandler.post(() -> callback.onError("Contraseña incorrecta"));
                } else {
                    mainHandler.post(() -> callback.onError(msg));
                }
            }
        });
    }

    public void autoAuth(String password, ApiCallback<Boolean> callback) {
        executor.execute(() -> {
            if (isAuthenticated()) {
                try {
                    String json = httpGet("/api/auth/verify");
                    JSONObject obj = new JSONObject(json);
                    if (obj.optBoolean("valid", false)) {
                        Log.i(TAG, "Token still valid");
                        mainHandler.post(() -> callback.onSuccess(true));
                        return;
                    }
                } catch (Exception e) {
                    Log.w(TAG, "Token verify failed: " + e.getMessage());
                    clearJwtToken();
                }
            }
            try {
                JSONObject body = new JSONObject();
                body.put("password", password);
                String json = httpPost("/api/auth/login", body.toString());
                JSONObject obj = new JSONObject(json);
                String token = obj.optString("token", "");
                if (!token.isEmpty()) {
                    saveJwtToken(token);
                    Log.i(TAG, "Auto-auth successful");
                    mainHandler.post(() -> callback.onSuccess(true));
                    return;
                }
            } catch (Exception e) {
                Log.w(TAG, "Auto-auth failed: " + e.getMessage());
            }
            mainHandler.post(() -> callback.onSuccess(false));
        });
    }

    // ════════════════════════════════════════════════════════
    // HEALTH / CONNECTION TEST
    // ════════════════════════════════════════════════════════

    public void testConnection(ApiCallback<Boolean> callback) {
        executor.execute(() -> {
            try {
                Request request = new Request.Builder()
                        .url(getBaseUrl() + "/api/health")
                        .get()
                        .build();
                try (Response response = healthClient.newCall(request).execute()) {
                    if (response.isSuccessful() && response.body() != null) {
                        JSONObject obj = new JSONObject(response.body().string());
                        boolean ok = "ok".equals(obj.optString("status"));
                        mainHandler.post(() -> callback.onSuccess(ok));
                    } else {
                        mainHandler.post(() -> callback.onSuccess(false));
                    }
                }
            } catch (Exception e) {
                Log.e(TAG, "Connection test failed", e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    // ════════════════════════════════════════════════════════
    // SIGNALS / SCAN
    // ════════════════════════════════════════════════════════

    public void fetchSignals(String strategy, boolean force, ApiCallback<List<Signal>> callback) {
        executor.execute(() -> {
            try {
                String endpoint = "/api/scan/" + strategy;
                if (force) endpoint += "?force=true";
                String json = httpGet(endpoint, true);
                JSONObject obj = new JSONObject(json);
                JSONArray arr = obj.optJSONArray("signals");
                List<Signal> signals = new ArrayList<>();
                if (arr != null) {
                    for (int i = 0; i < arr.length(); i++) {
                        signals.add(Signal.fromJson(arr.getJSONObject(i)));
                    }
                }
                mainHandler.post(() -> callback.onSuccess(signals));
            } catch (Exception e) {
                Log.e(TAG, "Fetch signals failed: " + strategy, e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    public void fetchAllSignals(ApiCallback<JSONObject> callback) {
        executor.execute(() -> {
            try {
                String json = httpGet("/api/scan-all", true);
                JSONObject obj = new JSONObject(json);
                mainHandler.post(() -> callback.onSuccess(obj));
            } catch (Exception e) {
                Log.e(TAG, "Fetch all signals failed", e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    // ════════════════════════════════════════════════════════
    // PORTFOLIO
    // ════════════════════════════════════════════════════════

    public void fetchPortfolio(ApiCallback<List<PortfolioPosition>> callback) {
        executor.execute(() -> {
            try {
                String json = httpGet("/api/portfolio");
                JSONObject obj = new JSONObject(json);
                JSONArray arr = obj.optJSONArray("positions");
                List<PortfolioPosition> positions = new ArrayList<>();
                if (arr != null) {
                    for (int i = 0; i < arr.length(); i++) {
                        positions.add(PortfolioPosition.fromJson(arr.getJSONObject(i)));
                    }
                }
                mainHandler.post(() -> callback.onSuccess(positions));
            } catch (Exception e) {
                Log.e(TAG, "Fetch portfolio failed", e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    public void addPosition(String ticker, String company, double entryPrice,
                            double amount, String strategy, double target,
                            double stopLoss, ApiCallback<Boolean> callback) {
        executor.execute(() -> {
            try {
                JSONObject body = new JSONObject();
                body.put("ticker", ticker);
                body.put("company", company);
                body.put("entryPrice", entryPrice);
                body.put("amount", amount);
                body.put("strategy", strategy);
                body.put("target", target);
                body.put("stopLoss", stopLoss);
                httpPost("/api/portfolio/add", body.toString());
                mainHandler.post(() -> callback.onSuccess(true));
            } catch (Exception e) {
                Log.e(TAG, "Add position failed", e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    public void removePosition(String positionId, ApiCallback<Boolean> callback) {
        executor.execute(() -> {
            try {
                httpDelete("/api/portfolio/" + positionId);
                mainHandler.post(() -> callback.onSuccess(true));
            } catch (Exception e) {
                Log.e(TAG, "Remove position failed", e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    // ════════════════════════════════════════════════════════
    // MARKET DATA
    // ════════════════════════════════════════════════════════

    public void fetchQuote(String ticker, ApiCallback<JSONObject> callback) {
        executor.execute(() -> {
            try {
                String json = httpGet("/api/market/quote/" + ticker);
                JSONObject obj = new JSONObject(json);
                mainHandler.post(() -> callback.onSuccess(obj));
            } catch (Exception e) {
                Log.e(TAG, "Fetch quote failed: " + ticker, e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    public void fetchHistory(String ticker, String period, ApiCallback<JSONObject> callback) {
        executor.execute(() -> {
            try {
                String json = httpGet("/api/market/history/" + ticker + "?period=" + period);
                JSONObject obj = new JSONObject(json);
                mainHandler.post(() -> callback.onSuccess(obj));
            } catch (Exception e) {
                Log.e(TAG, "Fetch history failed: " + ticker, e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    // ════════════════════════════════════════════════════════
    // TELEGRAM
    // ════════════════════════════════════════════════════════

    public void testTelegram(ApiCallback<Boolean> callback) {
        executor.execute(() -> {
            try {
                String json = httpPost("/api/telegram/test", "{}");
                JSONObject obj = new JSONObject(json);
                boolean ok = obj.optBoolean("ok", false);
                mainHandler.post(() -> callback.onSuccess(ok));
            } catch (Exception e) {
                Log.e(TAG, "Telegram test failed", e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    // ════════════════════════════════════════════════════════
    // STRATEGIES
    // ════════════════════════════════════════════════════════

    public void fetchStrategies(ApiCallback<JSONObject> callback) {
        executor.execute(() -> {
            try {
                String json = httpGet("/api/strategies");
                JSONObject obj = new JSONObject(json);
                mainHandler.post(() -> callback.onSuccess(obj));
            } catch (Exception e) {
                Log.e(TAG, "Fetch strategies failed", e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    // ════════════════════════════════════════════════════════
    // ML / PREDICTIONS
    // ════════════════════════════════════════════════════════

    public void fetchMLPrediction(String ticker, ApiCallback<JSONObject> callback) {
        executor.execute(() -> {
            try {
                String json = httpGet("/api/ml/predict/" + ticker);
                JSONObject obj = new JSONObject(json);
                mainHandler.post(() -> callback.onSuccess(obj));
            } catch (Exception e) {
                Log.e(TAG, "ML prediction failed: " + ticker, e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    public void fetchMLRisk(ApiCallback<JSONObject> callback) {
        executor.execute(() -> {
            try {
                String json = httpGet("/api/ml/portfolio-risk");
                JSONObject obj = new JSONObject(json);
                mainHandler.post(() -> callback.onSuccess(obj));
            } catch (Exception e) {
                Log.e(TAG, "ML risk assessment failed", e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    public void fetchMLRegime(ApiCallback<JSONObject> callback) {
        executor.execute(() -> {
            try {
                String json = httpGet("/api/ml/market-regime");
                JSONObject obj = new JSONObject(json);
                mainHandler.post(() -> callback.onSuccess(obj));
            } catch (Exception e) {
                Log.e(TAG, "ML market regime failed", e);
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }
        });
    }

    // ════════════════════════════════════════════════════════
    // WEBSOCKET (Real-time signal updates)
    // ════════════════════════════════════════════════════════

    public interface WebSocketSignalListener {
        void onSignalsUpdated(String strategy, List<Signal> signals);
        void onConnectionChanged(boolean connected);
        void onError(String error);
    }

    public void setWebSocketListener(WebSocketSignalListener listener) {
        this.wsListener = listener;
    }

    public void connectWebSocket() {
        String token = getJwtToken();
        if (token == null || token.isEmpty()) {
            Log.w(TAG, "No JWT token — skipping WebSocket");
            return;
        }

        String base = getBaseUrl();
        String wsUrl;
        if (base.startsWith("https://")) {
            wsUrl = "wss://" + base.substring(8) + "/ws/signals";
        } else {
            wsUrl = "ws://" + base.substring(7) + "/ws/signals";
        }

        Log.i(TAG, "Connecting WebSocket: " + wsUrl);

        Request request = new Request.Builder()
                .url(wsUrl)
                .header("User-Agent", "v2Free-Mobile/2.5")
                .build();

        activeWebSocket = httpClient.newWebSocket(request, new WebSocketListener() {
            @Override
            public void onOpen(@NonNull WebSocket webSocket, @NonNull Response response) {
                Log.i(TAG, "WebSocket connected");
                wsReconnecting = false;
                try {
                    JSONObject auth = new JSONObject();
                    auth.put("type", "auth");
                    auth.put("token", token);
                    webSocket.send(auth.toString());
                } catch (Exception e) {
                    Log.e(TAG, "WS auth send error", e);
                }
                if (wsListener != null) {
                    mainHandler.post(() -> wsListener.onConnectionChanged(true));
                }
            }

            @Override
            public void onMessage(@NonNull WebSocket webSocket, @NonNull String text) {
                try {
                    JSONObject msg = new JSONObject(text);
                    String type = msg.optString("type", "");

                    switch (type) {
                        case "auth_ok":
                            Log.i(TAG, "WS authenticated");
                            try {
                                JSONObject sub = new JSONObject();
                                sub.put("type", "subscribe");
                                webSocket.send(sub.toString());
                            } catch (Exception ignored) {}
                            break;

                        case "auth_error":
                            Log.e(TAG, "WS auth failed");
                            clearJwtToken();
                            if (wsListener != null) {
                                mainHandler.post(() -> wsListener.onError("Auth expirada"));
                            }
                            break;

                        case "scan_complete":
                            String strategy = msg.optString("strategy", "");
                            JSONArray arr = msg.optJSONArray("signals");
                            if (arr != null && wsListener != null) {
                                List<Signal> signals = new ArrayList<>();
                                for (int i = 0; i < arr.length(); i++) {
                                    signals.add(Signal.fromJson(arr.getJSONObject(i)));
                                }
                                mainHandler.post(() -> wsListener.onSignalsUpdated(strategy, signals));
                            }
                            break;

                        case "pong":
                            break;
                    }
                } catch (Exception e) {
                    Log.e(TAG, "WS message parse error", e);
                }
            }

            @Override
            public void onClosing(@NonNull WebSocket webSocket, int code, @NonNull String reason) {
                webSocket.close(1000, null);
            }

            @Override
            public void onClosed(@NonNull WebSocket webSocket, int code, @NonNull String reason) {
                Log.i(TAG, "WS closed: " + code);
                if (wsListener != null) {
                    mainHandler.post(() -> wsListener.onConnectionChanged(false));
                }
                scheduleReconnect();
            }

            @Override
            public void onFailure(@NonNull WebSocket webSocket, @NonNull Throwable t, @Nullable Response response) {
                Log.e(TAG, "WS failure: " + t.getMessage());
                if (wsListener != null) {
                    mainHandler.post(() -> wsListener.onConnectionChanged(false));
                }
                scheduleReconnect();
            }
        });
    }

    public void disconnectWebSocket() {
        wsReconnecting = false;
        if (activeWebSocket != null) {
            try {
                activeWebSocket.close(1000, "Client disconnect");
            } catch (Exception ignored) {}
            activeWebSocket = null;
        }
    }

    private void scheduleReconnect() {
        if (wsReconnecting) return;
        wsReconnecting = true;
        mainHandler.postDelayed(() -> {
            if (wsReconnecting && isAuthenticated()) {
                Log.i(TAG, "WS auto-reconnecting...");
                connectWebSocket();
            }
        }, 5000);
    }

    // ════════════════════════════════════════════════════════
    // SERVER AUTO-DISCOVERY
    // ════════════════════════════════════════════════════════

    public void discoverServer(ApiCallback<String> callback) {
        executor.execute(() -> {
            Log.i(TAG, "Starting server discovery...");

            String remoteUrl = getRemoteServerUrl();
            if (!remoteUrl.isEmpty()) {
                Log.i(TAG, "Trying configured remote server...");
                if (tryHealthUrl(remoteUrl + "/api/health")) {
                    Log.i(TAG, "Configured remote server reachable");
                    mainHandler.post(() -> callback.onSuccess(remoteUrl));
                    return;
                }
            }

            // 2) Try custom URL (if user configured one)
            String savedUrl = getServerUrl();
            if (savedUrl != null && !savedUrl.isEmpty()) {
                Log.i(TAG, "Trying custom URL: " + savedUrl);
                if (tryHealthUrl(savedUrl + "/api/health")) {
                    mainHandler.post(() -> callback.onSuccess(savedUrl));
                    return;
                }
            }

            mainHandler.post(() -> callback.onError(
                    "No se pudo conectar al servidor. Verifica tu conexión a internet."
            ));
        });
    }

    private boolean tryHealthUrl(String healthUrl) {
        try {
            Request request = new Request.Builder()
                    .url(healthUrl)
                    .get()
                    .build();
            try (Response response = healthClient.newCall(request).execute()) {
                return response.isSuccessful();
            }
        } catch (Exception e) {
            return false;
        }
    }
}
