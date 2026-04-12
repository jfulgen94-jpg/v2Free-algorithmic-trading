package com.v2free.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.DashPathEffect;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Shader;
import android.util.AttributeSet;
import android.view.View;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * Custom Canvas-based chart for displaying price data.
 * Supports line charts with gradient fill, entry/stop/target lines.
 */
public class ChartView extends View {

    // ─── Data ───────────────────────────────────────────────
    public static class DataPoint {
        public long time;
        public double open, high, low, close;
        public long volume;

        public DataPoint(long time, double open, double high, double low, double close, long volume) {
            this.time = time;
            this.open = open;
            this.high = high;
            this.low = low;
            this.close = close;
            this.volume = volume;
        }
    }

    private List<DataPoint> data = new ArrayList<>();
    private double entryLine = 0;
    private double stopLossLine = 0;
    private double targetLine = 0;
    private String ticker = "";

    // ─── Paints ─────────────────────────────────────────────
    private Paint linePaint;
    private Paint fillPaint;
    private Paint gridPaint;
    private Paint textPaint;
    private Paint tickerPaint;
    private Paint entryPaint;
    private Paint stopPaint;
    private Paint targetPaint;
    private Paint volumePaint;
    private Paint priceLabelPaint;
    private Paint bgPaint;

    private static final int COLOR_SURFACE = 0xFF0f1419;
    private static final int COLOR_GRID = 0xFF1a2332;
    private static final int COLOR_TEXT = 0xFF6b7280;
    private static final int COLOR_BULLISH = 0xFF00ff41;
    private static final int COLOR_BEARISH = 0xFFff3b30;
    private static final int COLOR_ACCENT = 0xFF6366f1;
    private static final int COLOR_ENTRY = 0xFF00ff41;
    private static final int COLOR_STOP = 0xFFff3b30;
    private static final int COLOR_TARGET = 0xFF818cf8;
    private static final int COLOR_VOLUME = 0x331e90ff;

    private float paddingLeft = 60;
    private float paddingRight = 20;
    private float paddingTop = 40;
    private float paddingBottom = 60;

    public ChartView(Context context) {
        super(context);
        init();
    }

    public ChartView(Context context, AttributeSet attrs) {
        super(context, attrs);
        init();
    }

    public ChartView(Context context, AttributeSet attrs, int defStyleAttr) {
        super(context, attrs, defStyleAttr);
        init();
    }

    private void init() {
        setLayerType(LAYER_TYPE_SOFTWARE, null);

        linePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        linePaint.setStyle(Paint.Style.STROKE);
        linePaint.setStrokeWidth(2.5f);

        fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        fillPaint.setStyle(Paint.Style.FILL);

        gridPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        gridPaint.setColor(COLOR_GRID);
        gridPaint.setStrokeWidth(1f);
        gridPaint.setStyle(Paint.Style.STROKE);

        textPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        textPaint.setColor(COLOR_TEXT);
        textPaint.setTextSize(24f);

        tickerPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        tickerPaint.setColor(Color.WHITE);
        tickerPaint.setTextSize(32f);
        tickerPaint.setFakeBoldText(true);

        entryPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        entryPaint.setColor(COLOR_ENTRY);
        entryPaint.setStrokeWidth(1.5f);
        entryPaint.setStyle(Paint.Style.STROKE);
        entryPaint.setPathEffect(new DashPathEffect(new float[]{10, 8}, 0));

        stopPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        stopPaint.setColor(COLOR_STOP);
        stopPaint.setStrokeWidth(1.5f);
        stopPaint.setStyle(Paint.Style.STROKE);
        stopPaint.setPathEffect(new DashPathEffect(new float[]{10, 8}, 0));

        targetPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        targetPaint.setColor(COLOR_TARGET);
        targetPaint.setStrokeWidth(1.5f);
        targetPaint.setStyle(Paint.Style.STROKE);
        targetPaint.setPathEffect(new DashPathEffect(new float[]{10, 8}, 0));

        volumePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        volumePaint.setColor(COLOR_VOLUME);
        volumePaint.setStyle(Paint.Style.FILL);

        priceLabelPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        priceLabelPaint.setTextSize(22f);
        priceLabelPaint.setFakeBoldText(true);

        bgPaint = new Paint();
        bgPaint.setColor(COLOR_SURFACE);
        bgPaint.setStyle(Paint.Style.FILL);
    }

    // ─── Public setters ─────────────────────────────────────

    public void setData(List<DataPoint> data) {
        this.data = data != null ? data : new ArrayList<>();
        invalidate();
    }

