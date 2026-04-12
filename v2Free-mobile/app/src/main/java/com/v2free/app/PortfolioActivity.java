package com.v2free.app;

import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AlertDialog;
import androidx.appcompat.app.AppCompatActivity;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

import com.google.android.material.bottomnavigation.BottomNavigationView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

public class PortfolioActivity extends AppCompatActivity {

    private V2FreeApiClient apiClient;
    private PortfolioAdapter adapter;
    private RecyclerView recyclerView;
    private View emptyState;
    private ProgressBar loadingBar;
    private ChartView chartView;
    private TextView summaryInvested, summaryPnl, summaryCount;
    private List<PortfolioPosition> positions = new ArrayList<>();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_portfolio);

        apiClient = new V2FreeApiClient(this);

        // Views
        recyclerView = findViewById(R.id.portfolioRecycler);
        emptyState = findViewById(R.id.portfolioEmptyState);
        loadingBar = findViewById(R.id.portfolioLoading);
        chartView = findViewById(R.id.portfolioChart);
        summaryInvested = findViewById(R.id.summaryInvested);
        summaryPnl = findViewById(R.id.summaryPnl);
        summaryCount = findViewById(R.id.summaryCount);

        // RecyclerView
        adapter = new PortfolioAdapter();
        recyclerView.setLayoutManager(new LinearLayoutManager(this));
        recyclerView.setAdapter(adapter);

        adapter.setOnPositionClickListener(new PortfolioAdapter.OnPositionClickListener() {
            @Override
            public void onPositionClick(PortfolioPosition position) {
                showChart(position);
            }

            @Override
            public void onDeleteClick(PortfolioPosition position) {
                confirmDelete(position);
            }
        });

        // Refresh button
        findViewById(R.id.portfolioRefreshBtn).setOnClickListener(v -> loadPortfolio());

        // Bottom nav
        BottomNavigationView bottomNav = findViewById(R.id.bottomNavPortfolio);
        bottomNav.setSelectedItemId(R.id.nav_portfolio);
        bottomNav.setOnItemSelectedListener(item -> {
            int id = item.getItemId();
            if (id == R.id.nav_signals) {
                startActivity(new Intent(this, MainActivity.class));
                overridePendingTransition(0, 0);
                finish();
                return true;
            } else if (id == R.id.nav_portfolio) {
                return true;
            } else if (id == R.id.nav_settings) {
                startActivity(new Intent(this, SettingsActivity.class));
                overridePendingTransition(0, 0);
                finish();
                return true;
            }
            return false;
        });

        loadPortfolio();
    }

    private void loadPortfolio() {
        loadingBar.setVisibility(View.VISIBLE);
        emptyState.setVisibility(View.GONE);
        recyclerView.setVisibility(View.GONE);

        apiClient.fetchPortfolio(new V2FreeApiClient.ApiCallback<List<PortfolioPosition>>() {
            @Override
            public void onSuccess(List<PortfolioPosition> result) {
                loadingBar.setVisibility(View.GONE);
                positions = result;
                adapter.setPositions(positions);

                if (positions.isEmpty()) {
                    emptyState.setVisibility(View.VISIBLE);
                    recyclerView.setVisibility(View.GONE);
                    chartView.setVisibility(View.GONE);
                } else {
                    emptyState.setVisibility(View.GONE);
                    recyclerView.setVisibility(View.VISIBLE);
                }

                updateSummary();
            }

            @Override
            public void onError(String error) {
                loadingBar.setVisibility(View.GONE);
                emptyState.setVisibility(View.VISIBLE);
                recyclerView.setVisibility(View.GONE);
                Toast.makeText(PortfolioActivity.this,
                        "Error al cargar portfolio: " + error, Toast.LENGTH_LONG).show();
            }
        });
    }

    private void updateSummary() {
        double totalInvested = 0;
        double totalPnl = 0;
        for (PortfolioPosition p : positions) {
            totalInvested += p.amount;
            totalPnl += p.pnl;
        }

        summaryInvested.setText(String.format("$%.2f", totalInvested));
        summaryCount.setText(String.valueOf(positions.size()));

        summaryPnl.setText(String.format("%s$%.2f", totalPnl >= 0 ? "+" : "", totalPnl));
        summaryPnl.setTextColor(totalPnl >= 0 ? 0xFF00ff41 : 0xFFff3b30);
    }

    private void showChart(PortfolioPosition position) {
        chartView.setVisibility(View.VISIBLE);
        chartView.setTicker(position.ticker);
        chartView.setTradingLevels(position.entryPrice, position.stopLoss, position.target);

        // Fetch historical data
        apiClient.fetchHistory(position.ticker, "3mo", new V2FreeApiClient.ApiCallback<JSONObject>() {
            @Override
            public void onSuccess(JSONObject result) {
                try {
                    JSONArray candles = result.getJSONArray("candles");
                    List<ChartView.DataPoint> data = new ArrayList<>();
                    for (int i = 0; i < candles.length(); i++) {
                        JSONObject c = candles.getJSONObject(i);
                        data.add(new ChartView.DataPoint(
                                c.getLong("time"),
                                c.getDouble("open"),
                                c.getDouble("high"),
                                c.getDouble("low"),
                                c.getDouble("close"),
                                c.getLong("volume")
                        ));
                    }
                    chartView.setData(data);
                } catch (Exception e) {
                    Toast.makeText(PortfolioActivity.this,
                            "Error al cargar gráfico", Toast.LENGTH_SHORT).show();
                }
            }

            @Override
            public void onError(String error) {
                Toast.makeText(PortfolioActivity.this,
                        "Sin gráfico: " + error, Toast.LENGTH_SHORT).show();
            }
        });
    }

    private void confirmDelete(PortfolioPosition position) {
        new AlertDialog.Builder(this, com.google.android.material.R.style.ThemeOverlay_Material3_MaterialAlertDialog)
                .setTitle("Eliminar posición")
                .setMessage("¿Seguro que quieres eliminar " + position.ticker + " del portfolio?")
                .setPositiveButton("Eliminar", (dialog, which) -> {
                    apiClient.removePosition(position.id, new V2FreeApiClient.ApiCallback<Boolean>() {
                        @Override
                        public void onSuccess(Boolean result) {
                            Toast.makeText(PortfolioActivity.this,
                                    position.ticker + " eliminado", Toast.LENGTH_SHORT).show();
                            loadPortfolio();
                        }

                        @Override
                        public void onError(String error) {
                            Toast.makeText(PortfolioActivity.this,
                                    "Error: " + error, Toast.LENGTH_SHORT).show();
                        }
                    });
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }
}
