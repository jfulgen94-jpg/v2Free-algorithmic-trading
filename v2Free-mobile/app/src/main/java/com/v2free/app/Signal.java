package com.v2free.app;

import org.json.JSONObject;

/**
 * Data model for a trading signal.
 */
public class Signal {
    public final String ticker;
    public final String name;
    public final String sector;
    public final double price;
    public final double score;
    public final double pullback;
    public final double rsi;
    public final double entry;
    public final double stopLoss;
    public final double target;
    public final String ratioRR;
    public final String action;
    public final String strategy;

    public Signal(String ticker, String name, String sector, double price,
                  double score, double pullback, double rsi,
                  double entry, double stopLoss, double target, String ratioRR) {
        this(ticker, name, sector, price, score, pullback, rsi, entry, stopLoss, target, ratioRR, "", "");
    }

    public Signal(String ticker, String name, String sector, double price,
                  double score, double pullback, double rsi,
                  double entry, double stopLoss, double target, String ratioRR,
                  String action, String strategy) {
        this.ticker = ticker;
        this.name = name;
        this.sector = sector;
        this.price = price;
        this.score = score;
        this.pullback = pullback;
        this.rsi = rsi;
        this.entry = entry;
        this.stopLoss = stopLoss;
        this.target = target;
        this.ratioRR = ratioRR;
        this.action = action;
        this.strategy = strategy;
    }

    /**
     * Parse a Signal from the JSON returned by the v2Free API.
     */
    public static Signal fromJson(JSONObject obj) {
        String ticker = obj.optString("ticker", "");
        String name = obj.optString("company", ticker);
        String sector = obj.optString("sector", "N/A");
        double price = obj.optDouble("price", 0);
        double confidence = obj.optDouble("confidence", 0);
        double change = obj.optDouble("change", 0);
        double rsi = obj.optDouble("rsi", 0);
        double entry = obj.optDouble("price", price); // entry ≈ price for scan signals
        double stopLoss = obj.optDouble("stopLoss", 0);
        double target = obj.optDouble("target", 0);
        String ratioRR = obj.optString("ratio_rr", "");
        String action = obj.optString("action", "");
        String strategy = obj.optString("strategy", "");

        if (ratioRR.isEmpty() && stopLoss > 0 && target > 0 && price > 0) {
            double risk = Math.abs(price - stopLoss);
            double reward = Math.abs(target - price);
            if (risk > 0) {
                ratioRR = "1:" + String.format("%.1f", reward / risk);
            }
        }

        return new Signal(ticker, name, sector, price, confidence, change, rsi,
                entry, stopLoss, target, ratioRR, action, strategy);
    }
}