    public void setTicker(String ticker) {
        this.ticker = ticker;
        invalidate();
    }

    public void setTradingLevels(double entry, double stopLoss, double target) {
        this.entryLine = entry;
        this.stopLossLine = stopLoss;
        this.targetLine = target;
        invalidate();
    }

    // ─── Drawing ────────────────────────────────────────────

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);

        int w = getWidth();
        int h = getHeight();

        // Background
        canvas.drawRect(0, 0, w, h, bgPaint);

        if (data.isEmpty()) {
            textPaint.setTextSize(32f);
            textPaint.setTextAlign(Paint.Align.CENTER);
            canvas.drawText("Sin datos de gráfico", w / 2f, h / 2f, textPaint);
            textPaint.setTextAlign(Paint.Align.LEFT);
            textPaint.setTextSize(24f);
            return;
        }

        float chartLeft = paddingLeft;
        float chartRight = w - paddingRight;
        float chartTop = paddingTop;
        float chartBottom = h - paddingBottom;
        float chartW = chartRight - chartLeft;
        float chartH = chartBottom - chartTop;

        // Find min/max prices
        double minPrice = Double.MAX_VALUE;
        double maxPrice = Double.MIN_VALUE;
        long maxVolume = 0;
        for (DataPoint dp : data) {
            if (dp.low < minPrice) minPrice = dp.low;
            if (dp.high > maxPrice) maxPrice = dp.high;
            if (dp.volume > maxVolume) maxVolume = dp.volume;
        }

        // Include trading levels in range
        if (entryLine > 0) {
            minPrice = Math.min(minPrice, entryLine);
            maxPrice = Math.max(maxPrice, entryLine);
        }
        if (stopLossLine > 0) {
            minPrice = Math.min(minPrice, stopLossLine);
            maxPrice = Math.max(maxPrice, stopLossLine);
        }
        if (targetLine > 0) {
            minPrice = Math.min(minPrice, targetLine);
            maxPrice = Math.max(maxPrice, targetLine);
        }

        // Add 5% padding
        double range = maxPrice - minPrice;
        if (range < 0.01) range = 1;
        minPrice -= range * 0.05;
        maxPrice += range * 0.05;
        range = maxPrice - minPrice;

        // ─── Grid lines ────────────────────────────────────
        int gridLines = 5;
        for (int i = 0; i <= gridLines; i++) {
            float y = chartTop + (chartH * i / gridLines);
            canvas.drawLine(chartLeft, y, chartRight, y, gridPaint);

            double price = maxPrice - (range * i / gridLines);
            String label = String.format("$%.1f", price);
            canvas.drawText(label, 4, y + 8, textPaint);
        }

        // ─── Volume bars ───────────────────────────────────
        float volumeH = chartH * 0.15f;
        if (maxVolume > 0) {
            float barW = chartW / data.size();
            for (int i = 0; i < data.size(); i++) {
                DataPoint dp = data.get(i);
                float x = chartLeft + (i * barW);
                float volH = (float) (dp.volume * volumeH / maxVolume);
                volumePaint.setColor(dp.close >= dp.open ? 0x3300ff41 : 0x33ff3b30);
                canvas.drawRect(x, chartBottom - volH, x + barW - 1, chartBottom, volumePaint);
            }
        }

        // ─── Price line ────────────────────────────────────
        boolean isUp = data.get(data.size() - 1).close >= data.get(0).close;
        int lineColor = isUp ? COLOR_BULLISH : COLOR_BEARISH;
        linePaint.setColor(lineColor);

        Path linePath = new Path();
        Path fillPath = new Path();
        boolean first = true;

        for (int i = 0; i < data.size(); i++) {
            DataPoint dp = data.get(i);
            float x = chartLeft + (i * chartW / (data.size() - 1));
            float y = (float) (chartTop + ((maxPrice - dp.close) / range) * chartH);

            if (first) {
                linePath.moveTo(x, y);
                fillPath.moveTo(x, chartBottom);
                fillPath.lineTo(x, y);
                first = false;
            } else {
                linePath.lineTo(x, y);
                fillPath.lineTo(x, y);
            }
        }

        // Gradient fill under line
        fillPath.lineTo(chartRight, chartBottom);
        fillPath.close();

        int gradientStart = (lineColor & 0x00FFFFFF) | 0x40000000; // 25% alpha
        int gradientEnd = (lineColor & 0x00FFFFFF) | 0x05000000;   // ~2% alpha
        fillPaint.setShader(new LinearGradient(0, chartTop, 0, chartBottom,
                gradientStart, gradientEnd, Shader.TileMode.CLAMP));
        canvas.drawPath(fillPath, fillPaint);
        fillPaint.setShader(null);

        canvas.drawPath(linePath, linePaint);

        // ─── Trading level lines ───────────────────────────
        if (entryLine > 0) {
            drawLevelLine(canvas, entryLine, "Entrada", minPrice, maxPrice, range,
                    chartLeft, chartRight, chartTop, chartH, entryPaint, COLOR_ENTRY);
        }
        if (stopLossLine > 0) {
            drawLevelLine(canvas, stopLossLine, "Stop", minPrice, maxPrice, range,
                    chartLeft, chartRight, chartTop, chartH, stopPaint, COLOR_STOP);
        }
        if (targetLine > 0) {
            drawLevelLine(canvas, targetLine, "Target", minPrice, maxPrice, range,
                    chartLeft, chartRight, chartTop, chartH, targetPaint, COLOR_TARGET);
        }

        // ─── Current price dot ─────────────────────────────
        DataPoint lastPoint = data.get(data.size() - 1);
        float lastX = chartRight;
        float lastY = (float) (chartTop + ((maxPrice - lastPoint.close) / range) * chartH);
        Paint dotPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        dotPaint.setColor(lineColor);
        dotPaint.setStyle(Paint.Style.FILL);
        canvas.drawCircle(lastX, lastY, 6, dotPaint);
        dotPaint.setColor(COLOR_SURFACE);
        canvas.drawCircle(lastX, lastY, 3, dotPaint);

        // ─── Ticker label ──────────────────────────────────
        if (!ticker.isEmpty()) {
            canvas.drawText(ticker, chartLeft + 8, chartTop + 28, tickerPaint);

            // Price change
            double changeVal = lastPoint.close - data.get(0).close;
            double changePct = (changeVal / data.get(0).close) * 100;
            String priceStr = String.format("$%.2f", lastPoint.close);
            String changeStr = String.format("%s%.2f (%.1f%%)", changeVal >= 0 ? "+" : "", changeVal, changePct);

            Paint pPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
            pPaint.setColor(Color.WHITE);
            pPaint.setTextSize(26f);
            float tickerWidth = tickerPaint.measureText(ticker);
            canvas.drawText(priceStr, chartLeft + tickerWidth + 18, chartTop + 28, pPaint);

            pPaint.setColor(isUp ? COLOR_BULLISH : COLOR_BEARISH);
            pPaint.setTextSize(22f);
            canvas.drawText(changeStr, chartLeft + tickerWidth + 18 + pPaint.measureText(priceStr) + 8, chartTop + 28, pPaint);
        }

        // ─── Time labels ───────────────────────────────────
        textPaint.setTextAlign(Paint.Align.CENTER);
        int timeLabels = Math.min(5, data.size());
        SimpleDateFormat sdf = new SimpleDateFormat("MMM", Locale.getDefault());
        for (int i = 0; i < timeLabels; i++) {
            int idx = (int) ((long) i * (data.size() - 1) / (timeLabels - 1));
            DataPoint dp = data.get(idx);
            float x = chartLeft + (idx * chartW / (data.size() - 1));
            String dateStr = sdf.format(new Date(dp.time * 1000));
            canvas.drawText(dateStr, x, chartBottom + 35, textPaint);
        }
        textPaint.setTextAlign(Paint.Align.LEFT);
    }

    private void drawLevelLine(Canvas canvas, double price, String label,
                                double minPrice, double maxPrice, double range,
                                float chartLeft, float chartRight,
                                float chartTop, float chartH,
                                Paint paint, int color) {
        float y = (float) (chartTop + ((maxPrice - price) / range) * chartH);

        Path dashPath = new Path();
        dashPath.moveTo(chartLeft, y);
        dashPath.lineTo(chartRight, y);
        canvas.drawPath(dashPath, paint);

        priceLabelPaint.setColor(color);
        priceLabelPaint.setTextSize(20f);
        String text = label + " $" + String.format("%.2f", price);
        float textWidth = priceLabelPaint.measureText(text);

        // Background for label
        Paint bgLabel = new Paint();
        bgLabel.setColor((color & 0x00FFFFFF) | 0x33000000);
        bgLabel.setStyle(Paint.Style.FILL);
        RectF rect = new RectF(chartRight - textWidth - 16, y - 18, chartRight - 4, y + 6);
        canvas.drawRoundRect(rect, 4, 4, bgLabel);

        canvas.drawText(text, chartRight - textWidth - 10, y + 2, priceLabelPaint);
    }
}
