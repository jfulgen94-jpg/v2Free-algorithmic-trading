package com.v2free.app;

import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.EditText;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;

import com.google.android.material.bottomnavigation.BottomNavigationView;

public class SettingsActivity extends AppCompatActivity {

    private V2FreeApiClient apiClient;
    private EditText urlInput;
    private View statusDot;
    private TextView statusText, connectionModeText;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_settings);

        apiClient = new V2FreeApiClient(this);

        // Views
        urlInput = findViewById(R.id.settingsServerUrl);
        statusDot = findViewById(R.id.settingsStatusDot);
        statusText = findViewById(R.id.settingsStatusText);
        connectionModeText = findViewById(R.id.settingsConnectionMode);

        // Load saved values
        urlInput.setText(apiClient.getServerUrl());
        updateModeDisplay();

        // Test connection button
        findViewById(R.id.settingsTestBtn).setOnClickListener(v -> testConnection());

        // Auto-discover button
        findViewById(R.id.settingsAutoDiscoverBtn).setOnClickListener(v -> autoDiscover());

        // Save URL button
        findViewById(R.id.settingsSaveUrlBtn).setOnClickListener(v -> saveUrl());

        // Test telegram
        findViewById(R.id.settingsTestTelegramBtn).setOnClickListener(v -> testTelegram());

        // Bottom nav
        BottomNavigationView bottomNav = findViewById(R.id.bottomNavSettings);
        bottomNav.setSelectedItemId(R.id.nav_settings);
        bottomNav.setOnItemSelectedListener(item -> {
            int id = item.getItemId();
            if (id == R.id.nav_signals) {
                startActivity(new Intent(this, MainActivity.class));
                overridePendingTransition(0, 0);
                finish();
                return true;
            } else if (id == R.id.nav_portfolio) {
                startActivity(new Intent(this, PortfolioActivity.class));
                overridePendingTransition(0, 0);
                finish();
                return true;
            } else if (id == R.id.nav_settings) {
                return true;
            }
            return false;
        });

        // Auto-test on load
        testConnection();
    }

    private void updateModeDisplay() {
        String baseUrl = apiClient.getBaseUrl();
        String serverUrl = apiClient.getServerUrl();

        // Check if currently using the private cloud server
        if (apiClient.isRemoteServer(baseUrl)) {
            connectionModeText.setText("☁  Servidor Privado v2Free (" + apiClient.getRemoteServerLabel() + ")");
            connectionModeText.setTextColor(0xFF00ff41);
            return;
        }

        if (serverUrl != null && !serverUrl.isEmpty()) {
            connectionModeText.setText("📡  URL personalizada configurada");
            connectionModeText.setTextColor(0xFF00ff41);
        } else {
            connectionModeText.setText("☁  Servidor Privado v2Free (auto)");
            connectionModeText.setTextColor(0xFF00ff41);
        }
    }

    private void saveUrl() {
        String url = urlInput.getText().toString().trim();
        if (url.isEmpty()) {
            Toast.makeText(this, "Ingresa la URL del servidor", Toast.LENGTH_SHORT).show();
            return;
        }
        // Auto-add https:// if missing scheme
        if (!url.startsWith("http://") && !url.startsWith("https://")) {
            url = "https://" + url;
            urlInput.setText(url);
        }
        apiClient.saveServerUrl(url);
        Toast.makeText(this, "✅ URL guardada", Toast.LENGTH_SHORT).show();
        updateModeDisplay();
        testConnection();
    }

    private void testConnection() {
        statusText.setText("Probando conexión...");
        statusText.setTextColor(0xFF9ca3af);
        statusDot.setBackgroundResource(R.drawable.status_dot_disconnected);

        apiClient.testConnection(new V2FreeApiClient.ApiCallback<Boolean>() {
            @Override
            public void onSuccess(Boolean result) {
                if (result) {
                    statusDot.setBackgroundResource(R.drawable.status_dot_connected);
                    String url = apiClient.getBaseUrl();
                    String displayUrl = apiClient.isRemoteServer(url)
                            ? "Servidor Privado (" + apiClient.getRemoteServerLabel() + ")"
                            : url;
                    statusText.setText("✅ Conectado a " + displayUrl);
                    statusText.setTextColor(0xFF00ff41);
                } else {
                    statusDot.setBackgroundResource(R.drawable.status_dot_disconnected);
                    statusText.setText("⚠ Servidor respondió con error");
                    statusText.setTextColor(0xFFffaa00);
                }
            }

            @Override
            public void onError(String error) {
                statusDot.setBackgroundResource(R.drawable.status_dot_disconnected);
                statusText.setText("❌ Sin conexión: " + error);
                statusText.setTextColor(0xFFff3b30);
            }
        });
    }

    private void autoDiscover() {
        statusText.setText("🔍 Buscando servidor...");
        statusText.setTextColor(0xFF9ca3af);
        statusDot.setBackgroundResource(R.drawable.status_dot_disconnected);

        apiClient.discoverServer(new V2FreeApiClient.ApiCallback<String>() {
            @Override
            public void onSuccess(String foundUrl) {
                // Update URL field if custom URL was found
                String serverUrl = apiClient.getServerUrl();
                if (serverUrl != null && !serverUrl.isEmpty()) {
                    urlInput.setText(serverUrl);
                }
                updateModeDisplay();

                String displayUrl = apiClient.isRemoteServer(foundUrl)
                        ? "Servidor Privado v2Free"
                        : foundUrl;
                statusDot.setBackgroundResource(R.drawable.status_dot_connected);
                statusText.setText("✅ Servidor encontrado: " + displayUrl);
                statusText.setTextColor(0xFF00ff41);
                Toast.makeText(SettingsActivity.this,
                        "Servidor v2Free detectado ✅", Toast.LENGTH_SHORT).show();
            }

            @Override
            public void onError(String error) {
                statusDot.setBackgroundResource(R.drawable.status_dot_disconnected);
                statusText.setText("❌ " + error);
                statusText.setTextColor(0xFFff3b30);
            }
        });
    }

    private void testTelegram() {
        apiClient.testTelegram(new V2FreeApiClient.ApiCallback<Boolean>() {
            @Override
            public void onSuccess(Boolean result) {
                if (result) {
                    Toast.makeText(SettingsActivity.this,
                            "✅ Mensaje de prueba enviado a Telegram", Toast.LENGTH_SHORT).show();
                    TextView tgStatus = findViewById(R.id.settingsTelegramStatus);
                    tgStatus.setText("Estado: Activo ✅");
                    tgStatus.setTextColor(0xFF00ff41);
                } else {
                    Toast.makeText(SettingsActivity.this,
                            "⚠ Telegram respondió con error", Toast.LENGTH_SHORT).show();
                }
            }

            @Override
            public void onError(String error) {
                Toast.makeText(SettingsActivity.this,
                        "❌ Error Telegram: " + error, Toast.LENGTH_LONG).show();
            }
        });
    }
}
