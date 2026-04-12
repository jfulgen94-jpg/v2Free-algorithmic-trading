package com.v2free.app;

import org.json.JSONObject;

public class PortfolioPosition {
    public String id;
    public String ticker;
    public String company;
    public double entryPrice;
    public double currentPrice;
    public double amount;
    public double shares;
    public double pnl;
    public double pnlPct;
    public String strategy;
    public double target;
    public double stopLoss;
    public String entryDate;

    public static PortfolioPosition fromJson(JSONObject obj) {
        PortfolioPosition p = new PortfolioPosition();
        p.id = obj.optString("id", "");
        p.ticker = obj.optString("ticker", "");
        p.company = obj.optString("company", "");
        p.entryPrice = obj.optDouble("entryPrice", 0);
        p.currentPrice = obj.optDouble("currentPrice", 0);
        p.amount = obj.optDouble("amount", 0);
        p.shares = obj.optDouble("shares", 0);
        p.pnl = obj.optDouble("pnl", 0);
        p.pnlPct = obj.optDouble("pnlPct", 0);
        p.strategy = obj.optString("strategy", "");
        p.target = obj.optDouble("target", 0);
        p.stopLoss = obj.optDouble("stopLoss", 0);
        p.entryDate = obj.optString("entryDate", "");
        return p;
    }
}
